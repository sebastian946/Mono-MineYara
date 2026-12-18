# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Mine Yara is a React Native app built around an AI agent that helps people with their personal finances. The agent gives recommendations and builds concrete plans for:

- getting out of debt,
- buying something the user wants,
- improving their income,
- saving.

The user can also upload a bank statement (PDF or CSV): the agent reads it and the app prefills a new analysis with the monthly figures and findings. The file and the answer are never stored.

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

### Language

Code, identifiers, comments, log messages, commit messages and developer documentation are in English. What the user reads is in Spanish: the app's UI text and error messages, and the knowledge base in `backend/knowledge/` (with the Spanish RAG queries in `llm_graph.py` that match it). The agent answers in the language the user writes in.

## Target architecture

`README.md` has the diagrams (architecture, request flow with the models exchanged at each step, and entity relationships) — keep them in sync when the design changes. In short:

- User → mobile app → FastAPI (HTTP/JSON, validated by the Pydantic models) → LangGraph agent → Claude via the Anthropic API.
- **PostgreSQL is the only datastore.** Regular tables hold accounts, analyses, debts, savings and plans; the **pgvector** extension in the same database holds the embeddings the agent retrieves for RAG. Do not introduce a separate vector store or another database.
- The API persists data and computes the deterministic parts of the diagnosis; the agent writes the narrative parts (summary, recommendations, plan steps).

Built: models, settings, the three agent graphs (analysis, plan, statement) with RAG over `backend/knowledge/`, the DB layer with Alembic migrations, abuse limits, the Docker stack and the deployment config (`render.yaml` for Render, `eas.json` for the app). The API is wired end to end and the mobile app covers the whole flow, statement import included.

## Backend (`backend/`)

Run every command from `backend/`. This matters for two reasons: imports are top-level (`from routes import router`, not `backend.routes`), and settings load the env file via the relative path `../.env` (the repo-root `.env`).

```bash
uv sync                 # install dependencies into backend/.venv
uv add <package>        # add a dependency
```

```bash
uv run alembic upgrade head         # create/update the tables (needs the database up)
uv run python -m rag.ingest         # sync backend/knowledge/*.md into pgvector (billed by Voyage; only changed sections)
uv run uvicorn main:app --reload    # serve the API locally (needs the database up and migrated)
uv run python -m graph.llm_graph    # manual test of the analysis and plan graphs (two billed Claude calls)
uv run alembic revision --autogenerate -m "..."   # draft a migration after changing db/tables.py; review it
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
- Graph tests replace `llm_graph.get_llm` with a fake model; keep that pattern rather than calling Claude from tests. `conftest.py` blanks `VOYAGE_API_KEY` so RAG is off, and resets the in-memory login/register limiters before each test. On PostgreSQL the `session` fixture creates the `vector` extension first.
- The one exception is `tests/test_llm.py`: DeepEval quality evaluations. They run the real graphs on the golden dataset (`tests/golden_dataset.json`: the input of each case and what a good answer must say) and a judge model (`JUDGE_MODEL`, Claude Opus) grades each answer against its golden with `GEval`. Add a case by adding an entry to the JSON. They are billed, so they are skipped unless `RUN_LLM_EVALS=1` is set and `ANTHROPIC_API_KEY` exists; the backend workflow never runs them (they have their own, below). A failure here can be the agent's quality, not a code bug: read the judge's reason. DeepEval reads its own keys (`CONFIDENT_API_KEY`) from `backend/.env.local`, which is git-ignored.
- The `client` fixture overrides `get_session` with the test session and does not run the app's startup hook. API tests replace `llm_graph.run_analysis` / `run_plan` with a fake agent (`tests/test_api.py`).

CI is `.github/workflows/backend.yml` (pull requests, and pushes to `main`, that touch the backend or Docker files): the suite on SQLite, the suite again on a `pgvector/pgvector:pg17` service container, and a Docker image build. `.github/workflows/mobile.yml` runs lint, typecheck and `expo-doctor` for the app. A third workflow, `.github/workflows/llm-evals.yml`, runs `tests/test_llm.py` against Claude when the graphs, the models, the golden dataset or that test change (or by hand). It needs the repository secret `ANTHROPIC_API_KEY` and skips itself with a notice when the secret is missing. No linter is configured.

### Layout and intended flow

- `main.py` — creates the FastAPI app, mounts the router, exposes `GET /health` (liveness) and `GET /health/ready` (checks the database), adds CORS only when `CORS_ORIGINS` is set, hides `/docs` when `ENVIRONMENT=production`, and in its lifespan marks analyses left `pending`/`processing` by a restart as `failed`. It does not create tables: migrations do.
- `start.sh` — the container entrypoint: `alembic upgrade head` (behind a PostgreSQL advisory lock, so parallel instances are safe), `python -m rag.ingest` (a failure does not stop the start), then uvicorn on `$PORT` with `--proxy-headers` trusting only private networks.
- `routes/router.py` — the API under `/api`, thin on purpose: validate, call `db/crud.py` (and the agent), map errors to HTTP codes. Routes are `def`, not `async def`. `POST /analyses` stores the snapshot, runs the agent inside the request and saves its feedback (status `failed` + 502 if the agent errors); `POST /analyses/{id}/retry` reruns a `failed` one. `POST /plans` requires a completed analysis, runs the agent, then stores the plan (nothing stored on failure). `POST /statements` takes a multipart file, decides PDF vs CSV by its bytes (`%PDF-`, else UTF-8 text), caps the size (`MAX_STATEMENT_MB`, CSV 300 KB) and returns `StatementOut` without storing anything. Every route that runs the agent first calls `limits.check_agent_quota` and records the call with `crud.record_agent_usage` (failed calls count: they are billed). Routes call the agent only through `llm_graph.run_analysis` / `run_plan` / `run_statement`, referenced via the module so tests can replace them.
- `routes/limits.py` — abuse limits. Login failures (per email, per email+address, per address) and sign-ups (per address, IPv6 keyed by /64) use an in-memory sliding window, per process; a blocked email stays open to addresses that did not fail on it. The daily agent limits (`DAILY_AGENT_LIMIT` per account, `GLOBAL_DAILY_AGENT_LIMIT` for the service, 503) are counted in the `agent_usage` table, whose rows survive account deletion. `agent_slot(user_id)` caps agent calls in flight (per account 429, per process 503); routes take the slot, then check the quota, then record the usage, then call the agent.
- `routes/body_limit.py` — ASGI middleware that caps request bodies (by `Content-Length` and while streaming) before FastAPI parses them, since form and JSON parsing run before auth: `MAX_STATEMENT_MB` for `/api/statements`, `MAX_JSON_KB` elsewhere.
- `routes/auth.py` — JWT bearer auth (PyJWT, HS256, signed with `API_AUTH_KEY`, lifetime `ACCESS_TOKEN_EXPIRE_MINUTES`). `POST /login` returns the token, which carries the account's `token_version` (`ver`); a password change bumps it, so older tokens get 401. Changing the password requires `current_password` (403 if wrong). Login hashes against a dummy hash for unknown emails so timing does not reveal which emails exist. Password reset: `POST /password-reset/request` emails a 6-digit code (always 202, sent with `BackgroundTasks` so neither answer nor timing reveals registered emails; a new code cancels older ones) and `POST /password-reset/confirm` sets the password, bumps `token_version` and returns a fresh token. Codes live in `password_reset_codes` as an HMAC keyed with `API_AUTH_KEY`, expire after `PASSWORD_RESET_CODE_MINUTES` and die after `PASSWORD_RESET_MAX_ATTEMPTS` wrong guesses; requests and wrong codes are rate limited. Email goes through `services/email.py` (Resend's HTTP API when `RESEND_API_KEY` is set, else SMTP when `SMTP_HOST` is set; with neither, development logs the email and production logs only a warning, never the code). Every route except register and login takes `account: CurrentAccount` and passes `account.id` as `user_id` to the CRUD, so a user only reaches their own rows. Another user's resource answers 404, not 403. New routes must follow this — never take a user id from the path or body.
- `models/models.py` — all Pydantic schemas, in two groups: API/account models (`AccountCreate`, `AccountOut`, `LoginModel`, `ResponseModel`) and the analysis/plan domain. Field limits live at the top (`Name`, `LongText`, `Money`, `Rate`, `Password`, `MAX_ITEMS`) and match the column sizes, so oversized input is a 422 rather than a database error or a huge prompt; reuse them for new fields. `AnalysisCreate` nests `DebtInfo` and `SavingInfo` (current state); `PlanCreate` carries the `GoalType` plus the goal's details (`target_debt_id`, `purchase: BuyingInfo`, `saving_goal: SavingGoal`), validated against the goal. Debts are stored and referenced by id (`DebtOut`); the name is only what the user sees. `SavingInfo` is existing savings for the analysis, `SavingGoal` is a plan's target — keep them separate. Fields written when the analysis/plan is processed (`score` 0–100, `summary`, `recommendations` on the analysis; `name`, `description`, `steps` on the plan) live only on the `*Out` models, as do the computed `total_debt`, `monthly_balance`, `deficit`, `debt_to_income_ratio` and `debt_level`. `debt_level` is a fixed formula, not an LLM output: debt payments ÷ income against `DEBT_LEVEL_LIMITS` (<20% low, <35% moderate, <50% high, else critical). The financial diagnosis (score, debt level, deficit) belongs to the analysis and is shown there; plans reach it through `analysis_id` rather than copying it. Convention: `*Create` is what the client sends (no `id`, no `user_id` — the user comes from auth), `*Out` extends it with server-generated fields. Money is `Decimal`, dates are `date`/`datetime`, statuses and the goal type are enums. The currency belongs to the analysis: `AnalysisCreate.currency` is a `Currency` enum (ISO 4217, default `COP`) and every amount of the analysis and of its plans is in it. A plan has no currency column; `PlanOut.currency` is read from its analysis (the `Plan.currency` property in `db/tables.py`), and both prompts tell the agent to write amounts in that currency without converting. A new currency must be added to the enum and to `CURRENCIES` in the mobile app's `src/lib/format.ts`.
- `graph/llm_graph.py` — three LangGraph graphs. `analysis_graph` (input `AnalysisCreate` → `AnalysisFeedback`) and `plan_graph` (input the stored `AnalysisOut` + `PlanCreate` → `PlanFeedback`) are separate because a plan must not redo the analysis and one stored analysis can back several plans; each runs a `retrieve` node (RAG through `search_knowledge`, which tests replace) before answering. `statement_graph` (PDF bytes as an Anthropic `document` block, or CSV text → `StatementExtraction`). All go through `ask_structured()`: task instructions in the system message after `SYSTEM_RULES`, then the retrieved fragments inside `<knowledge>` tags (trusted, ours), user data inside `<user_input>` tags, structured output with `method="json_schema"`. The model, timeout and retries come from settings (`ANTHROPIC_MODEL`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`); keep timeout × (retries + 1) under the app's `AGENT_TIMEOUT_MS`.
- `rag/` — `embeddings.py` (Voyage AI client, `voyage-4`, 1024 dimensions to match the column), `retriever.py` (`search()` by cosine distance; returns `[]` when `VOYAGE_API_KEY` is unset or anything fails, so the agent never depends on RAG) and `ingest.py` (splits `knowledge/*.md` into one fragment per `##` section and embeds only new or changed ones, by content hash). `knowledge/README.md` has the writing rules: self-contained sections, general and stable advice, no figures that go stale. The model only ever returns a `*Feedback` model — never ask it for a `*Out` model, which holds ids, status and dates the backend owns. `uv run python -m graph.llm_graph` runs both against Claude with the sample data in the file (two billed calls).
- `db/` — synchronous SQLAlchemy 2 on PostgreSQL (psycopg driver).
  - `db.py`: lazily built engine and `get_session` (FastAPI dependency).
  - Migrations: Alembic in `migrations/` (config `alembic.ini`, URL from settings). A change to `tables.py` needs a migration in the same commit; `tests/test_migrations.py` fails on PostgreSQL when they differ. `0001` is the schema the old `create_all` built, so such a database is adopted with `alembic stamp 0001`.
  - `tables.py`: the ORM tables (`Account`, `Analysis`, `Debt`, `Saving`, `Plan`, `AgentUsage`, `KnowledgeChunk` with a pgvector column). These are separate from the Pydantic models on purpose; a field added to a model usually needs its column here too. JSON columns use JSONB on PostgreSQL and plain JSON elsewhere, and enums are stored as strings, so the tables also work on SQLite for tests.
  - `crud.py`: all database operations. Functions take a `Session`, return the Pydantic `*Out` models, commit themselves, return `None` from `get_*` when missing, and raise `NotFoundError` / `EmailAlreadyRegisteredError`. Most accept `user_id` to restrict the operation to rows owned by that account — pass the authenticated user's id.
  - `security.py`: Argon2 password hashing (`pwdlib`). Passwords are only ever stored hashed.
  - Because sessions are synchronous, routes that use them must be declared `def`, not `async def`.
  - The intended write path: `create_analysis` (pending) → run `analysis_graph` → `save_analysis_feedback` (completed); for plans, run `plan_graph` first, then `create_plan(data, feedback)`.
- `settings/settings.py` — a `pydantic-settings` `Setting` class, instantiated at import time as `settings`. The database comes from `DATABASE_URL` when set (what a PaaS provides; `postgres://` is rewritten to the psycopg driver), otherwise from the `DB_*` keys.

### LangSmith tracing

Tracing is configured only through the root `.env` (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, optional `LANGSMITH_ENDPOINT`). LangChain reads those from the process environment, which pydantic-settings does not populate, so `configure_langsmith()` in `settings/settings.py` copies them into `os.environ` at import. With tracing on, graph runs, nodes and model calls are traced automatically — do not add `@traceable` to graph nodes or wrap the client. The run name in LangSmith is the `name` passed to `builder.compile()`.

### Things that will bite

- `settings = Setting()` runs on import and requires `API_AUTH_KEY` (at least 32 characters) and either `DATABASE_URL` or `DB_NAME`/`DB_HOST`/`DB_USERNAME`/`DB_PASSWORD` (the Anthropic, Voyage and LangSmith keys are optional), so importing almost any backend module fails with a validation error if the root `.env` is missing them. When adding a setting, add its key to `.env.example` too.
- The packages (`routes`, `models`, `settings`, `db`, `graph`) have no `__init__.py`. Import the module explicitly (`from routes.router import router`, `import db.tables`); `from routes import router` binds the module, not the object inside it.
- In the Docker image there is no `../.env` file; settings come from the environment variables compose (or the PaaS) injects.
- Deployment target is Render: `render.yaml` at the root (Blueprint) defines the database and the API (`rootDir: backend`, Dockerfile, `ENVIRONMENT=production`, `DATABASE_URL` from the database, generated `API_AUTH_KEY`). The README's "Deployment" section has the steps. A new required setting must be added to `render.yaml` too.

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
- `src/lib/api.ts` is the only place that calls the backend; file uploads (`readStatement`) go through `expo/fetch` with an `expo-file-system` `File` in a `FormData`, as the SDK 58 docs show; its types mirror `backend/models/models.py` (money is a string), so a model change needs the type changed there. Amounts are always shown with `formatMoney(value, currency)` from `src/lib/format.ts`, taking the currency from the analysis or plan being shown; `AmountField` needs it too. The user picks the currency in the first step of a new analysis (`CurrencyPicker`). Its error messages are the Spanish text shown to the user. Screens load data with `useQuery` (`src/hooks/use-query.ts`), which reloads on focus.
- Light or dark mode is the user's choice in Perfil (`src/context/appearance.tsx`: automatic, light or dark), remembered with `src/lib/preferences.ts`. Always read the scheme with the project's `useColorScheme` / `useTheme` hooks, not React Native's `useColorScheme`, which ignores that choice on web.
- The session is `src/context/session.tsx`; the token is stored with `expo-secure-store` (`src/lib/token-storage.ts`), never AsyncStorage. A 401 from the API signs the user out.
- The app has native code that Expo Go cannot run (AdMob), so development uses a development build: `bunx eas-cli build --profile development` once (or `bunx expo run:android`), then `bunx expo start`. Rebuild after adding a native package or changing a config plugin.
- Ads: AdMob through `react-native-google-mobile-ads`. `app.config.ts` adds its plugin with the app IDs from the environment (Google's sample IDs when unset; a `APP_VARIANT=production` build throws without real IDs). `src/lib/ads.ts` runs Google's UMP consent flow, then initializes the SDK (`startAds()` from the root layout after the splash); `AdBanner` (`src/components/ad-banner.tsx`) renders an inline adaptive banner only when ads are ready and collapses on no-fill. Banners sit at the end of the Inicio, Análisis and Planes tabs only: never in forms, login, Perfil or the analysis/plan results. Both have `.web` variants that do nothing. Development always uses `TestIds`; never load real ad units in development (AdMob can suspend the account for it).
- Builds use EAS (`eas.json`: `development` dev client, `preview` APK and `production`, each with the deployed `EXPO_PUBLIC_API_URL`; `production` also carries the AdMob IDs). `app.json` has `ios.bundleIdentifier` / `android.package` (`com.mineyara.app`).
- The API address is `EXPO_PUBLIC_API_URL` when set; otherwise the computer serving the app, port 8000 (see `.env.example`). The UI text is in Spanish.
- On Windows, start Expo from a path with an uppercase drive letter (`C:\...`); from `c:\...` Metro fails with `Unable to resolve "c:\C:\..."`.
- The backend sends no CORS headers, so the web build cannot call it; test on a phone or emulator.
- Path aliases: `@/*` → `src/*`, `@/assets/*` → `assets/*`.
