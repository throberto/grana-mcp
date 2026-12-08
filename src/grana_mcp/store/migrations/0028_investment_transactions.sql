-- v28: investment movements (Pluggy GET /investments/{id}/transactions). Open
-- Finance only exposes the last 12 months, so rows are kept across syncs and
-- older history accumulates locally.
CREATE TABLE investment_transactions (
    id                 TEXT PRIMARY KEY,
    profile_id         TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    item_id            TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    investment_id      TEXT NOT NULL,
    investment_name    TEXT NOT NULL,
    investment_type    TEXT,
    investment_subtype TEXT,
    investment_status  TEXT,
    purchase_date      TEXT,
    date               TEXT NOT NULL,
    type               TEXT NOT NULL,
    direction          TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    description        TEXT,
    quantity           REAL,
    amount_cents       INTEGER NOT NULL,
    net_cents          INTEGER,
    income_tax_cents   INTEGER NOT NULL,
    iof_cents          INTEGER NOT NULL,
    fees_cents         INTEGER NOT NULL,
    synced_at          TEXT NOT NULL
);
CREATE INDEX idx_investment_transactions_item ON investment_transactions (item_id, date);
CREATE INDEX idx_investment_transactions_investment ON investment_transactions (investment_id);
