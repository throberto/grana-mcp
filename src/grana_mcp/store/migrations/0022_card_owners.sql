-- v22: card used on each card transaction (last 4 digits of Pluggy
-- creditCardMetadata.cardNumber) and who owns each additional card.
ALTER TABLE transactions ADD COLUMN card_number TEXT;

CREATE TABLE card_owners (
    account_id  TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    card_number TEXT NOT NULL,
    person_id   TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE,
    PRIMARY KEY (account_id, card_number)
);
