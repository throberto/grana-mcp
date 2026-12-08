-- v27: credit contracts (Pluggy GET /loans, Open Finance loans, financings,
-- unarranged-accounts-overdraft and invoice-financings). A snapshot per item,
-- replaced on every sync. Contract number and IPOC are not stored.
CREATE TABLE loans (
    id                         TEXT PRIMARY KEY,
    profile_id                 TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    item_id                    TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    kind                       TEXT NOT NULL,
    type                       TEXT,
    product_name               TEXT NOT NULL,
    currency                   TEXT NOT NULL,
    contract_date              TEXT,
    due_date                   TEXT,
    first_installment_due_date TEXT,
    contract_cents             INTEGER,
    outstanding_cents          INTEGER,
    cet                        REAL,
    periodicity                TEXT,
    amortization               TEXT,
    installments_total         INTEGER,
    installments_paid          INTEGER,
    installments_due           INTEGER,
    installments_past_due      INTEGER,
    remaining                  INTEGER,
    remaining_unit             TEXT,
    has_insurance              INTEGER,
    warranties                 TEXT NOT NULL DEFAULT '[]',
    interest_rates             TEXT NOT NULL DEFAULT '[]',
    as_of                      TEXT,
    synced_at                  TEXT NOT NULL
);
CREATE INDEX idx_loans_item ON loans (item_id);

CREATE TABLE loan_payments (
    loan_id      TEXT NOT NULL REFERENCES loans(id) ON DELETE CASCADE,
    seq          INTEGER NOT NULL,
    paid_date    TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    over_parcel  INTEGER NOT NULL,
    PRIMARY KEY (loan_id, seq)
);
