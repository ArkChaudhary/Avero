CREATE TABLE shops(
  id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
CREATE TABLE products(
  id TEXT PRIMARY KEY, source_system TEXT NOT NULL, source_product_id TEXT NOT NULL,
  attributes TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE(source_system, source_product_id));
CREATE TABLE product_listings(
  id TEXT PRIMARY KEY,
  product_id TEXT NOT NULL REFERENCES products(id),
  source_listing_id TEXT NOT NULL UNIQUE,
  country TEXT NOT NULL, currency TEXT NOT NULL,
  price TEXT NOT NULL, price_num REAL NOT NULL,
  product_name TEXT NOT NULL, product_type TEXT, main_category TEXT, sub_category TEXT,
  measurements_raw TEXT,
  description_en TEXT, description_en_source TEXT, description_original TEXT,
  description_language TEXT, description_translation_status TEXT,
  description_translation_status_raw TEXT,
  product_rating REAL, product_rating_count INTEGER,
  badge TEXT, sale_tag TEXT, sale_tag_raw TEXT,
  discount_raw TEXT, discount_percentage REAL,
  online_sellable INTEGER, url TEXT,
  source_raw TEXT NOT NULL, row_hash TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE shop_products(
  shop_id TEXT NOT NULL REFERENCES shops(id),
  product_id TEXT NOT NULL REFERENCES products(id),
  active INTEGER NOT NULL DEFAULT 1, notes TEXT,
  PRIMARY KEY(shop_id, product_id));
CREATE TABLE import_runs(
  id TEXT PRIMARY KEY, source_system TEXT NOT NULL, file_path TEXT NOT NULL,
  shop_name TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT, report_json TEXT);
CREATE TABLE import_rejects(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT NOT NULL REFERENCES import_runs(id),
  row_number INTEGER NOT NULL, source_listing_id TEXT, reason TEXT NOT NULL, source_raw TEXT);
CREATE INDEX ix_listings_product ON product_listings(product_id);
CREATE INDEX ix_listings_country ON product_listings(country);
CREATE INDEX ix_listings_main_cat ON product_listings(main_category);
CREATE INDEX ix_listings_sub_cat ON product_listings(sub_category);
CREATE INDEX ix_listings_type ON product_listings(product_type);
CREATE INDEX ix_listings_currency_price ON product_listings(currency, price_num);
CREATE INDEX ix_shop_products_product ON shop_products(product_id);
CREATE INDEX ix_rejects_run ON import_rejects(run_id);
