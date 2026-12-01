# Mine Yara Monorepo

Mine Yara es una app móvil con un agente de IA que ayuda a las personas con sus finanzas personales. A partir de la información financiera del usuario, el agente hace un diagnóstico y arma planes concretos para:

- salir de deudas,
- comprar algo que el usuario quiere (por ejemplo, un vehículo),
- ahorrar,
- mejorar sus ingresos.

A futuro, el usuario podrá subir sus extractos bancarios y el agente le dirá qué mejorar.

> **Estado actual:** el proyecto está en una etapa inicial. Hoy existen los modelos de datos del backend, la configuración y la app móvil base de Expo. Las rutas de la API, la base de datos, el agente y el RAG están diseñados (como se describe abajo) pero todavía no implementados.

## Cómo funciona

1. El usuario ingresa y la app le pide su información financiera: ingresos, gastos, pagos de deuda, deudas y ahorros.
2. El sistema analiza esa información y muestra un diagnóstico: puntaje, nivel de endeudamiento, déficit mensual, resumen y recomendaciones.
3. Con el análisis a la vista, el usuario decide qué plan armar: salir rápido de una deuda, hacer una compra, ahorrar o mejorar ingresos.
4. El agente construye el plan teniendo en cuenta ese análisis.

Un usuario puede crear todos los análisis que quiera, y cada plan queda relacionado con un análisis específico.

## Arquitectura

```mermaid
flowchart TD
    user(["Usuario"])

    subgraph mobile["mobile_app/yaraapp"]
        app["App móvil<br/>Expo · React Native"]
    end

    subgraph backend["backend"]
        api["API<br/>FastAPI"]
        models["Modelos<br/>Pydantic"]
        agent["Agente<br/>LangGraph · LangChain"]
    end

    subgraph pg["PostgreSQL"]
        tables[("Datos de la app<br/>cuentas · análisis · deudas · ahorros · planes")]
        vectors[("pgvector<br/>embeddings para RAG")]
    end

    llm["Claude<br/>API de Anthropic"]

    user --> app
    app -- "HTTP / JSON" --> api
    api --> models
    api --> agent
    api -- "lee y guarda" --> tables
    agent -- "consulta el análisis" --> tables
    agent -- "busca contexto" --> vectors
    agent -- "prompt + contexto" --> llm
```

- **App móvil** (`mobile_app/yaraapp`): Expo y React Native con TypeScript. Es lo único que ve el usuario.
- **API** (`backend`): FastAPI. Valida todo lo que entra y sale con los modelos Pydantic de `backend/models/models.py`.
- **Agente**: un grafo de LangGraph que usa Claude para escribir el resumen, las recomendaciones y los pasos de cada plan.
- **PostgreSQL**: una sola base de datos para todo. Las tablas normales guardan los datos de la app y la extensión **pgvector** guarda los embeddings que el agente consulta como RAG.

## Flujo y modelos

Este diagrama muestra qué modelo viaja en cada paso.

```mermaid
sequenceDiagram
    actor U as Usuario
    participant A as App móvil
    participant B as API (FastAPI)
    participant G as Agente (LangGraph + Claude)
    participant D as PostgreSQL + pgvector

    U->>A: Se registra o inicia sesión
    A->>B: AccountCreate / LoginModel
    B->>D: Guarda o valida la cuenta
    B-->>A: AccountOut

    U->>A: Ingresa su información financiera
    A->>B: AnalysisCreate
    B->>D: Guarda análisis, deudas y ahorros
    B->>G: Pide el diagnóstico
    G->>D: Busca contexto (RAG)
    G-->>B: score, summary, recommendations
    B-->>A: AnalysisOut
    A-->>U: Puntaje, nivel de endeudamiento y déficit

    U->>A: Elige un objetivo para ese análisis
    A->>B: PlanCreate (analysis_id + goal)
    B->>G: Pide el plan
    G->>D: Lee el análisis y busca contexto (RAG)
    G-->>B: name, description, steps
    B->>D: Guarda el plan
    B-->>A: PlanOut
    A-->>U: Plan paso a paso
```

## Relación entre los datos

```mermaid
erDiagram
    ACCOUNT ||--o{ ANALYSIS : "crea"
    ANALYSIS ||--o{ DEBT : "incluye"
    ANALYSIS ||--o{ SAVING : "incluye"
    ANALYSIS ||--o{ PLAN : "respalda"
    DEBT |o--o{ PLAN : "deuda objetivo"

    ACCOUNT {
        int id
        string full_name
        string email
        string location
    }
    ANALYSIS {
        int id
        int user_id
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

El plan también guarda el detalle de su objetivo: la compra (`BuyingInfo`: nombre y precio) o la meta de ahorro (`SavingGoal`: nombre, monto y fecha opcional). Las deudas se guardan y se referencian por `id`; el nombre es solo lo que ve el usuario.

### Diagnóstico del análisis

| Dato | Cómo se obtiene |
| --- | --- |
| Deuda total | Suma de los montos de las deudas |
| Balance mensual | Ingresos − gastos − pagos de deuda |
| Déficit | Lo que falta cada mes cuando el balance es negativo; 0 si no falta |
| Nivel de endeudamiento | Fórmula fija según el porcentaje del ingreso que se va en pagos de deuda |
| Puntaje (0 a 100), resumen y recomendaciones | Se llenan cuando se procesa el análisis |

Niveles de endeudamiento:

| Pagos de deuda / ingreso mensual | Nivel |
| --- | --- |
| Menos de 20 % | `low` |
| De 20 % a menos de 35 % | `moderate` |
| De 35 % a menos de 50 % | `high` |
| 50 % o más | `critical` |

Sin ingresos, el nivel es `critical` si hay pagos de deuda y `low` si no los hay.

## Estructura del repositorio

| Carpeta | Contenido | Herramientas |
| --- | --- | --- |
| `backend/` | API, modelos, agente y acceso a datos | Python 3.13, uv, FastAPI, LangGraph |
| `mobile_app/yaraapp/` | App móvil | Expo SDK 58, React Native, TypeScript, bun |

Los dos proyectos son independientes y solo comparten el archivo `.env` de la raíz.

## Puesta en marcha

### Backend

```bash
cd backend
uv sync
```

Los comandos se ejecutan desde `backend/`, porque la configuración lee el `.env` de la raíz con una ruta relativa. Variables que debe tener ese `.env`:

| Variable | Uso |
| --- | --- |
| `DB_NAME`, `DB_HOST`, `DB_USERNAME`, `DB_PASSWORD` | Conexión a PostgreSQL |
| `API_AUTH_KEY` | Autenticación de la API |
| `LOCALHOST_API` | Dirección local de la API |
| `ANTHROPIC_API_KEY` | Acceso a Claude (opcional por ahora) |

Todavía no hay un servidor ASGI entre las dependencias, así que la API aún no se puede levantar.

### App móvil

```bash
cd mobile_app/yaraapp
bun install
bunx expo start
```
