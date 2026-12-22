-- A person that is a company (PJ): who withdraws from it and how much stays in it.
ALTER TABLE people ADD COLUMN withdraws_to TEXT REFERENCES people(id);
ALTER TABLE people ADD COLUMN reserve_cents INTEGER NOT NULL DEFAULT 0;
