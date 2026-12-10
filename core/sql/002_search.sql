CREATE TABLE product_canonical_listing(
  product_id TEXT PRIMARY KEY REFERENCES products(id),
  listing_id TEXT NOT NULL REFERENCES product_listings(id),
  rule TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE VIRTUAL TABLE product_fts USING fts5(
  product_id UNINDEXED, product_name, product_type, description, category,
  tokenize='unicode61 remove_diacritics 2');
