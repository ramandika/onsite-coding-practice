from fastapi import FastAPI

app = FastAPI(title="qwello-exam")


@app.get("/health")
def health() -> dict:
    return {"ok": True}
