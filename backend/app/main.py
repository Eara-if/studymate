from fastapi import FastAPI

from .planning.router import router as planning_router

app = FastAPI(title="StudyMate")
app.include_router(planning_router)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}
