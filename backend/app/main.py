from fastapi import FastAPI

from .auth.access import public_mode

from .auth.accounts import router as accounts_router
from .ai.router import router as ai_router
from .ai.worker import lifespan
from .community.api import router as community_router
from .community.circles import router as circles_router
from .materials.api import router as materials_router
from .courses.api import router as catalog_router
from .planning.resources import router as plan_resources_router
from .planning.router import router as planning_router
from .planning.companion import router as companion_router
from .auth.access import router as access_router
from .practice.records import router as records_router
from .practice.preview import router as preview_router
from .practice.api import router as practice_router
from .review.api import router as review_router
from .reports.router import router as reports_router

app = FastAPI(title="StudyMate", openapi_url=None if public_mode() else "/openapi.json", lifespan=lifespan)
app.include_router(planning_router)
app.include_router(plan_resources_router)
app.include_router(companion_router)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}

app.include_router(access_router)
app.include_router(accounts_router)
app.include_router(catalog_router)
app.include_router(materials_router)
app.include_router(community_router)
app.include_router(circles_router)
app.include_router(practice_router)
app.include_router(preview_router)
app.include_router(records_router)
app.include_router(review_router)
app.include_router(reports_router)
app.include_router(ai_router)
