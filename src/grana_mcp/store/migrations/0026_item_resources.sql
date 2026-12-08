-- v26: products each institution declared for the consent (Pluggy GET /items/{id}/resources,
-- Open Finance Resources API), counted by type and status. Replaced on every sync.
ALTER TABLE items ADD COLUMN resources_collected_at TEXT;

CREATE TABLE item_resources (
    item_id TEXT NOT NULL REFERENCES items(id),
    type    TEXT NOT NULL,
    status  TEXT NOT NULL,
    n       INTEGER NOT NULL,
    PRIMARY KEY (item_id, type, status)
);
