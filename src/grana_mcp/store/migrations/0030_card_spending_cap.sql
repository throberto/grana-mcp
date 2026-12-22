-- v30: spending cap per bill of a person on the holder's additional cards.
ALTER TABLE people ADD COLUMN card_cap_cents INTEGER
    CHECK (card_cap_cents IS NULL OR card_cap_cents > 0);
