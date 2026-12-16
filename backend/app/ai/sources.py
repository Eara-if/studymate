from dataclasses import dataclass
from hashlib import sha256
import json
import re
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Course, Material, MaterialVersion
from .models import JobInput, SourceRef

FRAGMENT_CHARS = 480
MAX_FRAGMENTS = 8


class SourceUnavailable(Exception):
    pass


@dataclass(frozen=True)
class Fragment:
    ref: SourceRef
    text: str


@dataclass(frozen=True)
class Sources:
    digest: str
    fragments: tuple[Fragment, ...]
    failed_pages: tuple[int | str, ...]
    warnings: tuple[str, ...]


def digest_json(value) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def load_sources(db: Session, user: str, request: JobInput, *, lock: bool = False) -> Sources:
    course = db.get(Course, request.course_id, populate_existing=True, with_for_update=lock)
    if course is None or course.archived or course.owner_id not in (None, user):
        raise SourceUnavailable
    query = (
        select(MaterialVersion.id, MaterialVersion.pages, MaterialVersion.outcome)
        .join(Material)
        .where(Material.course_id == course.id, Material.owner_id == user,
               MaterialVersion.id.in_(request.material_version_ids))
        .order_by(MaterialVersion.id)
    )
    if lock:
        query = query.with_for_update(of=(Material, MaterialVersion))
    versions = db.execute(query).all()
    if len(versions) != len(request.material_version_ids):
        raise SourceUnavailable

    fingerprint, failed, warnings, fragments = [], [], [], []
    keywords = tuple(part.casefold() for key in request.knowledge_point_ids
                     for part in re.split(r"\s+", key) if part)
    # Break ties on partial Chinese topic matches without displacing exact hits.
    pairs = {word[i:i+2] for key in keywords for word in re.findall(r"[\u4e00-\u9fff]{3,}", key)
             for i in range(len(word) - 1)}
    # Match Latin terms and overlapping Chinese pairs without sending a search to another service.
    terms = set()
    if request.question:
        for word in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9_]+", request.question.casefold()):
            if "\u4e00" <= word[0] <= "\u9fff":
                terms.update(word[i:i+2] for i in range(len(word)-1))
            elif len(word) >= 2:
                terms.add(word)
    for version_id, pages, outcome in versions:
        if outcome.get("circleImport") and not outcome.get("allowAI"):
            raise SourceUnavailable
        kind = "slide" if outcome.get("kind") == "pptx" else "page"
        fingerprint.append((version_id, digest_json(pages), outcome.get("processingStatus")))
        for page in outcome.get("failedPages", []):
            failed.append(page if len(versions) == 1 else f"{version_id}:{kind}:{page}")
        if outcome.get("failedPages"):
            warnings.append(f"资料 {version_id} 有页面未提取到文字")
        if outcome.get("processingStatus") != "completed":
            continue
        for page, content in sorted(pages.items(), key=lambda row: int(row[0])):
            clean = " ".join(content.split())
            for offset in range(0, len(clean), FRAGMENT_CHARS):
                excerpt = clean[offset:offset + FRAGMENT_CHARS].strip()
                if not excerpt:
                    continue
                content_hash = sha256(excerpt.encode("utf-8")).hexdigest()
                fragment_id = str(uuid5(NAMESPACE_URL, f"{version_id}/{kind}/{page}/{offset}/{content_hash}"))
                ref = SourceRef(fragment_id=fragment_id, material_version_id=version_id,
                                location=f"{kind}:{page}", content_hash=content_hash)
                folded = excerpt.casefold()
                score = sum(keyword in folded for keyword in keywords) + sum(t in folded for t in terms)
                fragments.append(((score, sum(pair in folded for pair in pairs)), Fragment(ref, excerpt)))
    fragments.sort(key=lambda row: row[0], reverse=True)
    selected = tuple(fragment for _, fragment in fragments[:MAX_FRAGMENTS])
    if len(fragments) > len(selected):
        warnings.append("仅使用与本次任务相关的资料片段")
    return Sources(digest_json(fingerprint), selected, tuple(failed), tuple(warnings))
