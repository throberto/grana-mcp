"""HTTP behavior of the read-only Pluggy client, against a synthetic fake API."""

from __future__ import annotations

import ast
import inspect
from datetime import date
from pathlib import Path

import pytest

import grana_mcp.providers.pluggy as pluggy_module
from grana_mcp.providers.base import Account
from grana_mcp.providers.pluggy import (
    API_KEY_TTL_SECONDS,
    PluggyAuthError,
    PluggyClient,
    PluggyError,
)
from tests.fakes import CARD_ID, CHECKING_ID, CURSOR_1, ITEM_ID, FakePluggy, load

FROM = date(2025, 11, 15)
CHECKING = Account(CHECKING_ID, ITEM_ID, "checking", "c", None, "BRL")
CARD = Account(CARD_ID, ITEM_ID, "credit_card", "k", None, "BRL")


def test_item_fields() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        item = c.get_item(ITEM_ID)
    assert item.connector_name == "MeuPluggy"
    assert item.status == "UPDATED"
    assert item.consent_expires_at is not None
    assert item.consent_expires_at.isoformat() == "2027-01-10T12:00:00+00:00"


def test_accounts_mapping() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        accounts = c.list_accounts(ITEM_ID)
    assert [(a.id, a.kind, a.number_masked) for a in accounts] == [
        (CHECKING_ID, "checking", "****00-0"),
        (CARD_ID, "credit_card", "****0000"),
    ]


def test_pagination_follows_next_cursor() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        txs = list(c.list_transactions(CHECKING, FROM))
    assert len(txs) == 4
    tx_requests = [r for r in fake.requests if r.url.path == "/v2/transactions"]
    assert len(tx_requests) == 2
    first, second = tx_requests
    assert first.url.params["dateFrom"] == "2025-11-15"
    assert first.url.params["accountId"] == CHECKING_ID
    assert "after" not in first.url.params
    # The second request is the path + `next` exactly as returned.
    assert second.url.params["after"] == CURSOR_1
    assert second.url.params["accountId"] == CHECKING_ID


def test_repeated_cursor_stops() -> None:
    fake = FakePluggy()
    page2 = fake.pages[CHECKING_ID][CURSOR_1]
    page2["next"] = f"?accountId={CHECKING_ID}&after={CURSOR_1}"
    with fake.client() as c, pytest.raises(PluggyError, match="repeated"):
        list(c.list_transactions(CHECKING, FROM))


def test_next_to_other_host_is_refused() -> None:
    fake = FakePluggy()
    fake.pages[CARD_ID][""]["next"] = "https://evil.example/v2/transactions?after=x"
    with fake.client() as c, pytest.raises(PluggyError, match="another host"):
        list(c.list_transactions(CARD, FROM))


def test_cents_are_exact_from_json_decimals() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        by_id = {t.id[-1]: t for t in c.list_transactions(CARD, FROM)}
    assert by_id["1"].amount_cents == -8990
    assert by_id["2"].amount_cents == 123456
    assert by_id["3"].amount_cents == -5537  # amountInAccountCurrency
    assert by_id["4"].amount_cents == 1999  # 19.99 would be 1998 via float
    assert (by_id["1"].installment_number, by_id["1"].installment_total) == (1, 3)
    assert by_id["2"].operation_type == "PAGAMENTO_FATURA"


def test_counterpart_is_receiver_for_outflow_and_payer_for_inflow() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        by_id = {t.id[-1]: t for t in c.list_transactions(CHECKING, FROM)}
    assert by_id["1"].counterpart_doc == "99999999999"  # Pix sent: receiver
    assert by_id["2"].counterpart_doc == "00000000000000"  # salary: payer CNPJ
    assert by_id["3"].counterpart_doc is None


def test_reauth_when_key_rejected() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        c.get_item(ITEM_ID)
        fake.expired_keys.add(fake.issued_keys[-1])
        c.get_item(ITEM_ID)
    assert len(fake.issued_keys) == 2
    assert fake.paths().count(("POST", "/auth")) == 2


def test_key_renewed_before_two_hours() -> None:
    fake = FakePluggy()
    now = [0.0]
    with fake.client(clock=lambda: now[0]) as c:
        c.get_item(ITEM_ID)
        now[0] = 60 * 60.0
        c.get_item(ITEM_ID)
        assert len(fake.issued_keys) == 1
        now[0] = float(API_KEY_TTL_SECONDS)
        c.get_item(ITEM_ID)
    assert len(fake.issued_keys) == 2


def test_bad_credentials() -> None:
    fake = FakePluggy()
    client = PluggyClient("wrong", "wrong", transport=fake.transport())
    with client, pytest.raises(PluggyAuthError):
        client.authenticate()


def test_rate_limit_waits_and_retries() -> None:
    fake = FakePluggy()
    waits: list[float] = []
    with fake.client(sleep=waits.append) as c:
        c.authenticate()
        fake.rate_limit_next = 2
        c.get_item(ITEM_ID)
    assert waits == [2.0, 2.0]


def test_http_errors_carry_code_not_body() -> None:
    fake = FakePluggy()
    with fake.client() as c, pytest.raises(PluggyError) as err:
        c.get_item("00000000-0000-4000-8000-00000000dead")
    assert err.value.status == 404
    assert err.value.code == "ITEM_NOT_FOUND"


# --- read-only guarantees ---


def test_only_get_and_post_auth_go_over_the_wire() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        c.get_item(ITEM_ID)
        for account in c.list_accounts(ITEM_ID):
            list(c.list_transactions(account, FROM))
        c.list_investments(ITEM_ID)
        c.list_resources(ITEM_ID)
        c.list_loans(ITEM_ID)
        c.list_investment_transactions(ITEM_ID)
    for method, path in fake.paths():
        assert method == "GET" or (method, path) == ("POST", "/auth"), (method, path)


def test_client_exposes_no_write_methods() -> None:
    public = {n for n, _ in inspect.getmembers(PluggyClient) if not n.startswith("_")}
    assert public == {
        "authenticate",
        "close",
        "get_item",
        "list_items",
        "list_accounts",
        "list_transactions",
        "list_bills",
        "list_investments",
        "list_resources",
        "list_loans",
        "list_investment_transactions",
        "get_identity_document",
    }


ALLOWED_PATH_PREFIXES = (
    "/auth",
    "/items/",
    "/accounts",
    "/v2/transactions",
    "/v2/investments",
    "/bills",
    "/identity",
    "/loans",
    "/investments/",
)


def test_module_mentions_only_read_endpoints() -> None:
    source = Path(inspect.getfile(pluggy_module)).read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            value = node.value
            if value in {"PATCH", "PUT", "DELETE"}:
                pytest.fail(f"HTTP verb literal {value!r} in the Pluggy client")
            if value.startswith("/") and not value.startswith(ALLOWED_PATH_PREFIXES):
                pytest.fail(f"unexpected endpoint literal {value!r}")
    for forbidden in ("connect_token", "/payments", "/pix", "smart-transfer", "/mfa"):
        assert forbidden not in source.lower()


def test_identity_document_only() -> None:
    fake = FakePluggy(identity=load("identity.json"))
    with fake.client() as c:
        assert c.get_identity_document(ITEM_ID) == "0" * 11
    req = next(r for r in fake.requests if r.url.path == "/identity")
    assert req.method == "GET" and req.url.params["itemId"] == ITEM_ID


def test_identity_not_found_masked_or_error() -> None:
    with FakePluggy().client() as c:
        assert c.get_identity_document(ITEM_ID) is None  # documented 404
    masked = load("identity.json") | {"document": "***.000.000-**"}
    with FakePluggy(identity=masked).client() as c:
        assert c.get_identity_document(ITEM_ID) is None
    failing = FakePluggy(identity=load("identity.json"), identity_status=500)
    with failing.client() as c, pytest.raises(PluggyError) as exc:
        c.get_identity_document(ITEM_ID)
    assert exc.value.status == 500


# --- investments ---


def test_investments_follow_cursor_and_skip_withdrawn() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        invs = c.list_investments(ITEM_ID)
    assert [i.name for i in invs] == [
        "CDB BANCO SINTETICO",
        "FUNDO SINTETICO MULTIMERCADO",
        "TESOURO SINTETICO IPCA+ 2035",
    ]
    inv_calls = [r for r in fake.requests if r.url.path == "/v2/investments"]
    assert len(inv_calls) == 2
    assert inv_calls[1].url.params["after"] == "aW52LWN1cnNvci0x"


def test_investments_error_is_raised() -> None:
    fake = FakePluggy(investments_status=500)
    with fake.client() as c, pytest.raises(PluggyError):
        c.list_investments(ITEM_ID)


# --- consent resources ---


def test_resources_follow_pages() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        found = c.list_resources(ITEM_ID)
        item = c.get_item(ITEM_ID)
    assert [(r.type, r.status) for r in found] == [
        ("ACCOUNT", "AVAILABLE"),
        ("CREDIT_CARD_ACCOUNT", "PENDING_AUTHORISATION"),
        ("TREASURE_TITLE", "UNAVAILABLE"),
        ("LOAN", "AVAILABLE"),
    ]
    calls = [r for r in fake.requests if r.url.path.endswith("/resources")]
    assert [r.url.params["page"] for r in calls] == ["1", "2"]
    assert item.resources_collected_at is not None


def test_resources_error_is_raised() -> None:
    fake = FakePluggy(resources_status=404)
    with fake.client() as c, pytest.raises(PluggyError):
        c.list_resources(ITEM_ID)


def test_institution_from_transfer_number() -> None:
    from grana_mcp.providers.pluggy import institution_from_transfer_number as inst

    assert inst("102/0001/123456-7") == "XP Investimentos"
    assert inst("348/0001/123456-7") == "XP"
    assert inst("104/1234/000123-4") == "Caixa"
    assert inst("33/0001/1") == "Santander"
    assert inst("336/0001/1") == "C6 Bank"
    assert inst("004/1/1") == "Banco do Nordeste do Brasil"  # from the full list
    assert inst("999/1/1") == "Banco 999"
    assert inst("abc/1/1") is None
    assert inst(None) is None


def test_bank_list_is_complete_and_friendly() -> None:
    from grana_mcp.providers.pluggy import bank_names

    names = bank_names()
    assert len(names) > 300
    assert all(len(code) == 3 and code.isdigit() for code in names)
    assert not any(" S.A" in n.upper() or "LTDA" in n.upper() for n in names.values())


def test_card_last4() -> None:
    from grana_mcp.providers.pluggy import card_last4

    assert card_last4("XXXX XXXX XXXX 1234") == "1234"
    assert card_last4("****9876") == "9876"
    assert card_last4("12") is None
    assert card_last4(None) is None


# --- loans ---


def test_loans_are_normalized() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        loans = {loan.kind: loan for loan in c.list_loans(ITEM_ID)}
    overdraft, financing = loans["LOAN"], loans["FINANCING"]
    assert overdraft.type == "CHEQUE_ESPECIAL" and overdraft.outstanding_cents == 0
    assert overdraft.cet == 1.5 and overdraft.remaining_unit == "DAY"
    assert overdraft.payments == ()
    assert financing.outstanding_cents == 36210_55 and financing.contract_cents == 48000_00
    assert financing.cet == pytest.approx(0.2245)
    assert (financing.installments_total, financing.installments_paid, financing.remaining) == (
        48,
        17,
        31,
    )
    assert financing.due_date == date(2029, 6, 15)
    assert financing.as_of == date(2026, 11, 14)
    assert financing.warranties == ("ALIENACAO_FIDUCIARIA",)
    rate = financing.interest_rates[0]
    assert (rate.indexer_subtype, rate.post_fixed, rate.periodicity) == ("CDI", 0.035, "YEARLY")
    dates = [p.paid_date for p in financing.payments]
    assert dates == sorted(dates) and dates[-1] == date(2026, 11, 16)
    assert [p.over_parcel for p in financing.payments].count(True) == 1
    assert "SINTETICO-0002" not in repr(financing)
    req = next(r for r in fake.requests if r.url.path == "/loans")
    assert req.method == "GET" and req.url.params["itemId"] == ITEM_ID


def test_loans_follow_pages_and_stop_on_repeats() -> None:
    page = load("loans_page1.json")
    fake = FakePluggy(loans=[page | {"totalPages": 2}, page | {"totalPages": 2}])
    with fake.client() as c:
        assert len(c.list_loans(ITEM_ID)) == 2
    calls = [r for r in fake.requests if r.url.path == "/loans"]
    assert len(calls) == 2 and calls[1].url.params["page"] == "2"


def test_loans_error_is_raised() -> None:
    fake = FakePluggy(loans_status=500)
    with fake.client() as c, pytest.raises(PluggyError):
        c.list_loans(ITEM_ID)


# --- investment transactions ---


def test_investment_transactions_cover_withdrawn_positions() -> None:
    fake = FakePluggy()
    with fake.client() as c:
        txs = {t.id[-2:]: t for t in c.list_investment_transactions(ITEM_ID)}
    assert len(txs) == 8
    assert txs["05"].investment_status == "TOTAL_WITHDRAWAL"
    assert (txs["02"].direction, txs["03"].direction, txs["04"].direction) == ("in", "out", "out")
    assert txs["03"].income_tax_cents == 30_00 and txs["03"].type == "BUY"
    assert txs["08"].net_cents == 184_50 and txs["08"].iof_cents == 50
    assert txs["04"].net_cents is None and txs["04"].amount_cents == 0
    assert txs["07"].purchase_date is None
    assert txs["01"].tx_date == date(2026, 1, 12)
    calls = [r for r in fake.requests if r.url.path.endswith("/transactions")]
    assert len(calls) == 4
    assert all(
        r.method == "GET"
        and r.url.path.startswith("/investments/")
        and "itemId" not in r.url.params
        for r in calls
    )


def test_investment_transactions_error_is_raised() -> None:
    fake = FakePluggy(investment_transactions_status=500)
    with fake.client() as c, pytest.raises(PluggyError):
        c.list_investment_transactions(ITEM_ID)
