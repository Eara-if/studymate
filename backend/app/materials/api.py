from datetime import datetime, timezone
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select, delete
from sqlalchemy.orm import defer

from ..auth.access import CurrentUser, DB, accessible_course
from ..models import Material, MaterialVersion
from .extract import extract
from .parse import MAX_BYTES

router = APIRouter(prefix="/api/courses/{course_id}/materials", tags=["materials"])


def owned(db, user, course_id, material_id, lock=False):
    accessible_course(db, user, course_id)
    item = db.get(Material, material_id, with_for_update=lock)
    if item is None or item.owner_id != user or item.course_id != course_id:
        raise HTTPException(404, "Material not found")
    return item


def summary(version):
    return {"materialId": version.material_id, "materialVersionId": version.id,
            "name": version.filename, "createdAt": version.created_at,
            "revision": version.revision, **version.outcome}


@router.get("")
def materials(course_id: str, db: DB, user: CurrentUser):
    accessible_course(db, user, course_id)
    versions = db.scalars(select(MaterialVersion).options(
        defer(MaterialVersion.original), defer(MaterialVersion.pages)).join(Material).where(
        Material.course_id == course_id, Material.owner_id == user
    ).order_by(MaterialVersion.created_at.desc(), MaterialVersion.revision.desc()))
    return [summary(v) for v in versions]


@router.post("", status_code=201)
async def upload(course_id: str, request: Request, db: DB, user: CurrentUser,
                 filename: str = Query(min_length=1, max_length=200), materialId: str | None = None):
    if accessible_course(db, user, course_id).owner_id != user:
        raise HTTPException(403, "请在个人课程中上传。")
    if materialId is not None:
        owned(db, user, course_id, materialId)
    if not filename.lower().endswith((".pdf", ".pptx")) or any(c in filename for c in "/\\\r\n\x00"):
        raise HTTPException(422, "只支持 PDF 和 PPTX 文件。")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "文件超过 20 MB。")
        data.extend(chunk)
    raw = bytes(data)
    result, pages = await run_in_threadpool(extract, filename, raw)
    if result["pageCount"] > 200:
        raise HTTPException(413, result["reason"])
    revision = 1
    if materialId is not None:
        item = owned(db, user, course_id, materialId, lock=True)
        last = db.scalar(select(MaterialVersion.revision).where(
            MaterialVersion.material_id == item.id).order_by(MaterialVersion.revision.desc()).limit(1))
        revision = (last or 0) + 1
    else:
        item = Material(id=uuid4().hex, course_id=course_id, owner_id=user)
        db.add(item)
    item.filename = filename
    item.content = "\n".join(pages.values())
    db.flush()
    version = MaterialVersion(id=uuid4().hex, material_id=item.id, revision=revision,
                              created_at=datetime.now(timezone.utc), filename=filename,
                              original=raw, pages=pages, outcome=result)
    db.add(version)
    db.commit()
    return summary(version)


@router.delete("/{material_id}")
def remove(course_id: str, material_id: str, db: DB, user: CurrentUser):
    item = owned(db, user, course_id, material_id, lock=True)
    db.execute(delete(MaterialVersion).where(MaterialVersion.material_id == item.id))
    db.delete(item)
    db.commit()
    return {"deleted": True}


def version_for(db, user, course_id, material_id, version_id):
    owned(db, user, course_id, material_id)
    version = db.get(MaterialVersion, version_id)
    if not version or version.material_id != material_id:
        raise HTTPException(404, "Unknown version")
    return version


@router.get("/{material_id}/versions/{version_id}/pages/{page}")
def source(course_id: str, material_id: str, version_id: str, page: int, db: DB, user: CurrentUser):
    version = version_for(db, user, course_id, material_id, version_id)
    text = version.pages.get(str(page))
    if not text:
        raise HTTPException(404, "此页无可用文字。")
    return {"materialVersionId": version_id, "page": page, "text": text}


@router.get("/{material_id}/versions/{version_id}/file")
def original(course_id: str, material_id: str, version_id: str, db: DB, user: CurrentUser):
    version = version_for(db, user, course_id, material_id, version_id)
    pdf = version.outcome["kind"] == "pdf" and version.outcome["processingStatus"] == "completed"
    mode = "inline" if pdf else "attachment"
    return Response(version.original, media_type="application/pdf" if pdf else "application/octet-stream",
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                             "Content-Disposition": mode + "; filename*=UTF-8''" + quote(version.filename)})
