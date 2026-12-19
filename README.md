# Gramik Price Intelligence — AI-Powered Price Clustering & Retailer Communication Platform

Automated agricultural input price intelligence, Scikit-learn K-Means price clustering, threshold alerting, stateful WhatsApp chatbot, and human agent routing platform built for Gramik's Uttar Pradesh retailer network.

---

## 1. Problem Statement & Solution

### Problem
Gramik supplies seeds, fertilisers, crop protection, and crop nutrition products to retailers across Uttar Pradesh (Lucknow, Barabanki, Sitapur, Kanpur). SKU prices fluctuate frequently across dark stores and districts based on supply conditions and demand. Previously, sales teams manually broadcast price updates over WhatsApp, leading to delayed notifications, inconsistent quotes, missed order opportunities, and unrouted retailer inquiries.

### Solution
Gramik Price Intelligence automates the full lifecycle:
1. **Scheduled & On-Demand Price Ingestion**: Captures hourly (or 1–2 minute demo) SKU-location price runs in PostgreSQL while preserving complete historical audit trails.
2. **ML Price Clustering Engine**: Groups comparable SKU-location prices using Scikit-learn **K-Means** (never mixing unrelated SKUs) and tracks deterministic cluster evolution across runs via member-overlap matching.
3. **Targeted Threshold Alerts**: Detects `>= 2%` price movements and notifies only affected retailers via an interchangeable WhatsApp messaging interface with idempotency and retry handling.
4. **Stateful Bilingual Chatbot & Human Routing**: Supports Hindi/English onboarding, live DB-backed price queries, cart/order placement, order status checks, and cluster-aware human agent handover.
5. **Real-Time B2B SaaS Dashboard**: Provides live price management, cluster exploration, audit logs, WhatsApp chat simulator, agent console, order management, and WebSocket live updates.

---

## 2. System Architecture

```mermaid
flowchart TD
    Scheduler["APScheduler / Manual Trigger"] --> Sim["Price Simulator (price_simulator.py)"]
    Sim --> PG[("PostgreSQL (17 Tables)")]
    Sim --> ML["Scikit-learn K-Means Engine (clustering_service.py)"]
    ML --> PG
    ML --> Alert["Alert Service (alert_service.py)"]
    Alert --> Provider["MessagingProvider Interface"]
    Provider --> SimProv["SimulatorProvider"]
    Provider --> TwilioProv["TwilioWhatsAppProvider"]
    Provider --> MetaProv["MetaWhatsAppProvider"]
    SimProv --> Bot["Stateful Chatbot (chatbot_service.py)"]
    TwilioProv --> Bot
    MetaProv --> Bot
    Bot --> Routing["Human Agent Routing (routing_service.py)"]
    Bot --> PG
    Routing --> WS["FastAPI WebSockets (/ws/updates)"]
    WS --> UI["React + Vite + Tailwind Dashboard"]
    API["FastAPI REST APIs"] --> PG
    UI --> API
```

---

## 3. Technology Stack & Selection Rationale

| Layer | Technology | Rationale |
| :--- | :--- | :--- |
| **Frontend** | React 18, Vite, JavaScript, Tailwind CSS, Recharts, Axios, React Router, Lucide React | Fast HMR builds, clean SaaS component styling, responsive Recharts analytics, and accessible native `<dialog>`/table semantics |
| **Backend** | Python 3.12, FastAPI, Uvicorn, Pydantic v2, pydantic-settings | Async WebSockets, automatic OpenAPI docs, strict schema validation, and clean service-layer separation |
| **Database & ORM** | PostgreSQL 18, SQLAlchemy 2.0, Alembic | ACID transactions for price runs and orders, unique constraints for idempotency, and versioned schema migrations |
| **Machine Learning** | Scikit-learn (`KMeans`, `StandardScaler`, `silhouette_score`), Pandas, NumPy | Deterministic, explainable unsupervised clustering on numerical price features without unnecessary LLM overhead |
| **Background Jobs** | APScheduler (`BackgroundScheduler`) | Lightweight in-process cron/interval scheduling with `max_instances=1` overlap prevention |
| **Auth & Security** | JWT (`python-jose`), `bcrypt`, HMAC/Twilio signature validation | Stateless role-based authorization (`admin` / `agent`) and verified external webhooks |
| **Testing** | Pytest, FastAPI `TestClient`, Vitest, React Testing Library | Real PostgreSQL integration tests and fast frontend interaction tests |

---

## 4. Folder Structure

```text
GramikAi/
├── .env.example
├── .gitignore
├── README.md
├── render.yaml
├── backend/
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── security.py
│   │   ├── seed_data.py
│   │   ├── websocket_manager.py
│   │   ├── models/__init__.py
│   │   ├── schemas/__init__.py
│   │   ├── routers/
│   │   │   ├── agents.py
│   │   │   ├── auth.py
│   │   │   ├── chat.py
│   │   │   ├── clusters.py
│   │   │   ├── conversations.py
│   │   │   ├── dashboard.py
│   │   │   ├── health.py
│   │   │   ├── notifications.py
│   │   │   ├── orders.py
│   │   │   ├── prices.py
│   │   │   ├── products.py
│   │   │   ├── retailers.py
│   │   │   ├── settings.py
│   │   │   └── webhooks.py
│   │   └── services/
│   │       ├── alert_service.py
│   │       ├── chatbot_service.py
│   │       ├── clustering_service.py
│   │       ├── config_service.py
│   │       ├── price_simulator.py
│   │       ├── routing_service.py
│   │       └── messaging/
│   │           ├── base.py
│   │           ├── factory.py
│   │           ├── meta_provider.py
│   │           ├── simulator_provider.py
│   │           └── twilio_provider.py
│   └── tests/
│       ├── conftest.py
│       ├── test_alerts_and_messaging.py
│       ├── test_chatbot_and_routing.py
│       └── test_pricing_and_clustering.py
└── frontend/
    ├── index.html
    ├── package.json
    ├── vercel.json
    ├── vite.config.js
    └── src/
        ├── App.jsx
        ├── index.css
        ├── main.jsx
        ├── api/client.js
        ├── components/
        │   ├── Layout.jsx
        │   └── ModalDialog.jsx
        ├── context/
        │   ├── AuthContext.jsx
        │   └── WebSocketContext.jsx
        ├── pages/
        │   ├── AgentConsolePage.jsx
        │   ├── ClusterChangesPage.jsx
        │   ├── ClustersPage.jsx
        │   ├── DashboardPage.jsx
        │   ├── LoginPage.jsx
        │   ├── OrdersPage.jsx
        │   ├── PricesPage.jsx
        │   ├── RetailersPage.jsx
        │   ├── SettingsPage.jsx
        │   └── SimulatorPage.jsx
        └── test/
            ├── App.test.jsx
            └── setup.js
```

---

## 5. Database Schema

PostgreSQL stores 17 relational tables managed by Alembic:
- **Catalog & Geography**: `product` (SKU, aliases, category, brand, pack size), `location` (district, dark store, PIN code).
- **Pricing**: `price_run`, `price_current` (unique `(sku_id, location_id)`), `price_history` (unique `(run_id, sku_id, location_id)`).
- **ML Clustering**: `cluster` (`stable_cluster_key`, min/max/avg, silhouette score, assigned `agent_id`), `cluster_member`, `cluster_change_log` (`CREATED`, `REMOVED`, `RANGE_CHANGED`, `MEMBER_MOVED`).
- **Retailers & Agents**: `retailer` (unique `phone`), `retailer_cluster` (unique `(retailer_id, cluster_id)`), `agent` (hashed password, role, `active` flag).
- **Messaging & Orders**: `conversation` (DB-persisted `state`, `status`, `context_json`), `message` (unique `wa_message_id` when present), `orders` (`order_number`), `order_items`, `notification_log` (unique `notification_key`), `system_config`.

---

## 6. Price Ingestion, Clustering & Alert Methodology

### Price Ingestion Workflow (`price_simulator.py`)
- Acquires an exclusive lock (`_run_lock`) so scheduled APScheduler runs and manual runs never overlap.
- Creates a `PriceRun`, updates `PriceCurrent` (storing `previous_price`), and inserts `PriceHistory` inside a single PostgreSQL transaction.
- Duplicate `run_id` reprocessing is blocked via `(run_id, sku_id, location_id)` checks and unique constraint.

### K-Means Clustering Methodology (`clustering_service.py`)
1. **Comparable Product Isolation**: Prices are grouped strictly by `sku_id` before clustering so unrelated SKUs (e.g., DAP 50kg vs. Urea 45kg) are never merged.
2. **Feature Engineering & Scaling**: For each SKU-location row, features are `[price, (price - median_price) / median_price]`, standardized with `StandardScaler`. District names are **not** numerically encoded.
3. **K Validation & Fallback**: `effective_k = min(configured_k, n_samples, n_unique_prices)`. Groups with `< 2` samples or zero price variance safely fall back to `single_group_fallback`. Silhouette score is computed when `2 <= effective_k <= n_samples - 1`.
4. **Stable Cluster Matching**: New K-Means clusters are sorted deterministically by `(avg_price, min_price)` and matched 1-to-1 against previous active clusters using **maximum `(sku_id, location_id)` member overlap**, not raw K-Means integer IDs. This prevents false `CREATED`/`REMOVED` logs when K-Means permutes centroid labels.
5. **Audit Logging**: Logs `CREATED`, `REMOVED`, `RANGE_CHANGED`, and `MEMBER_MOVED` in `cluster_change_log`.

### Alert Threshold Logic (`alert_service.py`)
- Computes `percentage_change = ((new_price - old_price) / old_price) * 100`.
- Triggers when `abs(percentage_change) >= threshold` (default `2.0%`, configurable in Settings).
- Targets **only** retailers linked via `retailer_cluster` in the affected dark store's district.
- Enforces idempotency via unique `notification_key = run:{run_id}:retailer:{retailer_id}:sku:{sku_id}` and retries transient send failures up to 2 times.

---

## 7. WhatsApp Integration, Chatbot & Agent Routing

- **Interchangeable Providers (`services/messaging/`)**: `MessagingProvider` abstract base class implemented by `SimulatorProvider`, `TwilioWhatsAppProvider` (with `X-Twilio-Signature` validation), and `MetaWhatsAppProvider` (with `X-Hub-Signature-256` HMAC validation). Missing Twilio/Meta credentials automatically fall back to `SimulatorProvider`.
- **Stateful Chatbot (`chatbot_service.py`)**: All state (`ONBOARDING_LANG` -> `ONBOARDING_SHOP` -> `ONBOARDING_NAME` -> `ONBOARDING_PIN`, `SKU_MENU`, `AWAITING_QTY`, `CONFIRMING_ORDER`, `WAITING_AGENT`, `AGENT_ACTIVE`) is stored in PostgreSQL `conversation.state` and `context_json`. Supports Hindi & English, live DB price queries, order placement (`#GRM-...`), order status lookup, and duplicate `wa_message_id` protection.
- **Human Agent Routing (`routing_service.py`)**: Routes handover requests to the relevant cluster's assigned agent. If that agent is inactive, automatically selects the active agent with the fewest open/waiting/active conversations while preserving cluster context.
- **Real-Time Updates**: Authenticated WebSocket endpoint `/ws/updates?token=<jwt>` pushes `price_update_completed`, `cluster_recalculated`, `new_price_alert`, `new_retailer_message`, `new_agent_conversation`, `agent_reply`, and `conversation_resolved` events to connected clients.

---

## 8. Key API Endpoints

- `GET /api/health` — Service, DB, simulator & provider status
- `POST /api/auth/login`, `GET /api/auth/me` — JWT authentication
- `GET /api/dashboard/stats|price-trends|cluster-distribution|recent-activity`
- `GET|POST|PUT /api/products`
- `GET /api/prices`, `GET /api/prices/history`, `GET /api/prices/current/{sku_id}`, `POST /api/prices/run`, `POST /api/prices/update`, `GET /api/prices/runs`, `POST /api/prices/simulator/start|stop`
- `GET /api/clusters`, `GET /api/clusters/{id}`, `GET /api/clusters/{id}/members`, `GET /api/clusters/{id}/trends`, `POST /api/clusters/recalculate`, `GET /api/cluster-changes`
- `GET|POST|PUT /api/retailers`, `GET /api/retailers/{id}`
- `GET /api/agents`, `GET /api/agents/{id}/conversations`, `PATCH /api/agents/{id}`
- `GET /api/conversations`, `GET /api/conversations/{id}`, `POST /api/conversations/{id}/assign|resolve|messages`
- `GET|POST /api/orders`, `PUT /api/orders/{id}/status`
- `POST /api/chat/simulator/webhook`, `GET /api/chat/conversations/{id}`, `POST /api/chat/conversations/{id}/message`
- `POST /api/webhooks/twilio`, `GET|POST /api/webhooks/meta`
- `GET /api/notifications`, `POST /api/notifications/test`
- `GET|PUT /api/settings`

---

## 9. Setup, Seed, Run & Testing Instructions

### Environment Variables
Copy `.env.example` to `.env` and set `DATABASE_URL`, `APP_SECRET_KEY`, and `JWT_SECRET_KEY`. Twilio and Meta variables are optional when `MESSAGING_PROVIDER=simulator`.

### Database & Seed Setup
```bash
createdb gramik_price_intel
createdb gramik_test
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed_data
```

### Run Backend & Frontend Locally
```bash
# Terminal 1: Backend (port 8000)
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000

# Terminal 2: Frontend (port 5173)
cd frontend
npm install
npm run dev
```
Demo login accounts (seeded):
- **Admin**: `admin@gramik.in` / `admin123`
- **Agents**: `rajesh@gramik.in`, `priya@gramik.in`, `amit@gramik.in`, `sunita@gramik.in` / `gramik123`

### Automated Tests
```bash
# Backend Pytest (runs against PostgreSQL gramik_test)
cd backend && .venv/bin/pytest -v

# Frontend Vitest
cd frontend && npm test
```

---

## 10. Deployment Notes (Render & Vercel)
- **Backend (Render)**: `render.yaml` configures build (`pip install -r backend/requirements.txt && alembic upgrade head`) and start (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`). Provision Render PostgreSQL and set `DATABASE_URL`, `FRONTEND_URL`, `JWT_SECRET_KEY`, `APP_SECRET_KEY`.
- **Frontend (Vercel)**: `frontend/vercel.json` handles SPA rewrites. Set `VITE_API_URL` and `VITE_WS_URL` pointing to the Render backend URL.

---

## 11. Known Limitations, Feature Status & AI Disclosure

- **Completed**: All 17 PostgreSQL tables & Alembic migration, 28 SKUs / 4 UP districts / 108 retailers / 5 agents+admin / 24 hourly price runs seed, APScheduler price simulator, Scikit-learn K-Means clustering + overlap matching + change logs, 2% threshold alerts with idempotency, Hindi/English stateful WhatsApp bot, human agent routing with inactive-agent fallback, Twilio & Meta webhook signature validation, JWT + WebSocket real-time console, all 9 React dashboard pages, Pytest & Vitest suites.
- **Limitations**: Meta Cloud API `get_delivery_status` relies on webhook status updates rather than polling Graph API; frontend Vite proxy assumes local backend on port 8000 unless `VITE_API_URL` is configured for production.
- **AI Tool Usage Disclosure**: AI coding assistance was used to accelerate boilerplate generation, test scaffolding, and UI layout implementation. **No LLM or generative AI is used for price clustering or decision-making**—all clustering is performed deterministically via Scikit-learn `KMeans`, `StandardScaler`, and rule/state-machine logic in Python.
