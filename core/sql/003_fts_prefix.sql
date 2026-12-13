-- Recreate the FTS table with prefix indexes so short prefix queries (and the
-- explicit token* queries built by the search layer) are cheap. Existing rows
-- are copied over so a v2 database keeps its index after the upgrade.
CREATE VIRTUAL TABLE product_fts_new USING fts5(
  product_id UNINDEXED, product_name, product_type, description, category,
  tokenize='unicode61 remove_diacritics 2', prefix='2 3 4');

INSERT INTO product_fts_new(product_id, product_name, product_type, description, category)
SELECT product_id, product_name, product_type, description, category
FROM product_fts;

DROP TABLE product_fts;
ALTER TABLE product_fts_new RENAME TO product_fts;
