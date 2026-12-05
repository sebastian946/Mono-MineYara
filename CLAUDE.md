# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Mine Yara is a React Native app built around an AI agent that helps people with their personal finances. The agent gives recommendations and builds concrete plans for:

- getting out of debt,
- buying something the user wants,
- improving their income,
- saving.

Planned for the future (not built yet): the user uploads their bank statements and the agent tells them what to improve financially.

### Product flow

1. The user signs in and the app asks for their financial information (`AnalysisCreate`: income, expenses, debt payments, debts, savings).
2. The agent analyzes that information and reports how the user is doing financially. An analysis is a snapshot with no goal attached; a user can create as many as they want.
3. With the analysis in hand, the user decides which plan to build — pay off a debt quickly, make a purchase (e.g. a vehicle), save, or improve income — and the agent builds it taking that analysis into account.
4. Each plan references one specific analysis (`analysis_id`). One analysis can back several plans.

So the goal belongs to the plan, not the analysis.

The code is organized as a monorepo with two independent projects that share only the root `.env`:

- `backend/` — Python 3.13 FastAPI service, managed with **uv**. Intended to run LLM/agent analysis (LangChain + LangGraph, Anthropic) over a user's debts, savings and purchases.
- `mobile_app/yaraapp/` — Expo SDK 58 / React Native app (TypeScript, Expo Router), managed with **bun**.

Both are at an early scaffold stage; several backend modules are empty placeholders (see below).

## Target architecture

`README.md` has the diagrams (architecture, request flow with the models exchanged at each step, and entity relationships) — keep them in sync when the design changes. In short:

- User → mobile app → FastAPI (HTTP/JSON, validated by the Pydantic models) → LangGraph agent → Claude via the Anthropic API.
- **PostgreSQL is the only datastore.** Regular tables hold accounts, analyses, debts, savings and plans; the **pgvector** extension in the same database holds the embeddings the agent retrieves for RAG. Do not introduce a separate vector store or another database.
- The API persists data and computes the deterministic parts of the diagnosis; the agent writes the narrative parts (summary, recommendations, plan steps).

Only the models, settings and the Expo starter exist so far; routes, DB layer, agent graph and RAG are not implemented.

## Backend (`backend/`)

Run every command from `backend/`. This matters for two reasons: imports are top-level (`from routes import router`, not `backend.routes`), and settings load the env file via the relative path `../.env` (the repo-root `.env`).

```bash
uv sync                 # install dependencies into backend/.venv
uv add <package>        # add a dependency
```

No ASGI server is in the dependencies yet (`fastapi` is installed without the `standard` extra, and `uvicorn` is not in `uv.lock`), so one must be added before the app can be served, e.g. `uv add uvicorn` then `uv run uvicorn main:app --reload`. There is no test suite or linter configured.

### Layout and intended flow

- `main.py` — creates the FastAPI app, mounts the router from `routes`, exposes `GET /health`.
- `routes/router.py` — API routes (currently empty).
- `models/models.py` — all Pydantic schemas, in two groups: API/account models (`AccountCreate`, `AccountOut`, `LoginModel`, `ResponseModel`) and the analysis/plan domain. `AnalysisCreate` nests `DebtInfo` and `SavingInfo` (current state); `PlanCreate` carries the `GoalType` plus the goal's details (`target_debt_id`, `purchase: BuyingInfo`, `saving_goal: SavingGoal`), validated against the goal. Debts are stored and referenced by id (`DebtOut`); the name is only what the user sees. `SavingInfo` is existing savings for the analysis, `SavingGoal` is a plan's target — keep them separate. Fields written when the analysis/plan is processed (`score` 0–100, `summary`, `recommendations` on the analysis; `name`, `description`, `steps` on the plan) live only on the `*Out` models, as do the computed `total_debt`, `monthly_balance`, `deficit`, `debt_to_income_ratio` and `debt_level`. `debt_level` is a fixed formula, not an LLM output: debt payments ÷ income against `DEBT_LEVEL_LIMITS` (<20% low, <35% moderate, <50% high, else critical). The financial diagnosis (score, debt level, deficit) belongs to the analysis and is shown there; plans reach it through `analysis_id` rather than copying it. Convention: `*Create` is what the client sends (no `id`, no `user_id` — the user comes from auth), `*Out` extends it with server-generated fields. Money is `Decimal`, dates are `date`/`datetime`, statuses and the goal type are enums.
- `graph/llm_graph.py` — two separate LangGraph graphs, because a plan must not redo the analysis and one stored analysis can back several plans: `analysis_graph` (input `AnalysisCreate` → `AnalysisFeedback`) and `plan_graph` (input the stored `AnalysisOut` + `PlanCreate` → `PlanFeedback`). Both go through `ask_structured()`: task instructions in the system message after `SYSTEM_RULES`, user data as JSON inside `<user_input>` tags, structured output with `method="json_schema"`. The model only ever returns a `*Feedback` model — never ask it for a `*Out` model, which holds ids, status and dates the backend owns. `uv run python -m graph.llm_graph` runs both against Claude with the sample data in the file (two billed calls).
- `db/db.py` — database access (currently empty; no DB driver is in the dependencies yet — the target is PostgreSQL with pgvector).
- `settings/settings.py` — a `pydantic-settings` `Setting` class, instantiated at import time as `settings`.

### LangSmith tracing

Tracing is configured only through the root `.env` (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, optional `LANGSMITH_ENDPOINT`). LangChain reads those from the process environment, which pydantic-settings does not populate, so `configure_langsmith()` in `settings/settings.py` copies them into `os.environ` at import. With tracing on, graph runs, nodes and model calls are traced automatically — do not add `@traceable` to graph nodes or wrap the client. The run name in LangSmith is the `name` passed to `builder.compile()`.

### Things that will bite

- `settings = Setting()` runs on import and requires `DB_NAME`, `DB_HOST`, `DB_USERNAME`, `DB_PASSWORD`, `API_AUTH_KEY` and `LOCALHOST_API` (`ANTHROPIC_API_KEY` is optional). The root `.env` and `.env.example` are currently empty, so importing the settings module raises a validation error until those are filled in. When adding a setting, add its key to `.env.example` too.
- The packages (`routes`, `models`, `settings`, `db`, `graph`) have no `__init__.py`. `from routes import router` in `main.py` therefore binds the `routes/router.py` *module*, not an `APIRouter`, and `routes/router.py` is empty — so `main.py` does not start as-is. Define an `APIRouter` in `routes/router.py` and import it as `from routes.router import router`.

## Mobile app (`mobile_app/yaraapp/`)

`mobile_app/yaraapp/AGENTS.md` holds the Expo rules for this project — read it before touching app code. The key points:

- Expo has breaking changes every SDK release; do not rely on memory. Check the `expo` major version in `package.json` and consult the matching versioned docs (`https://docs.expo.dev/versions/v<major>.0.0/`, index at `https://docs.expo.dev/llms.txt`) before using any Expo, EAS or React Native API.
- The project uses bun (`bun.lock`), so use `bunx` rather than `npx`.
- Add packages with `bunx expo install <package>`, never `bun add`/`npm install`, so versions match the SDK.
- `ios/` and `android/` are generated (Continuous Native Generation); never create or edit them by hand — configure native behavior through `app.json` and config plugins.
- Run lint and typecheck before declaring a task done.

```bash
bun install             # install dependencies
bunx expo start         # dev server (bun run android | ios | web for a specific target)
bunx expo lint          # lint (first run sets up ESLint; no config is committed yet)
bunx tsc --noEmit       # typecheck
bunx expo-doctor        # diagnose dependency/config issues
bunx expo install --fix # fix SDK-incompatible versions
```

No tests are configured.

### Structure

- Routing is file-based with Expo Router: every file in `src/app/` is a screen and `_layout.tsx` defines the navigator. Keep components, hooks and utilities outside `src/app/`. Typed routes and the React Compiler are enabled in `app.json`.
- The root layout renders tabs through `src/components/app-tabs.tsx` (`NativeTabs` from `expo-router/native-tabs`). Adding a screen means adding both the route file and a `NativeTabs.Trigger` there — and in the web variant.
- Platform-specific implementations use the `.web.tsx` / `.web.ts` suffix alongside the native file (`app-tabs`, `animated-icon`, `use-color-scheme`); change both when changing shared behavior.
- Theming goes through `Colors` in `src/constants/theme.ts`, read with the `useTheme` hook and the `ThemedText` / `ThemedView` components rather than hard-coded colors.
- Path aliases: `@/*` → `src/*`, `@/assets/*` → `assets/*`.

The screens are still the `create-expo-app` starter content; nothing calls the backend yet.
