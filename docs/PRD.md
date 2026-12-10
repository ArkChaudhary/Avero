# **Product Requirements Document (PRD)**

## **D2C AI Business Assistant & Intelligence Platform**

Project blueprint

Version 1.0

English-first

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

Build a modular AI-powered business platform that provides customer assistance, product discovery, review collection, business administration and analytical capabilities.

The system must use lightweight language models for language understanding and communication, while deterministic Python modules handle business operations, data validation, calculations and recommendation ranking.

The architecture must support multiple specialised agent identities without requiring separate model instances for each identity.

## 2. Business objectives

1. Provide product discovery and recommendations through WhatsApp and website chat.
2. Collect and structure customer feedback.
3. Verify purchases using order IDs or receipts.
4. Maintain separate product catalogues for multiple shops.
5. Provide an administrative assistant for controlled business data management.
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
- Allow human approval of proposed relationships.

### FR-03: Sales agent

The Sales agent shall:

- Understand customer requests.
- Extract preferences, budget, occasion and product interests.
- Retrieve relevant products.
- Apply availability and pricing constraints.
- Rank recommendations.
- Explain recommendations using verified product information.
- Ask permission before presenting promotional offers.

### FR-04: Review agent

The Review agent shall:

- Receive customer feedback.
- Support order ID or receipt verification.
- Preserve original customer messages.
- Extract sentiment, aspects, complaints, suggestions and other relevant information.
- Produce validated structured records.
- Save reviews automatically after successful validation.

### FR-05: Administrative agent

The Administrative agent shall:

- Search and inspect business data.
- Propose catalogue modifications.
- Propose price, stock and offer changes.
- Create product relationships.
- Request explicit confirmation before every modification.
- Maintain an audit trail.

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
- Administrative audit records

SQLite shall be used initially, with PostgreSQL as the intended production database.

FAISS shall initially provide vector retrieval. A separate graph database is not required.

## 6. Agent architecture

Logical agents:

1. Sales
2. Review
3. Administration
4. Business Analyst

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

## 8. Administrative analytics architecture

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
- Explicit confirmation for administrative writes.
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
5. The Sales agent returns relevant, constraint-compliant recommendations.
6. The Review agent produces valid structured review records.
7. The Admin agent proposes changes and waits for confirmation.
8. The Analyst executes predefined Python analyses and explains the results.
9. Agents use shared data without exposing unauthorised operations.
10. Automated tests verify the principal workflows.

## 11. Explicitly deferred

The initial project will not require:

- Fine-tuning.
- HRM or hierarchical reasoning.
- Autonomous agent collaboration.
- A separate model for every agent.
- Neo4j or a dedicated graph database.
- Multilingual inference.
- Unrestricted generated-code execution.
- Predictive discount optimisation without adequate sales data.
- Production-scale WhatsApp deployment before the local workflows are tested.

## 12. Definition of success

A small, maintainable system that can understand customer requests, retrieve verified product information, collect structured feedback, perform business analysis and safely manage business data.

The LLM should remain an interchangeable intelligence component rather than becoming the foundation of the business logic.

# **Part II. Initial dataset specification**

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

\#chatgpt-mermaid-\_r_1t9\_{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;fill:rgb(237, 237, 237);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-\_r_1t9\_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_1t9\_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_1t9\_ .error-icon{fill:rgb(48, 48, 48);}#chatgpt-mermaid-\_r_1t9\_ .error-text{fill:rgb(237, 237, 237);stroke:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_1t9\_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-\_r_1t9\_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-\_r_1t9\_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-\_r_1t9\_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-\_r_1t9\_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-\_r_1t9\_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-\_r_1t9\_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_1t9\_ .marker.cross{stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_1t9\_ svg{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;}#chatgpt-mermaid-\_r_1t9\_ p{margin:0;}#chatgpt-mermaid-\_r_1t9\_ .label{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_1t9\_ .cluster-label text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_1t9\_ .cluster-label span{color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_1t9\_ .cluster-label span p{background-color:transparent;}#chatgpt-mermaid-\_r_1t9\_ .label text,#chatgpt-mermaid-\_r_1t9\_ span{fill:rgb(237, 237, 237);color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_1t9\_ .node rect,#chatgpt-mermaid-\_r_1t9\_ .node circle,#chatgpt-mermaid-\_r_1t9\_ .node ellipse,#chatgpt-mermaid-\_r_1t9\_ .node polygon,#chatgpt-mermaid-\_r_1t9\_ .node path{fill:rgb(9, 23, 44);stroke:rgb(31, 78, 148);stroke-width:1px;}#chatgpt-mermaid-\_r_1t9\_ .rough-node .label text,#chatgpt-mermaid-\_r_1t9\_ .node .label text,#chatgpt-mermaid-\_r_1t9\_ .image-shape .label,#chatgpt-mermaid-\_r_1t9\_ .icon-shape .label{text-anchor:middle;}#chatgpt-mermaid-\_r_1t9\_ .node .katex path{fill:#000;stroke:#000;stroke-width:1px;}#chatgpt-mermaid-\_r_1t9\_ .rough-node .label,#chatgpt-mermaid-\_r_1t9\_ .node .label,#chatgpt-mermaid-\_r_1t9\_ .image-shape .label,#chatgpt-mermaid-\_r_1t9\_ .icon-shape .label{text-align:center;}#chatgpt-mermaid-\_r_1t9\_ .node.clickable{cursor:pointer;}#chatgpt-mermaid-\_r_1t9\_ .root .anchor path{fill:rgb(175, 175, 175)!important;stroke-width:0;stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_1t9\_ .arrowheadPath{fill:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_1t9\_ .edgePath .path{stroke:rgb(175, 175, 175);stroke-width:1px;}#chatgpt-mermaid-\_r_1t9\_ .flowchart-link{stroke:rgb(175, 175, 175);fill:none;}#chatgpt-mermaid-\_r_1t9\_ .edgeLabel{background-color:rgb(0, 0, 0);text-align:center;}#chatgpt-mermaid-\_r_1t9\_ .edgeLabel p{background-color:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_1t9\_ .edgeLabel rect{opacity:0.5;background-color:rgb(0, 0, 0);fill:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_1t9\_ .labelBkg{background-color:rgba(0, 0, 0, 0.5);}#chatgpt-mermaid-\_r_1t9\_ .cluster rect{fill:rgb(48, 48, 48);stroke:rgba(255, 255, 255, 0.15);stroke-width:1px;}#chatgpt-mermaid-\_r_1t9\_ .cluster text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_1t9\_ .cluster span{color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_1t9\_ div.mermaidTooltip{position:absolute;text-align:center;max-width:200px;padding:2px;font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:12px;background:rgb(48, 48, 48);border:1px solid rgba(255, 255, 255, 0.15);border-radius:2px;pointer-events:none;z-index:100;}#chatgpt-mermaid-\_r_1t9\_ .flowchartTitleText{text-anchor:middle;font-size:18px;fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_1t9\_ rect.text{fill:none;stroke-width:0;}#chatgpt-mermaid-\_r_1t9\_ .icon-shape,#chatgpt-mermaid-\_r_1t9\_ .image-shape{background-color:rgb(0, 0, 0);text-align:center;}#chatgpt-mermaid-\_r_1t9\_ .icon-shape p,#chatgpt-mermaid-\_r_1t9\_ .image-shape p{background-color:rgb(0, 0, 0);padding:2px;}#chatgpt-mermaid-\_r_1t9\_ .icon-shape .label rect,#chatgpt-mermaid-\_r_1t9\_ .image-shape .label rect{opacity:0.5;background-color:rgb(0, 0, 0);fill:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_1t9\_ .label-icon{display:inline-block;height:1em;overflow:visible;vertical-align:-0.125em;}#chatgpt-mermaid-\_r_1t9\_ .node .label-icon path{fill:currentColor;stroke:revert;stroke-width:revert;}#chatgpt-mermaid-\_r_1t9\_ .node .neo-node{stroke:rgb(31, 78, 148);}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].node rect,#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].cluster rect,#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-\_r_1t9\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-\_r_1t9\_-gradient);stroke-width:1px;}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].node .neo-line path{stroke:rgb(31, 78, 148);filter:none;}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-\_r_1t9\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-\_r_1t9\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_1t9\_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-\_r_1t9\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_1t9\_ .node text{font-size:14px;font-weight:600;letter-spacing:normal;fill:rgb(153, 206, 255);}#chatgpt-mermaid-\_r_1t9\_ .edgeLabels text{font-size:13px;font-weight:600;letter-spacing:-0.08px;fill:rgb(153, 206, 255);}#chatgpt-mermaid-\_r_1t9\_ .node tspan[font-weight="normal"],#chatgpt-mermaid-\_r_1t9\_ .edgeLabels tspan[font-weight="normal"]{font-weight:600;}#chatgpt-mermaid-\_r_1t9\_ .edgeLabel .label rect{opacity:1;rx:13px;ry:13px;fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-width:1px;}#chatgpt-mermaid-\_r_1t9\_ .node rect,#chatgpt-mermaid-\_r_1t9\_ .node circle,#chatgpt-mermaid-\_r_1t9\_ .node ellipse,#chatgpt-mermaid-\_r_1t9\_ .node polygon,#chatgpt-mermaid-\_r_1t9\_ .node path{fill:rgb(0, 40, 77);stroke:rgba(255, 255, 255, 0.1);stroke-width:1px;}#chatgpt-mermaid-\_r_1t9\_ .node rect{rx:16px;ry:16px;}#chatgpt-mermaid-\_r_1t9\_ .mermaid-decision .label-container{fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-dasharray:2,2;}#chatgpt-mermaid-\_r_1t9\_ .edgePaths .flowchart-link{stroke:rgb(175, 175, 175);stroke-width:1px;stroke-linecap:round;stroke-linejoin:round;}#chatgpt-mermaid-\_r_1t9\_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_1t9\_ :root{--mermaid-font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";}P0: Project setup andenvironmentP1: CSV inspection and dataprofilingP2: Canonical product schemaP3: Database and ingestionpipelineP4A: Product searchP4B: Embedding pipelineP4C: Agent infrastructureP4D: Evaluation frameworkP5A: Hybrid retrievalP5B: Product relationshipsP5C: Recommendation engineP6A: Sales agentP6B: Review agentP6C: Admin agentP6D: Analyst agentP7: Integration and evaluationP8: API and chat integrationP9: Deployment and loadtestingFuture: Real shop cataloguesFuture: Orders and transactiondataFuture: BehaviouralrecommendationsFuture: Sales forecasting anddiscount optimisation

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

**P3. Database and ingestion**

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

**P4A. Search:** Keyword search, category filtering and structured queries.

**P4B. Embeddings:** Select a small embedding model, generate product representations, store vectors and implement similarity search.

**P4C. Agent infrastructure:** Model serving, agent identities, prompt configuration, tool schemas and task routing.

**P4D. Evaluation:** Build test questions, expected products, expected extraction outputs and validation metrics.

**Exit condition:** Each module can be tested independently.

**P5. Product intelligence**

Tasks:

- Implement hybrid retrieval.
- Generate candidate product relationships.
- Implement relationship types.
- Store relationship evidence and provenance.
- Implement human approval.
- Develop recommendation ranking.
- Enforce budget and availability constraints.

Deliverables:

- Search engine.
- Relationship store.
- Recommendation engine.

**Exit condition:** Recommendations are relevant, explainable and satisfy hard business constraints.

**P6. Specialist agents**

**Sales:** Intent extraction, retrieval, recommendation and response generation.

**Review:** Order verification interface, review extraction and structured storage.

**Admin:** Data inspection, change proposals and explicit confirmation.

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
- Verify administrative confirmation.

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
│   ├── admin.py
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

There are four things I particularly want to get right.

### **1. Don't over-engineer the embedding layer**

Initially, we only have 60 real products, and the IKEA dataset will be our experimentation dataset.

We should benchmark a few small embedding models and choose based on retrieval quality, memory consumption and speed.

A product should be embedded once, then re-embedded only when relevant information changes.

We should also store the embedding model name and version. Otherwise, changing models later can silently make vector comparisons invalid.

### **2. Product relationships should have provenance**

Every relationship should record where it came from:

| Source      | Example                        |
| ----------- | ------------------------------ |
| Semantic    | Similar product descriptions   |
| Behavioural | Frequently purchased together  |
| Taxonomic   | Same product category          |
| Curated     | Approved by administrator      |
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
| M7        | Admin + Analyst agents          | Controlled operations and Python analytics |
| M8        | Integration + testing           | End-to-end prototype                       |
| M9        | Communication + deployment      | Usable application                         |

These milestones are dependency-based, not rigid calendar deadlines. Some can overlap.

## **What we deliberately won't build yet**

- Fine-tuning.
- Autonomous multi-agent reasoning.
- A dedicated graph database.
- Advanced forecasting.
- Unrestricted code generation.
- Production deployment for 100 concurrent users.

We will preserve the interfaces needed for these capabilities without paying their complexity costs today.

# **Part VII. Our immediate next step**

Next task: P0 + P1

I want to begin with the actual IKEA CSV rather than writing the LLM integration first.

The first development session should produce:

1. A clean Python environment.
2. A dataset inspection script.
3. A data quality report.
4. A category distribution report.
5. A missing-value report.
6. A preliminary canonical product schema.

**I would not generate embeddings yet.** First we need to understand what information is actually available and how it is distributed.

There is also one practical consideration: before using the IKEA dataset, check its source and licence, particularly if we later use it in a commercial application.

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