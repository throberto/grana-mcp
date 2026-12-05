-- v21: balance snapshot per account, refreshed on every Pluggy sync.
-- For credit cards, balance_cents is the amount owed; limits are in their own columns.
ALTER TABLE accounts ADD COLUMN balance_cents INTEGER;
ALTER TABLE accounts ADD COLUMN credit_limit_cents INTEGER;
ALTER TABLE accounts ADD COLUMN available_credit_cents INTEGER;
ALTER TABLE accounts ADD COLUMN institution TEXT;
ALTER TABLE accounts ADD COLUMN balance_as_of TEXT;
