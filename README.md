# Mine Yara Monorepo

Mine Yara is a mobile app with an AI agent that helps people with their personal finances. From the user's financial information, the agent produces a diagnosis and builds concrete plans to:

- get out of debt,
- buy something the user wants (a vehicle, for example),
- save,
- improve their income.

In the future, users will be able to upload their bank statements and the agent will tell them what to improve.

> **Current status:** the project is at an early stage. The backend has its data models, the agent (analysis and plan graphs), the database layer with its CRUD operations and a Docker setup. The API works end to end: accounts with token login, analyses and plans, stored in PostgreSQL and written by the agent. The RAG and the real mobile screens are not implemented yet.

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

    U->>A: Enters their financial information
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

    ACCOUNT {
        int id
        string full_name
        string email
        string location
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
| `DB_NAME`, `DB_HOST`, `DB_PORT`, `DB_USERNAME`, `DB_PASSWORD` | PostgreSQL connection |
| `API_AUTH_KEY` | Secret that signs the login tokens |
| `LOCALHOST_API` | Local address of the API |
| `ANTHROPIC_API_KEY` | Access to Claude (optional for now) |

Copy `.env.example` to `.env` at the repository root and fill it in first.

#### With Docker

From the repository root, this starts the API and a PostgreSQL database with pgvector:

```bash
docker compose up --build
```

The API is then at http://localhost:8000 and its interactive docs at http://localhost:8000/docs. The tables are created automatically on startup. `docker compose down` stops everything; add `-v` to also delete the database data.

#### API with uv, database in Docker

```bash
docker compose up -d db
cd backend
uv run uvicorn main:app --reload
```

If your machine already runs its own PostgreSQL on port 5432, set `DB_PORT` in `.env` to another port (for example 5433) so the container's database does not collide with it.

#### API

All routes are under `/api`; the interactive docs at `/docs` list them and let you try them. Register and log in first, then send the token on every other request as `Authorization: Bearer <token>` (in `/docs`, use the **Authorize** button).

| Method and path | What it does |
| --- | --- |
| `POST /register` | Create an account |
| `POST /login` | Get a login token |
| `GET`, `PATCH`, `DELETE /account` | Read, change or delete your account |
| `POST /analyses` | Send your financial information and get the diagnosis |
| `GET /analyses`, `GET /analyses/{id}` | List or read your analyses |
| `DELETE /analyses/{id}` | Delete an analysis and its plans |
| `GET /analyses/{id}/plans` | Plans built from one analysis |
| `POST /plans` | Get a plan for a goal, based on one of your analyses |
| `GET /plans`, `GET /plans/{id}` | List or read your plans |
| `PATCH /plans/{id}/status` | Mark a plan pending, in progress or completed |
| `DELETE /plans/{id}` | Delete a plan |

`POST /analyses` and `POST /plans` wait for the agent, so they take several seconds.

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
