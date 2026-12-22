-- v30: expected spending per bill of a person on the holder's additional cards.
ALTER TABLE people ADD COLUMN expected_card_cents INTEGER
    CHECK (expected_card_cents IS NULL OR expected_card_cents > 0);
