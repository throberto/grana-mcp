-- v20: investment positions (a snapshot per source: each sync or import replaces
-- the rows of its item, or of its profile for B3 spreadsheets).
CREATE TABLE investments (
    id             TEXT PRIMARY KEY,
    profile_id     TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    item_id        TEXT REFERENCES items(id) ON DELETE CASCADE,  -- NULL for B3 imports
    source         TEXT NOT NULL CHECK (source IN ('pluggy', 'b3')),
    type           TEXT,
    subtype        TEXT,
    name           TEXT NOT NULL,
    code           TEXT,
    institution    TEXT,
    quantity       REAL,
    gross_cents    INTEGER,
    net_cents      INTEGER,
    invested_cents INTEGER,
    rate           REAL,
    rate_type      TEXT,
    due_date       TEXT,
    as_of          TEXT,
    synced_at      TEXT NOT NULL
);
CREATE INDEX idx_investments_profile ON investments (profile_id, source);
