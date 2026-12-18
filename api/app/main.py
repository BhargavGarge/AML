from fastapi import FastAPI

app = FastAPI(title="AML Case Manager API", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
