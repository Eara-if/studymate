"""Bounded, all-or-nothing snapshots. Never serve a private material URL."""
from hashlib import sha256
from typing import Annotated, Literal
import unicodedata
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from ..materials.extract import extract
from ..materials.parse import MAX_BYTES, MAX_PAGES, MAX_SLIDES
from ..models import CommunityFile, Course, Material, MaterialVersion

LIMIT = 10
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24, pattern=r"^[^#\s,，\x00]+$")]
Tags = Annotated[list[Tag], Field(max_length=6)]


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    submissionId: str = Field(min_length=1, max_length=64)
    courseId: str | None = Field(default=None, min_length=1, max_length=64)
    circleId: str | None = Field(default=None, min_length=1, max_length=32)
    category: Literal["问题求助", "笔记分享", "题库分享", "教材分享", "PPT分享", "经验交流"] = "笔记分享"
    tags: Tags = Field(default_factory=list)
    allowImport: bool = False
    allowAI: bool = False
    stem: str = Field(default="", max_length=2000)
    answer: str = Field(default="", max_length=5000)
    jobId: str | None = Field(default=None, max_length=64)
    itemId: str | None = Field(default=None, max_length=64)
    publicCourseId: str | None = Field(default=None, max_length=64)
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=600)
    licensed: bool
    versions: list[str] = Field(default_factory=list, max_length=LIMIT)
    paths: list[str] = Field(default_factory=list, max_length=LIMIT)


async def parse_upload(request):
    async def limited():
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BYTES + 65536:
                raise MultiPartException("上传总量超过 20 MB。")
            yield chunk

    try:
        parser = MultiPartParser(request.headers, limited(), max_files=LIMIT, max_fields=1)
        form = await parser.parse()
        try:
            manifest = Manifest.model_validate_json(form.get("manifest"))
            files = form.getlist("files")
            if len(files) != len(manifest.paths) or not all(isinstance(f, UploadFile) for f in files):
                raise ValueError()
            count = len(files) + len(manifest.versions)
            if bool(manifest.courseId) == bool(manifest.circleId) or count > LIMIT:
                raise ValueError()
            if not count and (not manifest.circleId or not (manifest.description.strip() or manifest.stem.strip())):
                raise ValueError()
            if manifest.stem or manifest.answer or manifest.jobId or manifest.itemId or manifest.publicCourseId:
                if (not manifest.circleId or manifest.category != "题库分享" or not manifest.stem.strip()
                        or not manifest.answer.strip() or bool(manifest.jobId) != bool(manifest.itemId)):
                    raise ValueError()
            fields = [manifest.title, manifest.description, manifest.courseId or "", manifest.circleId or "", manifest.submissionId,
                      manifest.stem, manifest.answer, manifest.jobId or "", manifest.itemId or "",
                      manifest.publicCourseId or "", *manifest.paths, *manifest.versions]
            if not manifest.title.strip() or any("\x00" in value for value in fields):
                raise ValueError()
            if not manifest.licensed:
                raise HTTPException(403, "请确认你有权分享所选文件。")
            return manifest, [(path, await f.read()) for path, f in zip(manifest.paths, files)]
        finally:
            await form.close()
    except MultiPartException as exc:
        raise HTTPException(413, "最多 10 份文件，合计不超过 20 MB。") from exc
    except ValueError as exc:
        raise HTTPException(422, "请检查标题、标签、正文或附件清单。") from exc


def snapshot(db, user, manifest, uploads):
    total = sum(len(raw) for _, raw in uploads)
    for version in manifest.versions:
        row = db.execute(select(MaterialVersion.filename, MaterialVersion.original, MaterialVersion.outcome)
                         .join(Material).join(Course).where(
            MaterialVersion.id == version, Material.owner_id == user,
            Course.owner_id == user, Course.archived.is_(False))).one_or_none()
        if not row:
            raise HTTPException(404, "所选个人资料不可访问，请重新选择。")
        if row.outcome.get("circleImport"):
            raise HTTPException(403, "导入的圈内副本不能再次转发。")
        total += len(row.original)
        if total > MAX_BYTES:
            raise HTTPException(413, "文件合计不能超过 20 MB。")
        uploads.append((row.filename, row.original))
    if total > MAX_BYTES:
        raise HTTPException(413, "文件合计不能超过 20 MB。")
    digest = sha256(manifest.model_dump_json().encode())
    seen = set()
    attachments = []
    for name, raw in uploads:
        parts = name.split("/")
        if (len(name) > 300 or any(not p.strip() or p.startswith(".") or p != p.strip() for p in parts)
                or any(c in '\\:*?"<>|' or unicodedata.category(c).startswith("C") for c in name)
                or not name.lower().endswith((".pdf", ".pptx")) or name.casefold() in seen):
            raise HTTPException(422, "请检查重复路径和文件名，仅支持 PDF、PPTX。")
        seen.add(name.casefold())
        result, _ = extract(name, raw)
        # Image-only PDFs are useful handwritten notes even without extracted text.
        maximum = MAX_PAGES if result["kind"] == "pdf" else MAX_SLIDES
        if not 0 < result["pageCount"] <= maximum:
            raise HTTPException(422, f"{name} 无法读取，请检查格式、加密或页数。")
        digest.update(sha256(raw).digest())
        attachments.append(CommunityFile(id=uuid4().hex, path=name, size=len(raw), content=raw))
    return attachments, digest.hexdigest(), total
