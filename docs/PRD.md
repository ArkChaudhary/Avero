# **Product Requirements Document (PRD)**

## **D2C AI Business Assistant & Intelligence Platform**

Project blueprint

Version 1.1

English-first

## **Revision 1.3: website FAQ chatbot first**

The first release is a website chatbot that answers questions about company policies and product descriptions from approved content files. It does not use product search, embeddings or the IKEA data. One FastAPI app serves the website and the API on one server, using a hosted model.

Later, not yet designed: a QR code sent with each product leads to the website, where the customer logs in to get a next-order discount, leave a review or ask about bulk orders. The aim is a direct relationship with end customers, whose details the intermediate seller does not share.

Paused: sales agent, hybrid tuning, review and analyst agents, relationships, recommendations, WhatsApp. This revision overrides conflicting priorities, acceptance criteria and next steps below. Task cards: `claude/tasks_faq_chatbot.md`.

Status: C0-D0-C1-C2-C3 done; C4 chat widget implemented; C5 pending (needs server/domain).

## **Revision 1.1: what changed and why**

Findings from the first live pipeline test (Colab sales spike) and the vague-query evaluation changed the plan:

1. **The conversational Administrative agent is removed.** Chat-driven data editing adds risk and effort without helping the customer-facing goal. Catalogue changes now go through the validated, idempotent import pipeline (FR-05), and relationship approval is done with a script or reviewed file.
2. **The customer sales flow is redesigned.** In testing, the LLM set a price bound in the wrong direction, recommended unsuitable products for vague requests, and invented reasons. The LLM now only interprets the request and selects among retrieved candidates; Python parses prices and renders every customer-visible fact (FR-03).
3. **Embeddings are justified.** Keyword search scored a 0.40 hit rate on the vague-query set, below the 0.70 threshold, so P4B moves ahead.
4. **The real catalogue is an Excel file, smaller than the IKEA CSV.** IKEA remains a prototype dataset only (Part II).
5. **Status:** P0 to P3 are done, P4A and P4D are done in their first form, and the Colab sales spike (P4S) is under manual test.
6. **Tooling decisions recorded** in Part V, section 5.

## **Revision 1.2: sales-logic hardening, hybrid retrieval, and speed**

Changes after the first manual spike and the hybrid retrieval evaluation:

1. **Sales logic moved into code.** Online-only, rating, cheaper/pricier, smalltalk and injection are parsed as code-side flags; injection and smalltalk return canned replies with no model call and no search. Strict `under`/`below`/`less than`/`cheaper than` bounds subtract 0.01 and `over`/`more than`/`above` bounds add 0.01, while `up to`/`budget`/`around` stay inclusive. Refinement-only follow-ups reuse the previous query/filters and skip the model. A reason validator drops unsupported numbers, colours/materials, and comparative or subjective claims.
2. **Hybrid retrieval landed.** The product layer uses exact NumPy vector search over normalised vectors, merged with keyword search; FAISS is reserved for a catalogue that outgrows exact search.
3. **Speed fix (E0).** FTS schema v2→v3 added a prefix index (`2 3 4`), the OR fallback was capped, and duplicate names were deduped. Over 45 cases p50 dropped 35.8→12.6 ms, p95 404.6→42.6 ms, and max 3,099.5→73.4 ms, with retrieval hit@10 0.9706, retrieval p@10 0.8299→0.8773, vague hit@10 0.400, and 0 constraint violations.

**My understanding:** We have already defined the destination. Now we need to define the engineering journey: what gets built, in what order, what depends on what, how we know each component works, and what we deliberately postpone.

I propose treating this as a small software product with a modular architecture, rather than a collection of AI experiments.

There is one important change to our starting point: **the IKEA CSV will be our initial product dataset and experimentation ground, not our final business database.** It gives us enough product variety to develop retrieval, categorisation and recommendation capabilities before importing your actual business catalogues.

# **Part I. Product requirements document**

# D2C AI Business Assistant & Intelligence Platform

**Version:** 1.0\
**Status:** Initial development specification\
**Initial language:** English\
**Primary language:** Python

## 1. Product vision

Build a modular AI-powered business platform that provides customer assistance, product discovery, review collection and analytical capabilities.

The system must use lightweight language models for language understanding and communication, while deterministic Python modules handle business operations, data validation, calculations and recommendation ranking.

The architecture must support multiple specialised agent identities without requiring separate model instances for each identity.

## 2. Business objectives

1. Provide product discovery and recommendations through WhatsApp and website chat.
2. Collect and structure customer feedback.
3. Verify purchases using order IDs or receipts.
4. Maintain separate product catalogues for multiple shops.
5. Maintain catalogue data through a validated, repeatable import pipeline with an audit trail (no conversational administrative agent in the initial scope).
6. Provide Python-powered business analytics and optimisation.
7. Build a product relationship graph using semantic, behavioural and curated information.
8. Maintain a small, readable, extensible codebase.

## 3. Initial operating constraints

- Laptop: 16 GB RAM.
- Storage: approximately 20 GB available.
- GPU: NVIDIA GPU, exact model to be established.
- Initial experimentation: Google Colab Free.
- Initial deployment: local or hosted inference, depending on benchmark results.
- Initial dataset: IKEA product catalogue CSV.
- Initial language: English.
- Expected future scale: multiple concurrent customer conversations, potentially around 100.

## 4. Functional requirements

### FR-01: Product data ingestion

The system shall:

- Import CSV product catalogues.
- Validate required columns and data types.
- Identify duplicate products.
- Preserve original identifiers.
- Support missing product descriptions.
- Generate a canonical internal product representation.
- Support separate shop catalogues.

### FR-02: Product intelligence

The system shall:

- Generate product embeddings.
- Retrieve products through semantic and keyword search.
- Support structured metadata filtering.
- Generate candidate product relationships.
- Store typed product relationships.
- Distinguish verified and inferred attributes.
- Allow human approval of proposed relationships through a command-line script or reviewed file.

### FR-03: Sales agent

The Sales agent shall:

- Understand customer requests.
- Extract preferences, budget, occasion and product interests.
- Retrieve relevant products.
- Apply availability and pricing constraints.
- Rank recommendations.
- Explain recommendations using verified product information.
- Parse price phrases ("under", "below", "over", "at least", with currency symbols) deterministically in Python. The LLM never decides whether a price is a minimum or a maximum.
- Treat `under`/`below`/`less than`/`cheaper than` as strict upper bounds (subtract 0.01) and `over`/`more than`/`above` as strict lower bounds (add 0.01); treat `up to`/`budget`/`around` as inclusive.
- Check the currency in the message against the market currency. On a mismatch, add a notice and skip price bounds.
- Translate vague needs (for example "keep my kids' toys tidy") into product-type search terms (for example "toy storage box") before retrieval.
- Handle online-only, rating, cheaper/pricier, smalltalk and injection phrases in code with no model call. Injection and smalltalk return canned replies with no search.
- Reuse the previous query and filters for refinement-only follow-ups and skip the model.
- Render each product's name, type, price, currency and URL in code from database fields. The LLM selects among the retrieved candidates by number and writes at most a short reason based on the product description.
- Validate reasons and drop unsupported numbers, colours/materials, and comparative or subjective claims.
- Allow the LLM to select no candidate. When nothing fits, return a fixed no-match reply and never present an unsuitable product.
- Ask permission before presenting promotional offers.

Sales message processing order: trim to 500 chars → empty asks → parse flags → injection → smalltalk → refinement without model → `extract_intent` → overwrite flags/prices from code → currency check → search → grounded compose → route in {search, refinement, smalltalk, injection, ask}.

### FR-04: Review agent

The Review agent shall:

- Receive customer feedback.
- Support order ID or receipt verification.
- Preserve original customer messages.
- Extract sentiment, aspects, complaints, suggestions and other relevant information.
- Produce validated structured records.
- Save reviews automatically after successful validation.

### FR-05: Catalogue maintenance

This replaces the former Administrative agent. Catalogue changes are made outside the chat interface.

The system shall:

- Update the catalogue by re-importing a source file through the validated pipeline (CSV or Excel, via a source mapper).
- Insert new rows, update changed rows and leave unchanged rows alone, without duplicates.
- Record every import run and every rejected row.
- Rebuild the search index after each import.
- Support human approval of proposed product relationships through a script or reviewed file.

### FR-06: Business analyst

The Analyst shall:

- Retrieve business datasets.
- Analyse sales and product performance.
- Identify trends and patterns.
- Compare shops and products.
- Evaluate discount scenarios.
- Perform controlled Python calculations.
- Return structured analytical results.
- Explain findings in natural language.

The initial implementation shall use predefined analytical functions rather than unrestricted Python execution.

### FR-07: Communication infrastructure

The system shall:

- Support WhatsApp and website chat.
- Identify the shop from the QR entry point or conversation metadata.
- Fix the market (country) by the shop entry point; the market is never chosen by the model or by the customer's text.
- Maintain conversation context.
- Route requests to the appropriate agent.
- Support multiple concurrent conversations.
- Isolate customer data and permissions.

### FR-08: Evaluation

The system shall:

- Maintain a fixed evaluation dataset.
- Measure product retrieval quality.
- Measure structured extraction accuracy.
- Test recommendation constraints.
- Maintain a vague-query set and a documented decision rule for when embeddings are required.
- Verify that every price and URL shown to a customer matches the database.
- Test database operations.
- Detect regressions after model or prompt changes.

## 5. Data architecture

The initial system shall use a relational database with flexible JSON attributes.

Core entities:

- Shops
- Products
- Product attributes
- Product embeddings
- Product relationships
- Customers
- Orders
- Order items
- Reviews
- Review aspects
- Inventory
- Prices
- Offers
- Sales transactions
- Agent activity
- Import runs and rejected rows (change audit trail)

SQLite shall be used initially, with PostgreSQL as the intended production database.

Vector retrieval uses exact NumPy search over normalised vectors, merged with keyword search; FAISS is reserved only if the catalogue outgrows exact search. The embedding model is `BAAI/bge-small-en-v1.5` (384 dimensions); embedding text is built from the canonical listing; vectors are stored under schema v3; and FTS uses a prefix index (`2 3 4`). A separate graph database is not required.

## 6. Agent architecture

Logical agents:

1. Sales
2. Review
3. Business Analyst

There is no conversational administrative agent. Catalogue maintenance is covered by FR-05.

Agents shall have separate instructions, permitted tools, output schemas and evaluation cases.

They may share one inference service and model.

The system shall use a lightweight task router rather than unrestricted autonomous agent-to-agent reasoning.

## 7. Product recommendation architecture

Recommendation shall use a hybrid approach:

1. Structured filtering.
2. Semantic vector retrieval.
3. Product relationship information.
4. Behavioural purchase patterns when transaction data becomes available.
5. Deterministic ranking.

The LLM shall interpret customer intent and explain recommendations. Python shall enforce business constraints and calculate ranking scores.

The LLM does not write customer-visible facts. Python renders product names, prices, currencies and links from database fields. The LLM may select among retrieved candidates and give a short reason, and it may decide that none fit.

## 8. Analytics architecture

The initial Analyst shall use predefined Python functions and controlled dataset access.

Future capabilities may include sandboxed Python execution, more sophisticated forecasting and optimisation.

Analytical outputs must include:

- Data sources.
- Analysis period.
- Methodology.
- Results.
- Assumptions and limitations.

## 9. Non-functional requirements

- Modular, readable Python code.
- Clear separation between business logic and LLM integration.
- Typed and validated data interfaces.
- No unrestricted database access for agents.
- Catalogue changes only through the validated import pipeline, with every run recorded.
- Customer-visible facts (price, availability, links) are produced by code from database fields, never generated by the model.
- Price constraints are parsed deterministically, not by the model.
- Original customer data must be preserved.
- Model outputs must not be treated as verified facts.
- Embeddings must be reproducible and versioned.
- Model inference must be replaceable without redesigning the business logic.
- Customer data must be isolated between shops where appropriate.

## 10. Initial acceptance criteria

The first integrated prototype is considered successful when:

1. The IKEA CSV imports successfully.
2. Products can be searched by keyword and semantic meaning.
3. Missing descriptions do not break ingestion.
4. Product relationships can be suggested and approved.
5. The Sales agent returns relevant, constraint-compliant recommendations, every price and link matches the database, and it can answer that nothing fits.
6. The Review agent produces valid structured review records.
7. The Analyst executes predefined Python analyses and explains the results.
8. Agents use shared data without exposing unauthorised operations.
9. Automated tests verify the principal workflows.

## 11. Explicitly deferred

The initial project will not require:

- Fine-tuning.
- HRM or hierarchical reasoning.
- Autonomous agent collaboration.
- A separate model for every agent.
- Neo4j or a dedicated graph database.
- Multilingual inference.
- Unrestricted generated-code execution.
- A conversational administrative agent (catalogue editing through chat).
- PostgreSQL before deployment (P9), and a visual workflow builder such as Langflow.
- Predictive discount optimisation without adequate sales data.
- Production-scale WhatsApp deployment before the local workflows are tested.

## 12. Definition of success

A small, maintainable system that can understand customer requests, retrieve verified product information, collect structured feedback, perform business analysis and safely manage business data.

The LLM should remain an interchangeable intelligence component rather than becoming the foundation of the business logic.

# **Part II. Initial dataset specification**

The IKEA CSV is a prototype dataset only. The real catalogue is an Excel file that is much smaller and has different columns. Supporting it should require only:

- a new source mapper (the importer already takes a `SourceMapper`),
- an Excel reader alongside the CSV reader (`.xlsx` through pandas),
- optional extra fields in the flexible `attributes` data, such as stock, if the real catalogue has them.

The database tables and search code should not need to change. With a much smaller catalogue, keyword search plus filters may cover most queries, and embedding it is cheap.

The P1 inspection identified 18 IKEA source columns. Preserve all 18 in each
listing's raw source row, then map them into the canonical schema.

## **1. Mapping the IKEA CSV**

| Original column      | Canonical field(s) | Treatment |
| -------------------- | ------------------ | --------- |
| `unique_id` | `source_listing_id` | Preserve as the source listing/row ID. |
| `product_id` | `source_product_id` | Convert to string; preserve the original typed value in `source_raw`. |
| `product_name` | `product_name` | Required listing content. |
| `product_type` | `product_type` | Optional listing content. |
| `product_measurements` | `measurements_raw` | Optional; retain the source format. |
| `product_description` | `description_original`; optionally `description_en` | Preserve source text; populate English text only when confirmed. |
| `main_category` | `main_category` | Optional listing content. |
| `sub_category` | `sub_category` | Optional listing content. |
| `product_rating` | `product_rating` | Optional numeric value. |
| `product_rating_count` | `product_rating_count` | Optional non-negative integer. |
| `badge` | `badge` | Optional source value. |
| `online_sellable` | `online_sellable` | Optional availability/sellability value. |
| `url` | `url` | Optional validated URL. |
| `price` | `price` | Required; parse as a decimal. |
| `currency` | `currency` | Required ISO 4217 currency code. |
| `discount` | `discount_raw`; optionally `discount_percentage` | Preserve raw; normalise only when understood. |
| `sale_tag` | `sale_tag` or `sale_tag_raw` | Map known values; preserve unknown values separately. |
| `country` | `country` | Convert source country name to ISO alpha-2; preserve original in `source_raw`. |

`source_system` is supplied by the importer (for example, `IKEA`). The
generated internal product ID and flexible `attributes` are managed by Avero.
Shop ownership belongs in a separate shop-product assignment, not on the
shared product. Fields such as tags, use cases, and embedding version may be
added as separate application-managed data when required.

The additional fields need not exist in the original CSV. They are generated or managed by our application.

## **2. Example of the transformed product record**

```

product = ProductRecord(
    source_system="IKEA",
    source_product_id="10018194",
)
listing = ProductListingRecord(
    product_id=product.id,
    source_listing_id="10018194-Australia",
    country="AU",
    currency="AUD",
    price="30.00",
    product_name="ORDNING",
    source_raw={
        "unique_id": "10018194-Australia",
        "product_id": 10018194,
        "product_name": "ORDNING",
        # Include the remaining original source columns unchanged.
    },
)

```

The values above are illustrative, not actual IKEA records. The shared product
can have additional listing records for other markets, each with its own
country, currency, price, URL, and source row.

### **Why this transformation matters**

We are separating three things:

- **Source data:** What the CSV actually contains.
- **Canonical data:** How our application understands and stores products.
- **Enriched data:** Additional information generated through embeddings, categorisation and relationship discovery.

This separation allows us to change the original dataset without rewriting the recommendation engine.

**Important dataset limitation:** IKEA's product ratings and rating counts are not sales transactions. They can help us experiment with popularity signals, but cannot establish which products sell more, which products are purchased together or which discounts improve sales.

We will eventually need real order-level data for those capabilities.

# **Part III. Step-by-step development DAG**

This is the most important part of the plan.

A DAG (Directed Acyclic Graph) represents tasks and their dependencies. A task can begin when its prerequisites are complete. Independent tasks can progress simultaneously.

I have divided the project into seven milestones, but the graph includes the actual dependencies rather than simply presenting a linear checklist.

## **1. Overall dependency graph**

```mermaid
flowchart TD
  P0["P0 Setup (done)"] --> P1["P1 Profiling (done)"] --> P2["P2 Schema (done)"] --> P3["P3 Database and ingestion (done)"]
  P3 --> P4A["P4A Keyword search (done)"]
  P3 --> P4D["P4D Evaluation (first set done)"]
  P3 --> P4S["P4S Sales spike (manual test)"]
  P3 --> P4B["P4B Embeddings (done)"]
  P3 --> P4C["P4C Model and agent infrastructure (partial)"]
  P3 --> P5B["P5B Product relationships"]
  P4A --> P5A["P5A Hybrid retrieval"]
  P4B --> P5A
  P4D --> P5A
  P5A --> P5C["P5C Recommendation engine"]
  P5B --> P5C
  P4S --> P6A["P6A Sales agent"]
  P4C --> P6A
  P5C --> P6A
  P4C --> P6B["P6B Review agent"]
  P4C --> P6D["P6D Analyst agent"]
  P6A --> P7["P7 Integration and evaluation"]
  P6B --> P7
  P6D --> P7
  P7 --> P8["P8 API and chat integration"] --> P9["P9 Deployment and load testing"]
  P9 -.-> F1["Future: real shop catalogue"]
  P9 -.-> F2["Future: orders and transactions"]
  F2 -.-> F3["Future: behavioural recommendations"]
  F2 -.-> F4["Future: forecasting and discounts"]
```

The important feature is that agent development, embeddings and search can progress independently once the database contract is established.

We should not wait for the entire AI system before building the other components.

## **2. Detailed execution plan**

**P0. Project environment**

Foundation

**Objective:** Establish a clean, reproducible development environment.

Tasks:

- Create Git repository.(done)
- Create Python virtual environment.(done)
- Install core dependencies.(done)
- Establish configuration management.(done)
- Establish logging and error handling.(done)
- Create basic project documentation.(done)

Deliverables:

- Working Python environment.
- Dependency file.
- Repository structure.
- Configuration template.

**Exit condition:** A clean environment can run the project and its tests.

**P1. Dataset inspection** (done)

**Objective:** Understand the IKEA dataset before designing transformations.

Tasks:

- Load CSV using Pandas.
- Inspect columns and data types.
- Count missing values.
- Identify duplicate identifiers.
- Inspect product categories.
- Analyse description lengths.
- Inspect measurement formats.
- Examine rating distributions.
- Identify inconsistent records.

Deliverables:

- Data profiling report.
- Data quality summary.
- List of required transformations.

**Exit condition:** We understand the dataset's actual structure and limitations.

**P2. Canonical schema** (Done)

**Objective:** Establish the internal product representation.

Tasks:

- Define product identifiers.
- Define required and optional fields.
- Define flexible attributes.
- Define shop ownership.
- Define validation rules.
- Define source-data preservation.

Deliverables:

- Pydantic product models.
- Schema documentation.
- Example validated records.

**Exit condition:** Valid and invalid records can be distinguished reliably.

**P3. Database and ingestion** (Done)

**Objective:** Create the central data foundation.

Tasks:

- Implement SQLite database.
- Create product and shop tables.
- Implement CSV import.
- Handle duplicates and updates.
- Store flexible attributes.
- Create database indexes.
- Implement import reports.

Deliverables:

- Working database.
- Repeatable ingestion pipeline.
- Database tests.

**Exit condition:** The dataset can be imported, queried and re-imported without accidental duplication.

**P4. Independent infrastructure modules**

These can be developed in parallel after P3.

**P4A. Search:** Keyword search, category filtering and structured queries. (Done: FTS5 keyword search with structured filters, schema-v3 prefix index, capped OR fallback, and name dedupe.)

**P4B. Embeddings:** Select a small embedding model, generate product representations, store vectors and implement similarity search. (Done: `BAAI/bge-small-en-v1.5`, 384 dimensions, exact NumPy vector search over normalised vectors, canonical listing embedding text. Benchmark on Colab T4 over 34,932 products: retrieval hit@10 1.000, vague hit@10 1.000; keyword baseline retrieval 0.971 / vague 0.400. `evaluation/embedding_benchmark_results.json` records the result.)

**P4C. Agent infrastructure:** Model interface (`core/model.py`) with an Ollama backend and a stub for tests, with hosted or other backends swappable; agent identities, prompt configuration, tool schemas and task routing. (Partly done: the model interface exists; routing is still to do.)

**P4D. Evaluation:** Build test questions, expected products, expected extraction outputs and validation metrics. (Done in first form: 35 retrieval cases and 10 vague cases; speed and retrieval metrics recorded for the E0 fix. The hybrid threshold sweep code exists but has not been run, so `evaluation/threshold_sweep.json` does not exist yet.)

**P4S. Sales spike (Colab):** A small end-to-end sales chat (intent, search, grounded answer, Gradio UI) to test whether the LLM part works before building more. (Done as a spike: manual M1 in progress/logged. Findings drove the FR-03 redesign: deterministic price parsing, product-noun query rewriting, select-and-render answers, and the later code-side flags/refinement/validator hardening.)

**Exit condition:** Each module can be tested independently.

**P5. Product intelligence**

Tasks:

- Implement hybrid retrieval.
- Generate candidate product relationships.
- Implement relationship types.
- Store relationship evidence and provenance.
- Implement human approval through a script or reviewed file.
- Develop recommendation ranking.
- Enforce budget and availability constraints.

Deliverables:

- Search engine.
- Relationship store.
- Recommendation engine.

**Exit condition:** Recommendations are relevant, explainable and satisfy hard business constraints.

**P6. Specialist agents**

**Sales:** Intent extraction with deterministic price parsing, retrieval, candidate selection by the LLM, and code-rendered responses (see FR-03).

**Review:** Order verification interface, review extraction and structured storage.

**Analyst:** Predefined Python analysis tools and natural-language explanations.

**Exit condition:** Each agent can independently complete its assigned workflows using validated tools.

**P7. Integration and evaluation**

Tasks:

- Connect agents to shared services.
- Test shop isolation.
- Test concurrent conversations.
- Test malformed model outputs.
- Test invalid operations.
- Test retrieval and recommendation quality.
- Measure inference latency.
- Verify that every price and link shown to a customer matches the database.

**Exit condition:** Core workflows pass the agreed acceptance tests.

**P8. Communication interfaces**

Tasks:

- Build FastAPI endpoints.
- Integrate website chatbot.
- Integrate WhatsApp.
- Implement QR-based shop identification.
- Implement session handling.
- Implement order verification integration.

**Exit condition:** Real users can complete the intended workflows.

**P9. Deployment**

Tasks:

- Configure model serving.
- Configure persistent database storage.
- Set up secrets and access control.
- Implement backups.
- Add monitoring.
- Perform load and failure testing.

**Exit condition:** The system can operate reliably outside the development environment.

# **Part IV. How we should organise the codebase**

I want to establish a rule early: **a module should represent a responsibility, not merely contain related code.**

We don't need 50 files. But we also shouldn't put everything in `main.py`.

My proposed initial structure:

```
business_assistant/
│
├── data/
│   ├── raw/
│   ├── processed/
│   └── database/
│
├── config/
│   └── settings.py
│
├── core/
│   ├── database.py
│   ├── schemas.py
│   └── model.py
│
├── agents/
│   ├── router.py
│   ├── sales.py
│   ├── reviews.py
│   └── analyst.py
│
├── intelligence/
│   ├── embeddings.py
│   ├── retrieval.py
│   ├── relationships.py
│   └── recommendations.py
│
├── services/
│   ├── catalogue.py
│   ├── reviews.py
│   ├── orders.py
│   └── analytics.py
│
├── tests/
│   ├── test_data.py
│   ├── test_retrieval.py
│   └── test_agents.py
│
├── scripts/
│   └── import_catalogue.py
│
├── requirements.txt
└── main.py
```

This is the eventual target, not a requirement to create every file immediately.

We create files when their corresponding DAG tasks begin.

## **Part V. Technical decisions that will influence the journey**

There are five things I particularly want to get right.

### **1. Don't over-engineer the embedding layer**

The IKEA dataset is our experimentation dataset, and the real catalogue is much smaller. Keyword search scored 0.40 on the vague-query set (threshold 0.70), so embeddings are justified. Re-check this on the real catalogue.

We should benchmark a few small embedding models and choose based on retrieval quality, memory consumption and speed.

A product should be embedded once, then re-embedded only when relevant information changes.

We should also store the embedding model name and version. Otherwise, changing models later can silently make vector comparisons invalid.

**Benchmark outcome (recorded):** chosen model `BAAI/bge-small-en-v1.5` (384 dimensions), Colab T4, 34,932 products. Retrieval hit@10 1.000, vague hit@10 1.000; keyword baseline retrieval 0.971 / vague 0.400 (see `evaluation/embedding_benchmark_results.json`). Hybrid with the benchmark-suggested `min_similarity=0.6399`: retrieval hit@10 0.971, p@10 0.844, vague hit@10 0.600, p@10 0.450, 0 constraint violations. The 0.6399 threshold was too strict (it cut good vague matches). The hybrid threshold is **pending sweep** until `evaluation/threshold_sweep.json` exists; the B5 sweep code exists but has not been run.

### **2. Product relationships should have provenance**

Every relationship should record where it came from:

| Source      | Example                        |
| ----------- | ------------------------------ |
| Semantic    | Similar product descriptions   |
| Behavioural | Frequently purchased together  |
| Taxonomic   | Same product category          |
| Curated     | Approved by a human reviewer   |
| Contextual  | Suitable for the same occasion |

This will let us distinguish an actual purchasing pattern from a model-generated suggestion.

### **3. Analytical Python must be deterministic**

The Analyst agent should initially select from predefined analytical functions.

Its outputs should be structured, with results, assumptions and data sources.

Later, we can allow more flexible Python execution in a restricted environment.

### **4. Evaluation begins before agents**

I don't want us to build a chatbot and then discover that it retrieves irrelevant products.

We'll maintain a small test collection from the beginning:

- Customer query.
- Expected relevant products.
- Required filters.
- Expected extracted information.
- Expected business constraints.

This becomes our regression test suite.

### **5. Use existing tools for commodity parts, build what carries our requirements**

- Model serving: Ollama behind our own model interface, so local, Colab and hosted models are interchangeable.
- Embeddings and vector search: `sentence-transformers` and FAISS.
- Spike interface: Gradio.
- Database: SQLite now, PostgreSQL at deployment (P9). The search module (FTS5) is the part that will need porting.
- Not used: Langflow or similar visual workflow builders. Our business rules, constraints and tests live in code.
- Built by us: business rules, price parsing, ranking, answer rendering, permissions and evaluation.

# **Part VI. Execution strategy and milestones**

Here is how I would organise the actual development effort.

| Milestone | Work                            | Completion criterion                       |
| --------- | ------------------------------- | ------------------------------------------ |
| M1        | Environment + dataset profiling | Dataset understood                         |
| M2        | Canonical schema + database     | Reliable product ingestion                 |
| M3        | Search + embeddings             | Relevant products retrieved                |
| M4        | Relationship engine             | Product graph generated and inspected      |
| M5        | Agent infrastructure            | Multiple identities operational            |
| M6        | Sales + Review agents           | Customer workflows work                    |
| M7        | Analyst agent                   | Python analytics                           |
| M8        | Integration + testing           | End-to-end prototype                       |
| M9        | Communication + deployment      | Usable application                         |

These milestones are dependency-based, not rigid calendar deadlines. Some can overlap.

## **What we deliberately won't build yet**

- Fine-tuning.
- Autonomous multi-agent reasoning.
- A dedicated graph database.
- Advanced forecasting.
- Unrestricted code generation.
- A conversational administrative agent.
- Production deployment for 100 concurrent users.

We will preserve the interfaces needed for these capabilities without paying their complexity costs today.

# **Part VII. Our immediate next step**

Current position: P0 to P3 are done; P4A, P4B, P4D and P4S are done in their first form; P4C is partly done (model interface exists, routing still to do). The sales flow now uses code-side flags, deterministic price bounds/currency checks, refinement-without-model, and a reason validator. Hybrid retrieval and the E0 speed fix are in place; the hybrid threshold is pending sweep.

Earlier next tasks (paused by Revision 1.3; the current plan is in `claude/tasks_faq_chatbot.md`):

1. Rerun M1 (manual spike) in GB with the latest sales-logic changes and record the log in `evaluation/spike_manual_log.md`.
2. Run the threshold sweep and set the hybrid defaults (produce `evaluation/threshold_sweep.json`).
3. Build the session store and API.
4. Build the website widget.
5. Add the WhatsApp channel.
6. Add guardrails and hosting.
7. Prepare the real Excel catalogue mapper.

Before using the IKEA dataset in a commercial application, check its source and licence.

## **How we will work together**

For each development task, I suggest we follow this cycle:

1. **Define the task**

   What are we building, and why?
2. **Define inputs and outputs**

   What enters the module? What should it produce?
3. **Implement**

   Write small, understandable Python modules.
4. **Test**

   Run actual examples and inspect results.
5. **Accept or revise**

   Only move forward when the task meets its acceptance criteria.

One final thing: when we select models, we will benchmark them against our own tasks rather than selecting the model with the highest general leaderboard score.

**My proposed first action is to upload&#x20;**`IKEA product catalog.csv`**.** We will inspect its actual contents, profile the data and finalise the canonical schema based on evidence. That gives us the first solid building block of the entire project.