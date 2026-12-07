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

Built so far: models, settings, the two agent graphs, the DB layer with its CRUD functions, and the Docker stack. The API is wired end to end (auth, CRUD, agent). The mobile app covers that whole flow against the API. Not built yet: RAG (pgvector is installed but unused), database migrations and bank-statement uploads.

## Backend (`backend/`)

Run every command from `backend/`. This matters for two reasons: imports are top-level (`from routes import router`, not `backend.routes`), and settings load the env file via the relative path `../.env` (the repo-root `.env`).

```bash
uv sync                 # install dependencies into backend/.venv
uv add <package>        # add a dependency
```

```bash
uv run uvicorn main:app --reload    # serve the API locally (needs the database up)
uv run python -m graph.llm_graph    # manual test of both graphs (two billed Claude calls)
```

Docker, run from the repository root (`docker-compose.yml` reads the root `.env`):

```bash
docker compose up --build    # API on :8000 (docs at /docs) + PostgreSQL with pgvector
docker compose up -d db      # only the database, to run the API with uv
docker compose down          # stop; -v also deletes the database volume
```

The database is published on the host at `DB_PORT`. Inside compose the API always reaches it as `db:5432` (compose overrides `DB_HOST`/`DB_PORT` for the `api` service). If the host already runs its own PostgreSQL on 5432, connections to `localhost:5432` silently reach that one instead of the container and fail with a password error — set `DB_PORT` to another port such as 5433.

Tests (pytest, in `backend/tests/`):

```bash
uv run pytest                                     # whole suite
uv run pytest tests/test_crud_plans.py            # one file
uv run pytest tests/test_api.py::test_health      # one test (file::name)
uv run pytest -k "debt_level"                     # tests whose name matches
```

- Tests never touch the real database, Claude or LangSmith. `tests/conftest.py` forces tracing off and supplies placeholder settings, so the suite runs without a `.env`.
- The `session` fixture gives a clean database per test: SQLite in memory by default, or the database in `TEST_DATABASE_URL`. It drops and recreates every table, so never point `TEST_DATABASE_URL` at the development database.
- Graph tests replace `llm_graph.get_llm` with a fake model; keep that pattern rather than calling Claude from tests.
- The one exception is `tests/test_llm.py`: DeepEval quality evaluations. They run the real graphs on the golden dataset (`tests/golden_dataset.json`: the input of each case and what a good answer must say) and a judge model (`JUDGE_MODEL`, Claude Opus) grades each answer against its golden with `GEval`. Add a case by adding an entry to the JSON. They are billed, so they are skipped unless `RUN_LLM_EVALS=1` is set and `ANTHROPIC_API_KEY` exists; the backend workflow never runs them (they have their own, below). A failure here can be the agent's quality, not a code bug: read the judge's reason. DeepEval reads its own keys (`CONFIDENT_API_KEY`) from `backend/.env.local`, which is git-ignored.
- The `client` fixture overrides `get_session` with the test session and does not run the app's startup hook. API tests replace `llm_graph.run_analysis` / `run_plan` with a fake agent (`tests/test_api.py`).

CI is `.github/workflows/backend.yml` (pull requests, and pushes to `main`, that touch the backend or Docker files): the suite on SQLite, the suite again on a `pgvector/pgvector:pg17` service container, and a Docker image build. A second workflow, `.github/workflows/llm-evals.yml`, runs `tests/test_llm.py` against Claude when the graphs, the models, the golden dataset or that test change (or by hand). It needs the repository secret `ANTHROPIC_API_KEY` and skips itself with a notice when the secret is missing. The mobile app has no CI yet.

No linter is configured.

### Layout and intended flow

- `main.py` — creates the FastAPI app, mounts the router, exposes `GET /health`, and calls `init_db()` in its lifespan.
- `routes/router.py` — the API under `/api`, thin on purpose: validate, call `db/crud.py` (and the agent), map errors to HTTP codes. Routes are `def`, not `async def`. `POST /analyses` stores the snapshot, runs the agent inside the request and saves its feedback (status `failed` + 502 if the agent errors); `POST /plans` requires a completed analysis, runs the agent, then stores the plan (nothing stored on failure). Routes call the agent only through `llm_graph.run_analysis` / `llm_graph.run_plan`, referenced via the module so tests can replace them.
- `routes/auth.py` — JWT bearer auth (PyJWT, HS256, signed with `API_AUTH_KEY`, lifetime `ACCESS_TOKEN_EXPIRE_MINUTES`). `POST /login` returns the token; every route except register and login takes `account: CurrentAccount` and passes `account.id` as `user_id` to the CRUD, so a user only reaches their own rows. Another user's resource answers 404, not 403. New routes must follow this — never take a user id from the path or body.
- `models/models.py` — all Pydantic schemas, in two groups: API/account models (`AccountCreate`, `AccountOut`, `LoginModel`, `ResponseModel`) and the analysis/plan domain. `AnalysisCreate` nests `DebtInfo` and `SavingInfo` (current state); `PlanCreate` carries the `GoalType` plus the goal's details (`target_debt_id`, `purchase: BuyingInfo`, `saving_goal: SavingGoal`), validated against the goal. Debts are stored and referenced by id (`DebtOut`); the name is only what the user sees. `SavingInfo` is existing savings for the analysis, `SavingGoal` is a plan's target — keep them separate. Fields written when the analysis/plan is processed (`score` 0–100, `summary`, `recommendations` on the analysis; `name`, `description`, `steps` on the plan) live only on the `*Out` models, as do the computed `total_debt`, `monthly_balance`, `deficit`, `debt_to_income_ratio` and `debt_level`. `debt_level` is a fixed formula, not an LLM output: debt payments ÷ income against `DEBT_LEVEL_LIMITS` (<20% low, <35% moderate, <50% high, else critical). The financial diagnosis (score, debt level, deficit) belongs to the analysis and is shown there; plans reach it through `analysis_id` rather than copying it. Convention: `*Create` is what the client sends (no `id`, no `user_id` — the user comes from auth), `*Out` extends it with server-generated fields. Money is `Decimal`, dates are `date`/`datetime`, statuses and the goal type are enums. The currency belongs to the analysis: `AnalysisCreate.currency` is a `Currency` enum (ISO 4217, default `COP`) and every amount of the analysis and of its plans is in it. A plan has no currency column; `PlanOut.currency` is read from its analysis (the `Plan.currency` property in `db/tables.py`), and both prompts tell the agent to write amounts in that currency without converting. A new currency must be added to the enum and to `CURRENCIES` in the mobile app's `src/lib/format.ts`.
- `graph/llm_graph.py` — two separate LangGraph graphs, because a plan must not redo the analysis and one stored analysis can back several plans: `analysis_graph` (input `AnalysisCreate` → `AnalysisFeedback`) and `plan_graph` (input the stored `AnalysisOut` + `PlanCreate` → `PlanFeedback`). Both go through `ask_structured()`: task instructions in the system message after `SYSTEM_RULES`, user data as JSON inside `<user_input>` tags, structured output with `method="json_schema"`. The model only ever returns a `*Feedback` model — never ask it for a `*Out` model, which holds ids, status and dates the backend owns. `uv run python -m graph.llm_graph` runs both against Claude with the sample data in the file (two billed calls).
- `db/` — synchronous SQLAlchemy 2 on PostgreSQL (psycopg driver).
  - `db.py`: lazily built engine, `get_session` (FastAPI dependency) and `init_db()`, which runs `create_all` at startup. There are no migrations: `create_all` never alters an existing table, so a changed column needs a manual `ALTER` or a fresh volume until Alembic is added.
  - `tables.py`: the ORM tables (`Account`, `Analysis`, `Debt`, `Saving`, `Plan`). These are separate from the Pydantic models on purpose; a field added to a model usually needs its column here too. JSON columns use JSONB on PostgreSQL and plain JSON elsewhere, and enums are stored as strings, so the tables also work on SQLite for tests.
  - `crud.py`: all database operations. Functions take a `Session`, return the Pydantic `*Out` models, commit themselves, return `None` from `get_*` when missing, and raise `NotFoundError` / `EmailAlreadyRegisteredError`. Most accept `user_id` to restrict the operation to rows owned by that account — pass the authenticated user's id.
  - `security.py`: Argon2 password hashing (`pwdlib`). Passwords are only ever stored hashed.
  - Because sessions are synchronous, routes that use them must be declared `def`, not `async def`.
  - The intended write path: `create_analysis` (pending) → run `analysis_graph` → `save_analysis_feedback` (completed); for plans, run `plan_graph` first, then `create_plan(data, feedback)`.
- `settings/settings.py` — a `pydantic-settings` `Setting` class, instantiated at import time as `settings`.

### LangSmith tracing

Tracing is configured only through the root `.env` (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, optional `LANGSMITH_ENDPOINT`). LangChain reads those from the process environment, which pydantic-settings does not populate, so `configure_langsmith()` in `settings/settings.py` copies them into `os.environ` at import. With tracing on, graph runs, nodes and model calls are traced automatically — do not add `@traceable` to graph nodes or wrap the client. The run name in LangSmith is the `name` passed to `builder.compile()`.

### Things that will bite

- `settings = Setting()` runs on import and requires `DB_NAME`, `DB_HOST`, `DB_USERNAME`, `DB_PASSWORD`, `API_AUTH_KEY` and `LOCALHOST_API` (the Anthropic and LangSmith keys are optional), so importing almost any backend module fails with a validation error if the root `.env` is missing them. When adding a setting, add its key to `.env.example` too.
- The packages (`routes`, `models`, `settings`, `db`, `graph`) have no `__init__.py`. Import the module explicitly (`from routes.router import router`, `import db.tables`); `from routes import router` binds the module, not the object inside it.
- In the Docker image there is no `../.env` file; settings come from the environment variables compose injects with `env_file`.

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
bunx expo lint          # lint (ESLint, configured in eslint.config.js)
bunx tsc --noEmit       # typecheck
bunx expo-doctor        # diagnose dependency/config issues
bunx expo install --fix # fix SDK-incompatible versions
```

No tests are configured.

### Structure

- Routing is file-based with Expo Router: every file in `src/app/` is a screen and `_layout.tsx` defines the navigator. Keep components, hooks and utilities outside `src/app/`. Typed routes and the React Compiler are enabled in `app.json`.
- The root layout (`src/app/_layout.tsx`) is a Stack with two `Stack.Protected` groups: signed in (`(tabs)`, `analysis/*`, `plan/*`) and signed out (`login`, `register`). A new screen must be declared in the right group.
- The tabs (Inicio, Análisis, Planes, Perfil) live in `src/app/(tabs)/` and render through `src/components/app-tabs.tsx` (`NativeTabs` from `expo-router/native-tabs`). Adding a tab means adding both the route file and a `NativeTabs.Trigger` there — and in the web variant.
- Platform-specific implementations use the `.web.tsx` / `.web.ts` suffix alongside the native file (`app-tabs`, `animated-icon`, `use-color-scheme`); change both when changing shared behavior.
- The look follows `.claude/skills/monday-design/DESIGN-monday.md` (white canvas, one indigo action color, pastel cushions, status colors, Poppins). Theming goes through `Colors` in `src/constants/theme.ts`, read with the `useTheme` hook and the `ThemedText` / `ThemedView` components rather than hard-coded colors. Build screens from `src/components/ui/` (`Screen`, `Button`, `PressableScale`, `TextField`/`AmountField`, `Card` with its `outline`/`elevated`/`pastel`/`ink` variants, `Badge`, `Banner`, `YaraSays`, `LoadingState`/`ErrorState`/`EmptyState`, `Icon`); the screen's main action goes in `Screen`'s `footer`.
- Design rules that are easy to break: `primary` is only for actions (one filled pill button per screen); the status colors (`success`, `caution`, `warning`, `danger`) are fills for badges and the score bar, never text — write on them with `onColor()` and use `dangerText` / `primaryText` for colored text; one pastel per section.
- Poppins is loaded in the root layout with `useFonts`. Each weight is its own family (`Fonts` in `theme.ts`): set `fontFamily`, never `fontWeight`, or Android falls back to the system font.
- `src/components/yara-avatar.tsx` is Yara, the assistant's character (moods `happy`, `thinking`, `worried`; reacts to taps). Press feedback is `PressableScale` plus `src/lib/haptics.ts`. Animate only `transform` and `opacity` (reanimated), and write shared values with `.set()` because the React Compiler is on.
- `src/lib/api.ts` is the only place that calls the backend; its types mirror `backend/models/models.py` (money is a string), so a model change needs the type changed there. Amounts are always shown with `formatMoney(value, currency)` from `src/lib/format.ts`, taking the currency from the analysis or plan being shown; `AmountField` needs it too. The user picks the currency in the first step of a new analysis (`CurrencyPicker`). Its error messages are the Spanish text shown to the user. Screens load data with `useQuery` (`src/hooks/use-query.ts`), which reloads on focus.
- Light or dark mode is the user's choice in Perfil (`src/context/appearance.tsx`: automatic, light or dark), remembered with `src/lib/preferences.ts`. Always read the scheme with the project's `useColorScheme` / `useTheme` hooks, not React Native's `useColorScheme`, which ignores that choice on web.
- The session is `src/context/session.tsx`; the token is stored with `expo-secure-store` (`src/lib/token-storage.ts`), never AsyncStorage. A 401 from the API signs the user out.
- The API address is `EXPO_PUBLIC_API_URL` when set; otherwise the computer serving the app, port 8000 (see `.env.example`). The UI text is in Spanish.
- On Windows, start Expo from a path with an uppercase drive letter (`C:\...`); from `c:\...` Metro fails with `Unable to resolve "c:\C:\..."`.
- The backend sends no CORS headers, so the web build cannot call it; test on a phone or emulator.
- Path aliases: `@/*` → `src/*`, `@/assets/*` → `assets/*`.
