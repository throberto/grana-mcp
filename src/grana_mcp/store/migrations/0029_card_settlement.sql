-- v29: card settlement between the holder and the people using additional cards.
-- Only people marked with pays_back have a settlement; the others are dependents.
ALTER TABLE people ADD COLUMN pays_back INTEGER NOT NULL DEFAULT 0;

-- card_splits moves part (or all) of a card purchase to another person. Keyed by a
-- fingerprint, not the transaction id: Pluggy re-creates card transactions with
-- new ids around a bill closing, and one split covers every installment.
CREATE TABLE card_splits (
    fingerprint TEXT NOT NULL,
    person_id   TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE,
    cents       INTEGER NOT NULL CHECK (cents > 0),
    label       TEXT,
    created_at  TEXT NOT NULL,
    PRIMARY KEY (fingerprint, person_id)
);

-- Repayments recorded by hand (cash, other accounts). cents NULL = everything owed
-- up to `date` is settled.
CREATE TABLE card_settlements (
    id         INTEGER PRIMARY KEY,
    person_id  TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE,
    date       TEXT NOT NULL,
    cents      INTEGER CHECK (cents IS NULL OR cents > 0),
    note       TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_card_settlements_person ON card_settlements (person_id, date);
