-- v23: grace period, provisioned taxes, withdrawable amount and issuer of each
-- position (Pluggy gracePeriodDate, taxes, taxes2, amountWithdrawal, issuer).
ALTER TABLE investments ADD COLUMN grace_period_date TEXT;
ALTER TABLE investments ADD COLUMN income_tax_cents INTEGER;
ALTER TABLE investments ADD COLUMN iof_cents INTEGER;
ALTER TABLE investments ADD COLUMN withdrawable_cents INTEGER;
ALTER TABLE investments ADD COLUMN issuer TEXT;
