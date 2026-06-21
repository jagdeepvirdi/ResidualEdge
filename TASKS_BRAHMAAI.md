# Project: Brahma-AI (Indian AI Infrastructure Investment Tracker)
## Objective
Automate the discovery and scoring of Indian stock market (NSE/BSE) equities positioned to capture the physical bottleneck layer of the AI boom (Power, Grid Transmission, High-Density Cooling, Industrial Real Estate). The system must ingest raw corporate disclosures, parse them using LLM agents, score them based on structural metrics, and present them in a web dashboard.

---

## 🚀 PHASE 1: Data Ingestion & Scraper Pipeline
**Goal:** Establish reliable, daily pipelines to capture raw text data, PDFs, and regulatory disclosures before the rest of the retail market.

- [ ] **Task 1.1: Corporate Announcement Scraper (BSE/NSE)**
  - Build an automated scraper targeting the corporate filings page of BSE/NSE.
  - Implement request-throttling and user-agent rotation to prevent IP blocking.
  - Filter daily uploads for specific sectors: Capital Goods, Power, Electrical Equipment, Industrial Construction, and Real Estate.
  - **Deliverable:** A script that checks daily at 4:30 PM IST and downloads newly uploaded PDFs (Investor Presentations, Earnings Call Transcripts, Capacity Expansion Notifications).

- [ ] **Task 1.2: Regulatory & Industry Intelligence Feed**
  - Create scrapers for the Central Electricity Authority (CEA) monthly status reports and the Ministry of Power circulars.
  - Set up an RSS/Web scraper feed tracking top real estate consulting databases (JLL India, CBRE India, Knight Frank) specifically looking for data center market reports.
  - **Deliverable:** Downloader modules that save raw PDFs/HTML into a structured data landing directory (`/data/raw/`).

- [ ] **Task 1.3: Fundamental Financial Data Sync**
  - Integrate a financial API (e.g., `yfinance`, NSETools, or Zerodha Kite Connect API) to pull core lagging metrics.
  - Capture: Current P/E ratio, Debt-to-Equity ratio, Trailing 12-Month (TTM) Revenue Growth, and Market Capitalization.
  - **Deliverable:** A daily cron sync that populates a baseline stock catalog database table.

---

## 🧠 PHASE 2: LLM Extraction & Processing Engine
**Goal:** Process massive unstructured PDF text into clean, structured numerical fields using an LLM pipeline.

- [ ] **Task 2.1: Document Parsing & Text Chunking**
  - Implement a PDF text-extraction engine using libraries like `pypdf`, `pdfplumber`, or `Marker`.
  - Build a semantic chunking pipeline (via `LangChain` or `LlamaIndex`) to process massive documents without losing context.
  - **Deliverable:** A pre-processing module that transforms multi-page PDFs into clean, normalized text objects.

- [ ] **Task 2.2: Structured LLM Extraction Agent**
  - Design a robust extraction pipeline using an LLM (Claude API / OpenAI API / Local Ollama instance) leveraging **Structured Outputs (JSON Mode)**.
  - **The Extraction Schema:** Force the model to return exactly:
    - `datacenter_exposure` (Boolean: True if explicitly serving data centers/hyperscalers/AI chips)
    - `capacity_mw_announced` (Integer: Megawatts of power generation or server load capacity added)
    - `order_book_cr` (Float: Current total order backlog value in INR Crores)
    - `bottleneck_category` (Enum: [Power, Transmission, Cooling, Land, None])
    - `confidence_score` (Float: 0.0 to 1.0 based on clarity of the text evidence)
  - **Deliverable:** A processing loop that picks up raw text chunks, runs the prompt, and returns strict JSON output.

- [ ] **Task 2.3: Data Validation & Database Persistence**
  - Set up a robust relational database (PostgreSQL with `pgvector` for potential future vector search, or SQLite for v1).
  - Implement strict data validation to catch corrupt LLM outputs or missing fields.
  - **Deliverable:** Database tables linking stock tickers to historical quarterly metrics extracted by the AI.

---

## 📊 PHASE 3: Quantitative Scoring & "Anti-Hype" Engine
**Goal:** Run mathematical logic on top of the structured data to rank companies based on physical reality instead of narrative fluff.

- [ ] **Task 3.1: The Bottleneck Score Calculator**
  - Implement the system's core ranking algorithm:
    $$\text{Infrastructure Score} = \frac{\text{Order Book Growth (YoY)} \times \text{Capex Allocation}}{\text{Trailing P/E Ratio}}$$
  - Heavily weight companies with verified order book inflows over multiple quarters.
  - **Deliverable:** A script that recalculates the "Infrastructure Score" for the entire tracking universe daily after the financial data sync.

- [ ] **Task 3.2: The "Hype / API Wrapper" Filter**
  - Build a programmatic flagger for the "Software Hype Trap".
  - If a company mentions "AI", "Machine Learning", or "Generative Intelligence" > 5 times in a text filing, but has zero physical Capex, zero order book allocation, and a P/E ratio greater than 80, flag it automatically as **"High Hype Risk"**.
  - **Deliverable:** A risk categorization flag attached to every asset profile in the database.

---

## 💻 PHASE 4: Frontend Web Dashboard
**Goal:** Build a sleek, lightning-fast UI to visualize the system's findings and act as an investment command center.

- [ ] **Task 4.1: API Layer Development**
  - Build a fast API layer (using Python `FastAPI` or Node.js `Express`) to serve sorted stock data, risk rankings, and historical extraction logs.
  - **Deliverable:** Secure API endpoints (`/api/v1/stocks`, `/api/v1/stocks/{ticker}/filings`).

- [ ] **Task 4.2: Core Dashboard UI Layout**
  - Build a responsive web dashboard (React, Next.js, or simple Streamlit/Gradio if optimizing for extreme speed to production).
  - Include key visual sections:
    - **The Leaderboard:** A table sortable by Infrastructure Score, Bottleneck Category, and Order Book value.
    - **The Bottleneck Map:** A breakdown showing market concentration across categories (e.g., "60% of data center growth is currently blocked by Power Grid capacity").
    - **The Anti-Hype Wall:** A clear list highlighting stocks with high narrative mentions but low physical capacity.

- [ ] **Task 4.3: AI-Generated Investment Briefings**
  - Create a detail page for each stock. When clicked, it displays the exact sentences from the corporate PDFs that triggered the high infrastructure score.
  - Highlight the exact text snippet where management discusses data center operators, grid substations, or transformer manufacturing capacity.
  - **Deliverable:** A component displaying text evidence alongside financial fundamentals.

---

## 🛠️ PHASE 5: Automation, Alerts & Monitoring
**Goal:** Turn the system into an autonomous loop that works without manual execution.

- [ ] **Task 5.1: Workflow Orchestration & Cron Jobs**
  - Bundle the pipeline scripts into a sequential workflow using `Cron`, `GitHub Actions`, or a lightweight runner like `Prefect`/`Airflow`.
  - Set the automation schedule: Run daily at 6:00 PM IST (post-market close and filing uploads).

- [ ] **Task 5.2: Telegram / Webhook Alpha Alerts**
  - Build an alerting script connected to a messaging API (Telegram Bot or Discord Webhook).
  - Trigger an immediate alert if:
    1. A company's `order_book_cr` increases by more than 30% in a single disclosure.
    2. A company previously marked `datacenter_exposure = False` changes to `True`.
  - **Deliverable:** Real-time push notifications delivered straight to your desktop/phone.