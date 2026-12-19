# Mine Yara Monorepo

Mine Yara is a mobile app with an AI agent that helps people with their personal finances. From the user's financial information, the agent produces a diagnosis and builds concrete plans to:

- get out of debt,
- buy something the user wants (a vehicle, for example),
- save,
- improve their income.

Users can also upload a bank statement (PDF or CSV): the agent reads it, prefills a new analysis with their monthly figures and points out what to improve.

> **Current status:** the API works end to end (accounts with token login, analyses, plans and bank statements, written by the agent with RAG over a curated knowledge base) and the mobile app covers the whole flow. The backend is ready to deploy on Render (`render.yaml`), with migrations, abuse limits and a production container; the app builds with EAS (`eas.json`).

## How it works

1. The user signs in and the app asks for their financial information: income, expenses, debt payments, debts and savings.
2. The system analyzes that information and shows a diagnosis: score, debt level, monthly deficit, summary and recommendations.
3. With the analysis in front of them, the user decides which plan to build: pay off a debt quickly, make a purchase, save or improve income.
4. The agent builds the plan taking that analysis into account.

A user can create as many analyses as they want, and each plan is tied to one specific analysis.

## Architecture

```mermaid
flowchart TD
    user(["User"])

    subgraph mobile["mobile_app/yaraapp"]
        app["Mobile app<br/>Expo · React Native"]
    end

    subgraph backend["backend"]
        api["API<br/>FastAPI"]
        models["Models<br/>Pydantic"]
        agent["Agent<br/>LangGraph · LangChain"]
    end

    subgraph pg["PostgreSQL"]
        tables[("App data<br/>accounts · analyses · debts · savings · plans")]
        vectors[("pgvector<br/>embeddings for RAG")]
    end

    llm["Claude<br/>Anthropic API"]

    user --> app
    app -- "HTTP / JSON" --> api
    api --> models
    api --> agent
    api -- "reads and writes" --> tables
    agent -- "reads the analysis" --> tables
    agent -- "retrieves context" --> vectors
    agent -- "prompt + context" --> llm
```

- **Mobile app** (`mobile_app/yaraapp`): Expo and React Native with TypeScript. It is the only part the user sees.
- **API** (`backend`): FastAPI. It validates everything coming in and going out with the Pydantic models in `backend/models/models.py`.
- **Agent**: a LangGraph graph that uses Claude to write the summary, the recommendations and the steps of each plan.
- **PostgreSQL**: a single database for everything. Regular tables hold the app data and the **pgvector** extension holds the embeddings the agent retrieves for RAG.

## Flow and models

This diagram shows which model travels at each step.

```mermaid
sequenceDiagram
    actor U as User
    participant A as Mobile app
    participant B as API (FastAPI)
    participant G as Agent (LangGraph + Claude)
    participant D as PostgreSQL + pgvector

    U->>A: Signs up or logs in
    A->>B: AccountCreate / LoginModel
    B->>D: Stores or checks the account
    B-->>A: AccountOut / TokenOut (login token)

    Note over A,B: Every later request carries the token

    opt Bank statement
        U->>A: Uploads a PDF or CSV
        A->>B: file (multipart)
        B->>G: Reads the statement (nothing is stored)
        G-->>B: monthly figures and findings
        B-->>A: StatementOut (prefills the form)
    end

    U->>A: Enters or reviews their financial information
    A->>B: AnalysisCreate
    B->>D: Stores analysis, debts and savings
    B->>G: Requests the diagnosis
    G->>D: Retrieves context (RAG)
    G-->>B: score, summary, recommendations
    B-->>A: AnalysisOut
    A-->>U: Score, debt level and deficit

    U->>A: Picks a goal for that analysis
    A->>B: PlanCreate (analysis_id + goal)
    B->>G: Requests the plan
    G->>D: Reads the analysis and retrieves context (RAG)
    G-->>B: name, description, steps
    B->>D: Stores the plan
    B-->>A: PlanOut
    A-->>U: Step-by-step plan
```

## Data relationships

```mermaid
erDiagram
    ACCOUNT ||--o{ ANALYSIS : "creates"
    ANALYSIS ||--o{ DEBT : "includes"
    ANALYSIS ||--o{ SAVING : "includes"
    ANALYSIS ||--o{ PLAN : "backs"
    DEBT |o--o{ PLAN : "target debt"
    ACCOUNT ||--o{ AGENT_USAGE : "counts"

    ACCOUNT {
        int id
        string full_name
        string email
        string location
        int token_version
    }
    AGENT_USAGE {
        int user_id
        string kind
        datetime created_at
    }
    KNOWLEDGE_CHUNK {
        string source
        string title
        string content
        vector embedding
    }
    ANALYSIS {
        int id
        int user_id
        string currency
        decimal monthly_income
        decimal monthly_expenses
        decimal monthly_debt_payments
        string status
        int score
        string summary
    }
    DEBT {
        int id
        string name
        decimal amount
        decimal interest_rate
        date due_date
    }
    SAVING {
        string name
        decimal amount
    }
    PLAN {
        int id
        int analysis_id
        string goal
        int target_debt_id
        string name
        string status
    }
```

The plan also stores the details of its goal: the purchase (`BuyingInfo`: name and price) or the saving goal (`SavingGoal`: name, amount and optional date). Debts are stored and referenced by `id`; the name is only what the user sees.

`AGENT_USAGE` has one row per call to the agent, for the daily limits; it is kept (with `user_id` set to null) when the account is deleted, so deleting and re-registering does not reset the global count. `token_version` goes up when the password changes, which invalidates older login tokens. `KNOWLEDGE_CHUNK` holds the knowledge base (`backend/knowledge/*.md`, one row per `##` section) with its Voyage embedding; it is not tied to any user. Bank statements are never stored.

Each analysis is in one currency, chosen by the user when they create it (`COP`, `USD`, `EUR`, `MXN`, `ARS`, `CLP`, `PEN` or `BRL`; `COP` when none is sent). Its plans use that same currency, and the agent writes every amount in it without converting.

### Analysis diagnosis

| Value | How it is obtained |
| --- | --- |
| Total debt | Sum of the debt amounts |
| Monthly balance | Income − expenses − debt payments |
| Deficit | The monthly shortfall when the balance is negative; 0 otherwise |
| Debt level | Fixed formula based on the share of income spent on debt payments |
| Score (0 to 100), summary and recommendations | Filled in when the analysis is processed |

Debt levels:

| Debt payments / monthly income | Level |
| --- | --- |
| Below 20% | `low` |
| 20% to below 35% | `moderate` |
| 35% to below 50% | `high` |
| 50% or more | `critical` |

With no income, the level is `critical` if there are debt payments and `low` if there are none.

## Repository structure

| Folder | Contents | Tools |
| --- | --- | --- |
| `backend/` | API, models, agent and data access | Python 3.13, uv, FastAPI, LangGraph |
| `mobile_app/yaraapp/` | Mobile app | Expo SDK 58, React Native, TypeScript, bun |

The two projects are independent and only share the `.env` file at the repository root.

## Getting started

### Backend

```bash
cd backend
uv sync
```

Run commands from `backend/`, because the settings load the root `.env` through a relative path. Variables that `.env` must define:

| Variable | Purpose |
| --- | --- |
| `DB_NAME`, `DB_HOST`, `DB_PORT`, `DB_USERNAME`, `DB_PASSWORD` | PostgreSQL connection (or a single `DATABASE_URL`, as a PaaS provides) |
| `API_AUTH_KEY` | Secret that signs the login tokens, at least 32 characters |
| `ANTHROPIC_API_KEY` | Access to Claude, needed by the agent |
| `VOYAGE_API_KEY` | Embeddings for RAG (optional: without it the agent answers without the knowledge base) |
| `ENVIRONMENT` | `development` (default, shows `/docs`) or `production` |

`.env.example` lists the optional ones too (limits, timeouts, CORS, LangSmith). Copy it to `.env` at the repository root and fill it in first.

#### With Docker

From the repository root, this starts the API and a PostgreSQL database with pgvector:

```bash
docker compose up --build
```

The API is then at http://localhost:8000 and its interactive docs at http://localhost:8000/docs. On start, the container applies the database migrations and syncs the knowledge base (`backend/start.sh`). `docker compose down` stops everything; add `-v` to also delete the database data.

#### API with uv, database in Docker

```bash
docker compose up -d db
cd backend
uv run alembic upgrade head      # create or update the tables
uv run python -m rag.ingest      # load the knowledge base (needs VOYAGE_API_KEY; billed by Voyage)
uv run uvicorn main:app --reload
```

The schema is managed with Alembic (`backend/migrations/`). After changing `db/tables.py`, draft a migration with `uv run alembic revision --autogenerate -m "what changed"`, review it, and commit it. A database created before migrations existed (by the old `create_all` at startup) already has the first revision: run `uv run alembic stamp 0001` once, then `uv run alembic upgrade head`.

If your machine already runs its own PostgreSQL on port 5432, set `DB_PORT` in `.env` to another port (for example 5433) so the container's database does not collide with it.

#### API

All routes are under `/api`; the interactive docs at `/docs` list them and let you try them. Register and log in first, then send the token on every other request as `Authorization: Bearer <token>` (in `/docs`, use the **Authorize** button).

| Method and path | What it does |
| --- | --- |
| `POST /register` | Create an account |
| `POST /login` | Get a login token |
| `POST /password-reset/request` | Email a 6-digit code to reset the password (same answer whether or not the email exists) |
| `POST /password-reset/confirm` | Set a new password with the code; returns a fresh login token and signs out every other session |
| `GET`, `PATCH`, `DELETE /account` | Read, change or delete your account (a new password needs `current_password` and signs out every session) |
| `POST /statements` | Upload a bank statement (PDF up to 10 MB, or CSV) and get monthly figures to prefill an analysis |
| `POST /analyses` | Send your financial information and get the diagnosis |
| `POST /analyses/{id}/retry` | Ask the agent again for an analysis that failed |
| `GET /analyses`, `GET /analyses/{id}` | List or read your analyses |
| `DELETE /analyses/{id}` | Delete an analysis and its plans |
| `GET /analyses/{id}/plans` | Plans built from one analysis |
| `POST /plans` | Get a plan for a goal, based on one of your analyses |
| `GET /plans`, `GET /plans/{id}` | List or read your plans |
| `PATCH /plans/{id}/status` | Mark a plan pending, in progress or completed |
| `DELETE /plans/{id}` | Delete a plan |

`POST /analyses`, `POST /plans` and `POST /statements` wait for the agent, so they take several seconds. Each one counts toward a daily limit per account (`DAILY_AGENT_LIMIT`, 30 by default), because every call is billed; past it the API answers 429. A global daily cap (`GLOBAL_DAILY_AGENT_LIMIT`) bounds the total bill whatever the number of accounts (503 past it), each account runs one agent call at a time, and request bodies are capped before anything reads them (10 MB for statements, 256 KB for JSON). Failed logins are limited per email and per address (5 per 15 minutes per email; a blocked email stays open to addresses that did not fail on it, so nobody can lock its owner out), and sign-ups per address (per /64 block for IPv6).

#### Tests

```bash
cd backend
uv run pytest
```

The tests use an in-memory database and a fake model, so they need neither Docker nor API keys. GitHub Actions runs them on every pull request (`.github/workflows/backend.yml`), also against a real PostgreSQL, and checks that the Docker image builds.

### Mobile app

```bash
cd mobile_app/yaraapp
bun install
bunx expo start
```

## Deployment

### Backend on Render

`render.yaml` describes the whole backend: a PostgreSQL database (pgvector is available on Render) and the API, built from `backend/Dockerfile`. On every start the container applies the migrations, syncs the knowledge base and serves on Render's `$PORT`.

1. Push the repository to GitHub.
2. In Render: **New > Blueprint**, pick the repository. Render reads `render.yaml`.
3. Fill in the secrets it asks for: `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY`, `RESEND_API_KEY` and `EMAIL_FROM` (an address on a domain verified in Resend) so password reset codes reach users. Another provider works over SMTP instead: add `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD` by hand. `API_AUTH_KEY` is generated by Render and `DATABASE_URL` is wired to the database.
4. When the deploy finishes, check `https://<service>.onrender.com/health` and `/health/ready` (the latter also checks the database).

Production hides `/docs`. The database only accepts connections from Render services. The plans in `render.yaml` are the smallest paid ones: the free database is deleted after 30 days and the free web service sleeps when idle.

The agent runs inside the request, so one instance with one worker (`WEB_CONCURRENCY=1`) serves several users at once through FastAPI's thread pool. The login and sign-up limits are kept in memory per process; if you scale to several instances, each one counts separately (the daily agent limit is in the database and holds across instances).

### Mobile app with EAS

The app shows AdMob banners, which use native code: it no longer opens in Expo Go. For development, install a development build once (`bunx eas-cli build --profile development --platform android`, or `bunx expo run:android` with Android Studio) and then use `bunx expo start` as usual. Development always shows Google's test ads.

1. `bunx eas-cli login`, then `bunx eas-cli init` in `mobile_app/yaraapp` to link the project to your Expo account.
2. Set the API address in `eas.json` (`EXPO_PUBLIC_API_URL` in the `preview` and `production` profiles) to the URL Render gave the API. It must be `https`.
3. Change `ios.bundleIdentifier` and `android.package` in `app.json` (`com.mineyara.app`) to an identifier you own before the first store build: they cannot change after publishing.
4. Create the app in AdMob (one per platform) and a banner ad unit for each, then fill `ADMOB_ANDROID_APP_ID`, `ADMOB_IOS_APP_ID`, `EXPO_PUBLIC_ADMOB_BANNER_ANDROID` and `EXPO_PUBLIC_ADMOB_BANNER_IOS` in the `production` profile of `eas.json`. A production build fails without them, on purpose. In AdMob, set up the GDPR and IDFA (iOS tracking) messages under Privacy & messaging, and block ad categories that do not belong in a personal-finance app (high-interest loans, gambling, get-rich-quick schemes).
5. `bunx eas-cli build --profile preview --platform android` builds an APK to try on a phone; `--profile production` builds for the stores, and `bunx eas-cli submit` uploads it.


## License

Proprietary, all rights reserved: see [LICENSE](LICENSE). No part of this repository may be used, copied or published without written permission.
