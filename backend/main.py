from fastapi import FastAPI
from routes.router import router



app = FastAPI(title="Mine Yara my own financial bot")
app.include_router(router)

@app.get("/health")
def health():
    return {"status": "ok"}