"""R09. From backend run python -m scripts.p04_worker --out ../docs/delivery/wty-poc/evidence/r09.json.

Run the real process_one loop one job at a time. Only the clock, provider and
interruption sites are controlled. Each case gets a fresh private SQLite file.
"""
import argparse
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import multiprocessing
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import tempfile

from fastapi import HTTPException, Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

if __name__ == "__main__":
    os.environ["DATABASE_URL"] = "sqlite://"

from app.ai import service, worker
from app.ai.models import AiJob, BudgetMonth, JobInput
from app.ai.provider import DemoProvider, LEASE_DURATION
from app.ai.router import get_candidates
from app.db import Base
from app.models import Course, Material, MaterialVersion, User


T0 = datetime(2026, 12, 15, 6, tzinfo=timezone.utc)
CRASH = 91
CASES = {
    "authorize_send": "领取任务后，写入发送意图前",
    "record_reply": "写入发送意图并收到模拟响应后，响应落库前",
    "publish": "响应和费用已提交，发布前",
}


def seed(db):
    text = "A stack returns its most recently inserted item first."
    db.add(User(id="u"))
    db.flush()
    db.add(Course(id="c", owner_id="u", title="Synthetic"))
    db.flush()
    db.add(Material(id="m", owner_id="u", course_id="c", filename="demo.txt", content=text))
    db.flush()
    db.add(MaterialVersion(id="v", material_id="m", revision=1, filename="demo.txt",
                           created_at=T0, original=text.encode(), pages={"1": text},
                           outcome={"processingStatus": "completed"}))
    consent = service.change_consent(db, "u", True, T0, provider_name=DemoProvider.name)
    request = JobInput(course_id="c", purpose="questionGeneration", material_version_ids=["v"],
                       consent_id=consent.consent_id, expected_consent_version=consent.version,
                       submission_id="same-id", type_counts={"short": 1})
    return request, service.queue_job(db, "u", request, DemoProvider(), T0)


def child(url, ledger, site):
    class MeteredDemo(DemoProvider):
        def generate(self, request, prepared):
            reply = super().generate(request, prepared)
            with ledger.open("a", encoding="ascii") as f:
                print(self.pricing.cost(reply.input_tokens, reply.output_tokens), file=f)
            return reply

    def crash(*args):
        os._exit(CRASH)  # Intentionally skip cleanup only inside this test child.

    def late_then_current(db, lease, now):
        # Retry v1 while v2 is live, before v2 can hide the effect of a stale publish.
        assert lease.validating and lease.version == 2
        old = replace(lease, version=1, validating=False)
        service.publish(db, old, now)
        job = db.get(AiJob, lease.job_id)
        stale = {"attemptedLease": old.version, "activeLease": job.lease_version, "status": job.status,
                 "publications": db.connection().exec_driver_sql("SELECT count(*) FROM publications").scalar()}
        ledger.with_suffix(".stale").write_text(json.dumps(stale), encoding="ascii")
        assert stale["status"] == "validating" and stale["publications"] == 0
        service.publish(db, lease, now)

    bind = create_engine(url)
    if site:
        setattr(worker, site, crash)
        worker.process_one(bind, MeteredDemo(), lambda: T0)
        raise AssertionError("Fault site not reached")
    with Session(bind) as db:
        if db.scalars(select(AiJob)).one().status == "validating":
            worker.publish = late_then_current
    later = T0 + LEASE_DURATION + timedelta(seconds=1)
    worker.process_one(bind, MeteredDemo(), lambda: later)
    assert not worker.process_one(bind, MeteredDemo(), lambda: later)
    bind.dispose()


def run_case(site, directory):
    url = f"sqlite:///{directory / (site + '.db')}"
    ledger = directory / (site + ".txt")
    ledger.touch()
    bind = create_engine(url)
    log = {"中断位置": CASES[site]}

    def observe(stage):
        with Session(bind) as db:
            job = db.scalars(select(AiJob)).one()
            budget = db.scalars(select(BudgetMonth)).one()
            try:
                visible = len(get_candidates(job.id, db, "u", Response())["items"])
            except HTTPException as exc:
                assert exc.status_code == 404
                visible = 0
            log[stage] = {
                "status": job.status, "usage": job.usage_status, "reason": job.reason,
                "lease": job.lease_version, "sendIntent": job.sent_at is not None,
                "demoCalls": len(ledger.read_text().splitlines()),
                "stored": len((job.result or {}).get("items", [])), "visible": visible,
                "publications": db.connection().exec_driver_sql("SELECT count(*) FROM publications").scalar(),
                "reservedMicros": budget.reserved, "settledMicros": budget.settled,
            }
            return log[stage]

    try:
        Base.metadata.create_all(bind)
        with bind.begin() as conn:
            # Count actual committed publications, not just the final state.
            conn.exec_driver_sql("CREATE TABLE publications (version INTEGER)")
            conn.exec_driver_sql("""CREATE TRIGGER observe AFTER UPDATE OF status ON ai_jobs
                WHEN NEW.status='succeeded' BEGIN
                    INSERT INTO publications VALUES (NEW.lease_version);
                END""")
        with Session(bind) as db:
            request, job_id = seed(db)
        queued = observe("queued")
        assert queued["status"] == "queued" and queued["reservedMicros"] > 0
        for fault, expected, name in [(site, CRASH, "crash"), (None, 0, "restart")]:
            process = multiprocessing.get_context("spawn").Process(target=child, args=(url, ledger, fault))
            process.start()
            process.join(timeout=30)
            if process.is_alive():
                process.terminate()
                process.join()
                raise TimeoutError(name)
            assert process.exitcode == expected, (site, name, process.exitcode)
            observe(name)["childExit"] = process.exitcode
        before, after = log["crash"], log["restart"]
        assert before["lease"] == 1 and before["visible"] == before["publications"] == 0
        assert before["sendIntent"] == (site != "authorize_send")
        assert before["stored"] == int(site == "publish")
        assert after["demoCalls"] == 1
        with Session(bind) as db:
            assert service.queue_job(db, "u", request, DemoProvider(), T0 + LEASE_DURATION * 2) == job_id
        assert observe("sameIdRetry") == {k: v for k, v in after.items() if k != "childExit"}
        charge = int(ledger.read_text())
        if site == "record_reply":
            assert after["status"] == "outcomeUnknown" and after["usage"] == "unknown"
            assert after["reservedMicros"] == queued["reservedMicros"]
            assert after["visible"] == after["publications"] == after["settledMicros"] == 0
            with Session(bind) as db:
                service.reconcile(db, job_id, charge)
                try:
                    service.reconcile(db, job_id, charge)
                except ValueError:
                    log["duplicateReconcileRejected"] = True
                else:
                    raise AssertionError("Repeated reconciliation accepted")
            final = observe("manualReconcile")
            assert final["status"] == "outcomeUnknown" and final["visible"] == final["publications"] == 0
            log["处置"] = "保留预留额，禁止自动重发。模拟人工对账只结算一次，无法恢复未保存的结果。"
        else:
            final = after
            assert final["status"] == "succeeded" and final["lease"] == 2
            assert final["stored"] == final["visible"] == final["publications"] == 1
            if site == "publish":
                assert before["status"] == "validating" and before["settledMicros"] == charge
                log["stalePublish"] = json.loads(ledger.with_suffix(".stale").read_text(encoding="ascii"))
                log["处置"] = "旧租约 v1 尝试发布仍为 validating，v2 自动发布已存响应。"
            else:
                log["处置"] = "未发送即中断，v2 自动接管并完成首次模拟调用。"
        assert final["usage"] == "settled" and final["settledMicros"] == charge and not final["reservedMicros"]
        return {**log, "passed": True}
    finally:
        bind.dispose()


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so the checks are active")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    version = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    report = {
        "case": "R09", "commit": version, "executedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        "provider": "DemoProvider (local only)", "模拟时间": T0.isoformat(),
        "方法": "各场景独立临时库，每库一项合成任务。首个进程在指定位置退出，另一进程以租约到期后 1 秒的逻辑时钟恢复并再次空轮询。",
        "leaseSeconds": LEASE_DURATION.total_seconds(), "计量": "微元为模拟账本单位，未产生真实调用或费用。",
    }
    with tempfile.TemporaryDirectory(prefix="studymate-r09-") as folder:
        report["cases"] = {case: run_case(case, Path(folder)) for case in CASES}
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("R09 passed", *report["cases"])


if __name__ == "__main__":
    main()
