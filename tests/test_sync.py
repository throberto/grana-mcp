from __future__ import annotations

import copy
from datetime import date

import pytest

from grana_mcp import config
from grana_mcp.config import Profile
from grana_mcp.pipeline.categorize import run_categorize
from grana_mcp.server import GranaTools
from grana_mcp.store import db
from grana_mcp.sync import sync_profile
from tests.fakes import CARD_ID, ITEM_ID, FakePluggy, load

TODAY = date(2026, 11, 15)
PROFILE = Profile(id="ana", display_name="Ana", item_ids=[ITEM_ID])


@pytest.fixture
def store() -> db.Store:
    return db.Store(db.connect(config.db_path()), db.load_or_create_salt(config.data_dir()))


def _count(store: db.Store, table: str) -> int:
    return int(store.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])  # noqa: S608


def test_sync_stores_everything(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert (r.items, r.accounts, r.fetched, r.new, r.updated, r.deleted) == (1, 2, 8, 8, 0, 0)
    assert r.sign_mismatches == 0
    item = store.conn.execute("SELECT * FROM items").fetchone()
    assert item["consent_expires_at"] == "2027-01-10T12:00:00+00:00"
    assert item["connector_name"] == "MeuPluggy"
    assert item["last_synced_at"] is not None
    amounts = dict(store.conn.execute("SELECT id, amount_cents FROM transactions").fetchall())
    assert sum(amounts.values()) == -15025 + 500000 - 123456 - 1010 - 8990 + 123456 - 5537 + 1999


def test_resync_is_idempotent(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
        n = _count(store, "transactions")
        r2 = sync_profile(store, c, PROFILE, today=TODAY)
    assert _count(store, "transactions") == n == 8
    assert (r2.new, r2.updated, r2.deleted) == (0, 0, 0)
    runs = store.conn.execute("SELECT status, n_new FROM sync_runs ORDER BY id").fetchall()
    assert [tuple(r) for r in runs] == [("ok", 8), ("ok", 0)]


def test_resync_updates_in_place_and_keeps_pipeline_columns(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    tx_id = "44444444-4444-4444-8444-000000000001"
    store.conn.execute("UPDATE transactions SET category = 'Compras' WHERE id = ?", (tx_id,))
    store.conn.commit()
    fake.pages[CARD_ID][""]["results"][0]["status"] = "PENDING"
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert (r.new, r.updated) == (0, 1)
    row = store.conn.execute("SELECT status, category FROM transactions WHERE id = ?", (tx_id,))
    assert tuple(row.fetchone()) == ("PENDING", "Compras")


def test_recreated_card_transaction_replaces_old_id(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    # Pluggy deletes and re-creates card rows with a new id around bill closing.
    results = fake.pages[CARD_ID][""]["results"]
    clone = copy.deepcopy(results[0])
    clone["id"] = "44444444-4444-4444-8444-0000000000a1"
    results[0] = clone
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert (r.new, r.deleted) == (1, 1)
    assert _count(store, "transactions") == 8


def test_empty_read_never_wipes_local_data(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    fake.pages[CARD_ID][""] = {"results": [], "next": None}
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.deleted == 0
    assert _count(store, "transactions") == 8
    assert any("no transactions" in w for w in r.warnings)


def test_documents_are_stored_only_as_salted_hash(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    hashes = [
        r[0]
        for r in store.conn.execute(
            "SELECT counterpart_doc_hash FROM transactions WHERE counterpart_doc_hash IS NOT NULL"
        )
    ]
    salt = db.load_or_create_salt(config.data_dir())
    assert sorted(hashes) == sorted(
        [db.hash_doc("99999999999", salt), db.hash_doc("00000000000000", salt)]
    )
    store.conn.close()
    raw = config.db_path().read_bytes()
    for plain in (b"99999999999", b"999.999.999-99", b"00.000.000/0000-00"):
        assert plain not in raw


def test_failed_sync_is_recorded(store: db.Store) -> None:
    fake = FakePluggy()
    bad = Profile(id="ana", display_name="Ana", item_ids=["00000000-0000-4000-8000-00000000dead"])
    with fake.client() as c, pytest.raises(Exception, match="404"):
        sync_profile(store, c, bad, today=TODAY)
    run = store.conn.execute("SELECT status, error FROM sync_runs").fetchone()
    assert run["status"] == "error"
    assert "ITEM_NOT_FOUND" in run["error"]


def test_sync_runs_dedupe(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.dedupe is not None
    # Fixture: checking "PAGAMENTO FATURA" + card "Pagamento recebido", same amount/day.
    assert r.dedupe.by_reason["card_bill_payment"] == 2
    assert r.dedupe.flags["unmatched_refund"] == 1  # partial card refund
    rows = dict(
        store.conn.execute(
            "SELECT description_raw, excluded_reason FROM transactions "
            "WHERE excluded_reason IS NOT NULL"
        ).fetchall()
    )
    assert set(rows.values()) == {"card_bill_payment"}


def test_sync_learns_identity_as_hash_only(store: db.Store) -> None:
    fake = FakePluggy(identity=load("identity.json"))
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
        assert r.identities_learned == 1
        r2 = sync_profile(store, c, PROFILE, today=TODAY)
    assert r2.identities_learned == 0
    assert sum(1 for x in fake.requests if x.url.path == "/identity") == 1  # once per item
    salt = db.load_or_create_salt(config.data_dir())
    row = store.conn.execute("SELECT doc_hash, source, profile_id FROM household_docs").fetchone()
    assert tuple(row) == (db.hash_doc("0" * 11, salt), "identity", "ana")
    assert store.conn.execute("SELECT item_id FROM item_identities").fetchone()[0] == ITEM_ID
    store.conn.close()
    raw = config.db_path().read_bytes()
    for plain in (b"Titular", b"Rua Sintetica", b"example.invalid", b"Conjuge", b"1990-01-01"):
        assert plain not in raw


def test_sync_identity_optional(store: db.Store) -> None:
    fake = FakePluggy(identity=load("identity.json"), identity_status=403)
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert any("identity unavailable (403)" in w for w in r.warnings)
    fake = FakePluggy(identity=load("identity.json"))
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY, identity=False)
    assert r.identities_learned == 0
    assert not any(x.url.path == "/identity" for x in fake.requests)
    fake = FakePluggy(identity=load("identity.json"), identity_status=401)
    with fake.client() as c, pytest.raises(Exception, match="401"):
        sync_profile(store, c, PROFILE, today=TODAY)


def test_sync_stores_investments_snapshot(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.investments == 3  # the fully withdrawn LCI is skipped
    rows = store.conn.execute(
        "SELECT source, profile_id, item_id, gross_cents FROM investments ORDER BY id"
    ).fetchall()
    assert [tuple(x) for x in rows] == [
        ("pluggy", "ana", ITEM_ID, 1052346),
        ("pluggy", "ana", ITEM_ID, 250050),
        ("pluggy", "ana", ITEM_ID, 400000),
    ]
    # A position that disappears at the source disappears locally too.
    fake.investments = {"": {"results": [load("investments_page1.json")["results"][0]]}}
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    assert _count(store, "investments") == 1


def test_sync_investments_optional(store: db.Store) -> None:
    fake = FakePluggy(investments_status=404)
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.investments == 0 and any("investments unavailable" in w for w in r.warnings)
    assert r.new == 8  # the rest of the sync went on


def test_sync_investments_kept_when_consent_lapsed(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    fake.item = {**fake.item, "consentExpiresAt": "2020-01-01T00:00:00.000Z"}
    fake.investments = {"": {"results": [], "next": None}}
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    assert _count(store, "investments") == 3


def test_sync_stores_resource_counts(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.resources == 4
    rows = store.conn.execute(
        "SELECT item_id, type, status, n FROM item_resources ORDER BY type"
    ).fetchall()
    assert [tuple(x) for x in rows] == [
        (ITEM_ID, "ACCOUNT", "AVAILABLE", 1),
        (ITEM_ID, "CREDIT_CARD_ACCOUNT", "PENDING_AUTHORISATION", 1),
        (ITEM_ID, "LOAN", "AVAILABLE", 1),
        (ITEM_ID, "TREASURE_TITLE", "UNAVAILABLE", 1),
    ]
    collected = store.conn.execute("SELECT resources_collected_at FROM items").fetchone()[0]
    assert collected.startswith("2026-01-10")
    fake.resources = [load("resources_page2.json") | {"totalPages": 1}]
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    assert _count(store, "item_resources") == 1


def test_sync_resources_optional(store: db.Store) -> None:
    fake = FakePluggy(resources_status=404)
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.resources == 0 and any("resources unavailable" in w for w in r.warnings)
    assert r.new == 8


def test_sync_resources_kept_when_consent_lapsed(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    fake.item = {**fake.item, "consentExpiresAt": "2020-01-01T00:00:00.000Z"}
    fake.resources = []
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    assert _count(store, "item_resources") == 4


def test_sync_stores_account_balances(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    rows = {
        r["kind"]: r
        for r in store.conn.execute(
            "SELECT kind, balance_cents, credit_limit_cents, available_credit_cents, "
            "institution, balance_as_of FROM accounts"
        )
    }
    chk, card = rows["checking"], rows["credit_card"]
    assert chk["balance_cents"] == 100050
    assert chk["institution"] == "Banco 000"
    assert chk["balance_as_of"] == "2026-11-14T06:00:00.000Z"
    assert (card["balance_cents"], card["credit_limit_cents"], card["available_credit_cents"]) == (
        30000,
        500000,
        470000,
    )
    # A later sync refreshes the snapshot.
    fake.accounts["results"][0]["balance"] = 250.0
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    new = store.conn.execute(
        "SELECT balance_cents FROM accounts WHERE kind = 'checking'"
    ).fetchone()[0]
    assert new == 25000


def test_sync_stores_card_last4_only(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    cards = dict(
        store.conn.execute(
            "SELECT id, card_number FROM transactions WHERE account_id = ?", (CARD_ID,)
        ).fetchall()
    )
    assert sorted(v for v in cards.values() if v) == ["0000", "9999"]


def test_sync_stores_bill_month_and_closed_bill(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    rows = store.conn.execute(
        "SELECT card_number, bill_month, bill_id FROM transactions "
        "WHERE account_id = ? AND card_number IS NOT NULL ORDER BY card_number",
        (CARD_ID,),
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("0000", "2026-11", None),
        ("9999", "2026-10", "55555555-5555-4555-8555-000000000001"),
    ]


def test_sync_stores_mcc_and_categorizes_by_it(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    run_categorize(store.conn)
    rows = store.conn.execute(
        "SELECT card_number, mcc, category FROM transactions "
        "WHERE account_id = ? AND card_number IS NOT NULL ORDER BY card_number",
        (CARD_ID,),
    ).fetchall()
    assert [tuple(r) for r in rows] == [("0000", 5311, "Compras"), ("9999", 5817, "Assinaturas")]


def test_sync_stores_loans(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.loans == 2
    assert _count(store, "loans") == 2 and _count(store, "loan_payments") == 5
    cols = {row[1] for row in store.conn.execute("PRAGMA table_info(loans)")}
    assert not {"contract_number", "ipoc_code"} & cols
    fake.loans = [load("loans_page1.json") | {"results": load("loans_page1.json")["results"][:1]}]
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    assert _count(store, "loans") == 1 and _count(store, "loan_payments") == 0


def test_sync_loans_optional(store: db.Store) -> None:
    fake = FakePluggy(loans_status=404)
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.loans == 0 and any("loans unavailable" in w for w in r.warnings)
    assert r.new == 8


def test_sync_loans_kept_when_consent_lapsed(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    fake.item = {**fake.item, "consentExpiresAt": "2020-01-01T00:00:00.000Z"}
    fake.loans = []
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    assert _count(store, "loans") == 2


def test_sync_stores_investment_transactions(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.investment_transactions == 8
    rows = {
        row["id"][-2:]: row
        for row in store.conn.execute("SELECT * FROM investment_transactions").fetchall()
    }
    assert rows["03"]["type"] == "BUY" and rows["03"]["direction"] == "out"
    assert rows["03"]["income_tax_cents"] == 3000
    assert rows["05"]["investment_status"] == "TOTAL_WITHDRAWAL"
    assert rows["08"]["net_cents"] == 18450 and rows["08"]["iof_cents"] == 50
    assert rows["07"]["purchase_date"] is None
    assert rows["01"]["purchase_date"] == "2026-01-12" and rows["01"]["date"] == "2026-01-12"


def test_sync_keeps_investment_history_older_than_the_window(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    inv4 = "33333333-3333-4333-8333-000000000004"
    page = fake.investment_transactions[inv4]
    fake.investment_transactions[inv4] = page | {"results": page["results"][1:]}
    inv2 = "33333333-3333-4333-8333-000000000002"
    page = fake.investment_transactions[inv2]
    fake.investment_transactions[inv2] = page | {"results": page["results"][:2]}
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    ids = {row[0][-2:] for row in store.conn.execute("SELECT id FROM investment_transactions")}
    assert ids == {"01", "02", "03", "05", "06", "07", "08"}


def test_sync_investment_transactions_optional(store: db.Store) -> None:
    fake = FakePluggy(investment_transactions_status=404)
    with fake.client() as c:
        r = sync_profile(store, c, PROFILE, today=TODAY)
    assert r.investment_transactions == 0
    assert any("investment transactions unavailable" in w for w in r.warnings)
    assert r.investments == 3


def test_investment_transactions_tool(store: db.Store) -> None:
    fake = FakePluggy()
    with fake.client() as c:
        sync_profile(store, c, PROFILE, today=TODAY)
    store.conn.commit()
    tools = GranaTools(config.db_path(), lambda: TODAY)
    out = tools.investment_transactions()
    t = out["totals"]
    assert t["contributed"]["cents"] == 20800_00 and t["withdrawn_gross"]["cents"] == 5500_00
    assert t["withdrawn_net"]["cents"] == 5484_50
    assert t["income_tax"]["cents"] == 45_00 and t["iof"]["cents"] == 50
    assert t["movements"] == 8 and out["history_since"] == "2025-12-22"
    assert {m["kind"] for m in out["movements"]} >= {"aplicação", "resgate", "retenção de imposto"}
    returns = {r["status"]: r for r in out["returns"]}
    assert len(out["returns"]) == 2
    active, withdrawn = returns["ativo"], returns["resgatado"]
    assert active["gross_gain"]["cents"] == 523_46 and active["net_gain"]["cents"] == 101_10
    assert active["gross_return_pct"] == 5.23 and active["until"] == "2026-11-14"
    assert withdrawn["gross_gain"]["cents"] == 300_00 and withdrawn["net_return_pct"] == 6.0
    assert withdrawn["until"] == "2026-08-03"
    year = tools.investment_transactions({"from": "2026-01-01", "to": "2026-12-31"})
    assert year["totals"]["contributed"]["cents"] == 17000_00
    assert "R$ 17.000,00 aplicados" in year["summary"]
    none = tools.investment_transactions("2025-01")
    assert none["totals"]["movements"] == 0 and "12 meses" in none["summary"]
