# GEMINI.md — Residual Edge Developer Guidelines

Welcome! This is the developer guidelines document for **Gemini (Antigravity)** to ensure consistency, safety, and efficiency when maintaining and extending the Residual Edge codebase.

---

## 🚀 Project Identity & Architecture
**Residual Edge** is a multi-strategy quantitative research and trading system designed for Indian equities (NSE/BSE). It features a unified realtime dashboard frontend that connects to several distinct back-end trading and research strategies:

1. **Strategy A (Idiosyncratic Residual Engine — Paper Only):** Succeeds through successive orthogonalization against the Nifty 50 and sectoral indexes. It targets a portfolio beta of $\pm0.15$. *Never executes real trades.*
2. **Strategy B (Saturated Capital Compounder — Live CNC):** Long-only dividend safety, cash flow, and longevity compounder using an Elastic-Net ranking model. Executes cash delivery (CNC) orders only using live capital.
3. **Strategy C (JARVIS Intraday Backtester — Research Only):** 1-minute historical intraday backtesting and Bayesian parameter optimization (via Optuna) with walk-forward validation and cost/slippage realism. *Never executes live orders.*
4. **Strategy D (Brahma-AI AI Infrastructure Tracker — Analytical):** Scrapes BSE/NSE disclosures and regulatory documents, uses structured LLM extractions (Claude/Gemini API) to track data center value chain bottlenecks, and calculates an Infrastructure Score. *Never executes live orders.*
5. **Strategy E (Medallion-X Statistical Arbitrage — Paper Only):** Deploys Engle-Granger cointegrated pairs trading with automatic weekly health checks and paper execution. *Never executes live orders.*

---

## 📖 Sources of Truth & Workflows
*   **[TASKS.md](file:///D:/Project/ResidualEdge/TASKS.md)**: The canonical build plan. Always read it at the start of a session and check off completed items inline in the same commit.
*   **[SESSION.md](file:///D:/Project/ResidualEdge/SESSION.md)**: The session logging file.
    *   **Start of Session**: Read the last entry to catch up on recent changes and blockers.
    *   **End of Session**: Write a structured summary covering: *What changed*, *Safety/correctness guarantees*, *Full test suite status*, *What's next*, and *Blockers*.
*   **Scope limit**: Implement **one task per session** wherever possible to maintain focus and prevent safety slips.

---

## 🛠️ Commands Cheatsheet (Windows PowerShell)

All commands are run from the project root using standard PowerShell (`pwsh`) syntax:

### 1. Stack Lifecycle Management
The `ResidualEdge.ps1` script controls PostgreSQL (via Docker), the Python SSE server, and the Vite React frontend:
```powershell
# Start the stack in development mode (hot-reloads, debug logging)
.\ResidualEdge.ps1 dev start

# Start the stack in production mode (optimised builds, multi-worker SSE)
.\ResidualEdge.ps1 prod start

# Check the status of all services
.\ResidualEdge.ps1 dev status

# Stop all running services
.\ResidualEdge.ps1 dev stop
```

### 2. Python Testing
Run the test suite using the system Python installation:
```powershell
# Run the entire test suite
python -m pytest

# Run safety tests only (critical before execution changes)
python -m pytest tests/test_strategy_a_safety.py -v
python -m pytest tests/test_strategy_b_safety.py -v
python -m pytest tests/test_strategy_e_safety.py -v
```

### 3. Database Migrations (Alembic)
Altering schemas without Alembic risk data loss in production. Do not run `create_all()`.
```powershell
# Apply all pending migrations to the SQLite/Postgres DB
alembic upgrade head

# Generate a new migration script automatically after modifying models
alembic revision --autogenerate -m "description_of_change"
```

---

## 🔒 Strict Safety Rules

The following safety rules are non-negotiable and must be enforced at the code and test levels:

| Strategy | Allowed Execution Mode | Broker Endpoint Network Calls Allowed | Enforcement Mechanism |
| :--- | :--- | :--- | :--- |
| **Strategy A** | Paper-Only | **NO** | Blocked in virtual matcher; verified by [test_strategy_a_safety.py](file:///D:/Project/ResidualEdge/backend/tests/test_strategy_a_safety.py). |
| **Strategy B** | Live & Paper | **YES** *(CNC Only)* | Restricts transactions strictly to CNC cash delivery orders (no margin/leverage). |
| **Strategy C** | Research-Only | **NO** | No order routing layer exists; credentials (`ACCESS_TOKEN`) are masked in logs. |
| **Strategy D** | Analytical-Only | **NO** | Fully isolated research crawler. No broker SDK imports are permitted. |
| **Strategy E** | Paper-Only | **NO** | Constant `STRATEGY_E_LIVE_ORDERS_ENABLED = False` checked by `_assert_paper_only()`; verified by [test_strategy_e_safety.py](file:///D:/Project/ResidualEdge/backend/tests/test_strategy_e_safety.py). |
| **Daily Brief** | Advisory-Only | **NO** | No broker SDK imports allowed. SELECT-only access on execution tables. Core execution logic cannot query `research_*` tables. |

### Volatility Ceiling Gatekeeper
The system implements a risk gatekeeper that intercepts all allocation signals for Strategies A and B. If rolling 14-day annualized volatility breaches the configured ceiling (`RISK_VOL_THRESHOLD_DEFAULT`), allocations are blocked immediately regardless of alpha model conviction.


---

## 💻 Code Style & Technical Conventions

### 1. Python Code (Backend)
*   **Typing**: All code must include type annotations (`from __future__ import annotations` at the top of files). Validate using standard patterns.
*   **Error Handling**: Never use bare `except:`. Catch explicit exceptions and log stack traces using the appropriate logger (`log = logging.getLogger(__name__)`).
*   **Config Management**: Always define configuration parameters in `config.py` loaded from environment variables using `os.getenv()`. Create a fallback for development. Add placeholder comments to [.env.example](file:///D:/Project/ResidualEdge/backend/.env.example).
*   **Testing**: Write pytest unit or integration tests alongside modules. Place safety tests in `backend/tests/`.

### 2. TypeScript & React (Frontend)
*   **Theme Integration**: Do not use ad-hoc colors or inline styling coordinates. Reference variables from [theme.ts](file:///D:/Project/ResidualEdge/frontend/src/theme.ts) (such as `C` for CSS color hex codes and `FONT` for font-family constants) to keep styling aligned with the deep-navy and gold aesthetics.
*   **State Split**: Keep high-frequency data slices (like tick prices, real-time beta, server uptime) isolated from low-frequency slices (holdings updates, static logs) to avoid unnecessary page re-renders.
*   **Performance**: Use `useMemo` for heavy SVG layouts (like `NavChart`) and `useCallback` to prevent continuous function recreations.
*   **Safety**: Wrap complex components in the custom [ErrorBoundary](file:///D:/Project/ResidualEdge/frontend/src/components/ErrorBoundary.tsx) to prevent full-screen unmounting on partial-panel crashes.

---

## 🛠️ Gemini Agent Working Guidelines

As the Antigravity AI assistant, optimize your interaction patterns:
1.  **File Modification**: 
    *   Use `replace_file_content` for editing a single contiguous block of code.
    *   Use `multi_replace_file_content` for non-adjacent edits across a single file. Do not run parallel edit calls on the same file.
2.  **Interaction Guidelines**:
    *   Be concise and focused. Do not verbose-summarize created artifacts in the chat response.
    *   Use clickable file/symbol links in your responses formatted as standard markdown links using the `file://` scheme and forward slashes (e.g. `[config.py](file:///D:/Project/ResidualEdge/backend/config.py)`).
    *   For design ambiguities or choosing implementation trade-offs, invoke `ask_question`.
    *   Recommend useful slash commands like `/goal` (long runs) or `/grill-me` (interactive alignment) to the user when applicable.
