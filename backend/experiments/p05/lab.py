"""Isolated inputs and SQLite fixtures for the SM-09 evaluation."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

from app.ai.models import JobInput, TYPE_NAMES
from app.ai.provider import DemoProvider, get_provider
from app.db import Base
from app.models import Course, Material, MaterialVersion, User

BACKEND = Path(__file__).resolve().parents[2]
PLAN = BACKEND.parent / "docs/contracts/ai-validation-plan.json"
FIXTURES = Path(__file__).with_name("fixtures.json")
OWNER = "sm09-review"


def now():
    return datetime.now(timezone.utc)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def fixtures():
    data = read_json(FIXTURES)
    plan = read_json(PLAN)["cases"]
    case_ids = [row["id"] for row in data["quality"]]
    expected = {row["id"]: row for row in plan if row["category"] != "boundary_validation"}
    if len(case_ids) != 50 or set(case_ids) != set(expected):
        raise ValueError("SM-09 quality fixtures must cover the 50 planned cases exactly")
    for case in data["quality"]:
        planned = expected[case["id"]]
        if case.get("questionType") != planned.get("type"):
            raise ValueError(f"Question type differs from the plan for {case['id']}")
        material = data["materials"][case["materials"][0]]
        if planned.get("course") and material["course"] != planned["course"]:
            raise ValueError(f"Course differs from the plan for {case['id']}")
        if not case["reference"] or not case["terms"]:
            raise ValueError(f"Missing reference or input for {case['id']}")
        job_input(case)
    queries = data["retrieval"]
    if len(queries) != 20 or len({row["id"] for row in queries}) != 20:
        raise ValueError("Expected 20 distinct retrieval queries")
    for row in queries:
        pages = data["materials"][row["material"]]["pages"]
        if not row["query"].strip() or not row["expectedPages"] or any(
            not 1 <= page <= len(pages) or not pages[page - 1].strip() for page in row["expectedPages"]
        ):
            raise ValueError(f"Invalid retrieval annotation for {row['id']}")
    return data


def evidence(kind, data=None):
    commit = run(["git", "rev-parse", "HEAD"], cwd=BACKEND, capture_output=True, text=True)
    return {"kind": kind, "runId": uuid4().hex, "recordedAt": now().isoformat(),
            "commit": commit.stdout.strip() if commit.returncode == 0 else None,
            "fixtureVersion": data["version"] if data else None,
            "fixtureSha256": sha256(FIXTURES.read_bytes()).hexdigest() if data else None}


@contextmanager
def laboratory(data):
    with TemporaryDirectory(prefix="studymate-sm09-") as directory:
        engine = create_engine(URL.create("sqlite", database=str(Path(directory) / "experiment.sqlite")))
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as db, db.begin():
                db.add(User(id=OWNER))
                db.flush()
                for version, document in data["materials"].items():
                    add_document(db, OWNER, version, document)
            yield engine
        finally:
            engine.dispose()


def add_document(db, user, version, document, *, course=None):
    course = course or version
    pages = {str(index): content for index, content in enumerate(document["pages"], 1) if content.strip()}
    material_id = f"{version}-file"
    if db.get(Course, course) is None:
        db.add(Course(id=course, owner_id=user, title=document["course"]))
        db.flush()
    db.add(Material(id=material_id, owner_id=user, course_id=course,
                    filename=f"{version}.pdf", content="\n".join(pages.values())))
    db.flush()
    failed = [int(index) for index, content in enumerate(document["pages"], 1) if not content.strip()]
    outcome = {"processingStatus": "completed" if pages else "failed", "kind": "pdf", "failedPages": failed}
    db.add(MaterialVersion(id=version, material_id=material_id, revision=1, filename=f"{version}.pdf",
                           created_at=now(), original=b"", pages=pages, outcome=outcome))


def job_input(case, consent_id="evaluation", version=1, *, course=None):
    settings = {}
    if "questionType" in case:
        settings = {"questionCount": 1, "typeCounts": {TYPE_NAMES[case["questionType"]]: 1}}
    return JobInput(courseId=course or case["materials"][0],
                    purpose=case.get("purpose", "questionGeneration" if settings else "explanation"),
                    materialVersionIds=case["materials"], knowledgePointIds=case["terms"],
                    consentId=consent_id, expectedConsentVersion=version, submissionId=case["id"], **settings)


def provider(mode):
    if mode == "demo":
        return DemoProvider()
    configured = get_provider()
    if configured is None or configured.name != "DeepSeek":
        raise ValueError("DeepSeek 要使用 SM-06 已核实的模型、费率和本地密钥配置")
    return configured
