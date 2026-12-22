-- v30: expected spending per bill of a person on the holder's additional cards.
ALTER TABLE people ADD COLUMN card_limit_cents INTEGER
    CHECK (card_limit_cents IS NULL OR card_limit_cents > 0);
