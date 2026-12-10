
# Avero: Initial Architecture

## Design Principles

1. Modular architecture.
2. Python handles deterministic business logic.
3. AI handles language understanding and communication.
4. Structured data is the source of truth.
5. Customer and administrative permissions remain separate.

## Planned Components

- Agents: Sales, Reviews, Admin, Analyst.
- Intelligence: Retrieval, embeddings, recommendations.
- Services: Catalogue, orders, reviews, analytics.
- Core: Configuration, database, schemas, logging.

## Initial Infrastructure

- Database: SQLite
- API: FastAPI
- Data processing: Pandas
- Validation: Pydantic
- Testing: Pytest

## Database Tables

The schema is defined in `core/sql/001_init.sql` and applied by
`core/database.py`.

| Table | Purpose |
|---|---|
| `shops` | Avero shops that carry products. |
| `products` | Shared product identities, unique per `(source_system, source_product_id)`. |
| `product_listings` | Market-specific source rows (country, currency, price, URL, descriptions, and audit data). |
| `shop_products` | Which shared products are assigned to which shops. |
| `import_runs` | One row per import execution, including its JSON report. |
| `import_rejects` | Source rows rejected during an import, with row number and reason. |

Storage conventions:

- UUIDs are stored as `TEXT`.
- Timestamps are ISO-8601 UTC `TEXT`.
- Booleans are stored as `0`/`1`/`NULL`.
- JSON payloads are stored as `TEXT`.
- `price` is exact `Decimal` text and `price_num` is `REAL` for range queries.

Relationships:

- `product_listings.product_id` references `products.id`.
- `shop_products` references both `shops.id` and `products.id`.
- `import_rejects.run_id` references `import_runs.id`.
