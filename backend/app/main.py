from fastapi import FastAPI

from .access import router as access_router
from .practice.api import router as practice_router
from .review.api import router as review_router

app = FastAPI(title="StudyMate")


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}

app.include_router(access_router)
app.include_router(practice_router)
app.include_router(review_router)
