from fastapi import FastAPI

app = FastAPI(title="StudyMate")


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}
