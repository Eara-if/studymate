from dataclasses import dataclass
from hashlib import sha256
from itertools import zip_longest
import json
import re
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Course, Enrollment, Material, MaterialVersion
from .models import JobInput, SourceRef

FRAGMENT_CHARS = 480
MAX_FRAGMENTS = 8
OVERVIEW = re.compile(
    r"主要(?:讲|内容|研究|介绍)|讲了什么|讲的是什么|主题是什么|全文|整篇|整份|主旨|大意"
    r"|(?:概述|概括|总结|梳理).{0,8}(?:资料|讲义|论文|课件|文章|文档|内容)|^(?:概述|概括|总结)$"
    r"|\b(?:overview|summari[sz]e|summary|main idea|what is (?:this|the) (?:paper|article) about)\b", re.I)
PAGE = re.compile(r"第\s*([0-9]{1,5})\s*[页张]|\b(?:page|slide)\s*([0-9]{1,5})\b", re.I)
INTRO = re.compile(r"\babstract\b|摘\s*要", re.I)
ENDING = re.compile(r"\bconclusions?\b|结论|结语|总结与展望", re.I)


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


def overview_pages(pages):
    """Order one excerpt per readable page, keeping coverage even if the prompt is truncated."""
    page_count = len(pages)
    intro = next((i for i, f in enumerate(pages) if INTRO.search(f.text)), 0)
    end = next((i for i in reversed(range(page_count)) if ENDING.search(pages[i].text)), page_count - 1)
    order = list(dict.fromkeys([intro, end]))
    while len(order) < min(page_count, MAX_FRAGMENTS):
        # Prefer the page farthest from those already chosen.
        order.append(max(range(page_count), key=lambda i: min(abs(i - j) for j in order)))
    return [pages[i] for i in order]


def select_fragments(ranked, overview):
    if not ranked:
        return ()
    # Preserve targeted matches. Within a score tie, try each page before reusing one.
    if not overview and any(score > (0, 0) for score, _ in ranked):
        ranked.sort(key=lambda row: row[0], reverse=True)
        seen, ordered = {}, []
        for score, fragment in ranked:
            key = (fragment.ref.material_version_id, fragment.ref.location)
            count = seen.get(key, 0)
            ordered.append(((score, -count), fragment))
            seen[key] = count + 1
        ordered.sort(key=lambda row: row[0], reverse=True)
        return tuple(f for _, f in ordered[:MAX_FRAGMENTS])

    documents = {}
    for _, fragment in ranked:
        by_page = documents.setdefault(fragment.ref.material_version_id, {})
        location = fragment.ref.location
        # The abstract or conclusion may start after the first chunk of its page.
        if location not in by_page or INTRO.search(fragment.text) or ENDING.search(fragment.text):
            by_page[location] = fragment
    groups = [overview_pages(list(pages.values())) for pages in documents.values()]
    chosen = [f for batch in zip_longest(*groups) for f in batch if f][:MAX_FRAGMENTS]
    if len(chosen) < MAX_FRAGMENTS:
        for _, fragment in ranked:
            if fragment not in chosen:
                chosen.append(fragment)
                if len(chosen) == MAX_FRAGMENTS:
                    break
    return tuple(chosen)


def catalog_source(db, user, course, *, lock=False):
    """Build a read-only, content-versioned source from the shipped course material."""
    if course.owner_id is not None or course.archived:
        return None
    if not db.get(Enrollment, (user, course.id), with_for_update=lock):
        return None

    from ..practice.banks.calculus import SOURCES
    from ..seed import EXAM_BANKS

    if course.id == "sample-course":
        pages = {str(page): f"{topic}：{text}" for page, (topic, text) in SOURCES.items()}
        name = f"{course.title} · 课程讲义"
    elif course.id in EXAM_BANKS:
        pages = {}
        for page, exercise in enumerate(EXAM_BANKS[course.id], 1):
            options = [f"{chr(65 + i)}. {option}" for i, option in enumerate(exercise.options)]
            pages[str(page)] = "\n".join([exercise.topic, exercise.stem, *options, exercise.explanation])
        name = f"{course.title} · 例题与解析"
    else:
        return None
    from ..practice.banks.tutorials import LESSONS, REFERENCES
    for topic, text, *_ in LESSONS.get(course.id, []):
        pages[str(len(pages)+1)] = f"{topic}：{text}\n参考：{REFERENCES[course.id]}"
    version = f"catalog-{course.id}-{digest_json(pages)[:24]}"
    return version, pages, name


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
    if any(key.startswith("catalog-") for key in request.material_version_ids):
        shared = catalog_source(db, user, course, lock=lock)
        if shared and shared[0] in request.material_version_ids:
            versions.append((shared[0], shared[1], {"processingStatus": "completed"}))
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
    requested_pages = {int(a or b) for a, b in PAGE.findall(request.question or "")}
    overview = not requested_pages and not keywords and (
        not request.question or OVERVIEW.search(request.question) is not None)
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
            if requested_pages and int(page) not in requested_pages:
                continue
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
    if requested_pages:
        available = {int(f.ref.location.split(":")[1]) for _, f in fragments}
        if requested_pages - available:
            warnings.append("指定的页码中有页面不存在或未提取到文字。")
    selected = select_fragments(fragments, overview)
    if len(fragments) > len(selected):
        warnings.append("本次仅选取部分资料片段，未覆盖全文。")
    return Sources(digest_json(fingerprint), selected, tuple(failed), tuple(warnings))
