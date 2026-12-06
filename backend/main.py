from contextlib import asynccontextmanager

from fastapi import FastAPI

from db.db import init_db
from routes.router import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once when the server starts: create the tables that do not exist yet.
    init_db()
    yield


app = FastAPI(title="Mine Yara my own financial bot", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "ok"}
