-- v25: merchant category code of card purchases (Pluggy creditCardMetadata.payeeMCC,
-- Open Finance payeeMCC) and user rules that match it (match_type 'mcc').
ALTER TABLE transactions ADD COLUMN mcc INTEGER;

CREATE TABLE category_rules_new (
    id         INTEGER PRIMARY KEY,
    pattern    TEXT NOT NULL,
    match_type TEXT NOT NULL CHECK (match_type IN ('contains', 'regex', 'merchant', 'mcc')),
    category   TEXT NOT NULL,
    priority   INTEGER NOT NULL DEFAULT 0,
    origin     TEXT NOT NULL CHECK (origin IN ('builtin', 'user'))
);
INSERT INTO category_rules_new (id, pattern, match_type, category, priority, origin)
    SELECT id, pattern, match_type, category, priority, origin FROM category_rules;
DROP TABLE category_rules;
ALTER TABLE category_rules_new RENAME TO category_rules;
