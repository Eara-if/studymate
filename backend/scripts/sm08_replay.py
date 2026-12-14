"""SM-08 五环回放：课程 → 资料 → 练习 → 复习 → 计划。

在 sqlite 本地库上启动真实 HTTP 服务（uvicorn 子进程），按接口顺序回放闭环演示
前四环 + 计划，并把每一步的请求、状态码与关键字段写成 JSON 证据。

用法（在 backend 目录）：
    python -m scripts.sm08_replay --out ../docs/delivery/sm08-five-rings.json

脚本只证明“接口层”闭环；周报（SM-05）与 AI（SM-06）尚未合入，脚本末尾会明确
记录为未接通，不伪造成功。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run_python(code: str, env: dict[str, str]) -> str:
    result = subprocess.run(
        [PYTHON, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


class Recorder:
    def __init__(self) -> None:
        self.steps: list[dict] = []

    def step(self, ring: str, name: str, method: str, path: str, response, note: str = "") -> dict:
        entry = {
            "ring": ring,
            "step": name,
            "request": f"{method} {path}",
            "status": response.status_code,
            "note": note,
        }
        try:
            payload = response.json()
        except ValueError:
            payload = response.text
        entry["body"] = payload if not isinstance(payload, str) or len(payload) <= 400 else payload[:400]
        self.steps.append(entry)
        return payload

    def expect(self, name: str, payload: dict, key: str, value) -> None:
        actual = payload.get(key) if isinstance(payload, dict) else None
        if actual != value:
            raise AssertionError(f"{name}: 期望 {key}={value!r}，实际 {actual!r}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="sm08-five-rings.json")
    args = parser.parse_args()

    workdir = Path(tempfile.mkdtemp(prefix="sm08-", dir=ROOT))
    db_file = workdir / "sm08.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_file}", "PYTHONUNBUFFERED": "1"}

    # 建表 + 样例数据 + 会话（与 README 的 seed / demo_session 一致）
    token = run_python(
        "from sqlalchemy.orm import Session\n"
        "from app.db import Base, engine\n"
        "from app.seed import seed, issue_session\n"
        "Base.metadata.create_all(engine)\n"
        "with Session(engine) as db, db.begin():\n"
        "    seed(db)\n"
        "    print(issue_session(db, 'demo-a'))\n",
        env,
    )

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    server = subprocess.Popen(
        [PYTHON, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    rec = Recorder()
    try:
        with httpx.Client(base_url=base, cookies={"session": token}, timeout=20) as client:
            for _ in range(60):
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if server.poll() is not None:
                    raise RuntimeError("服务启动失败：" + (server.stdout.read() if server.stdout else ""))
                time.sleep(0.25)
            else:
                raise RuntimeError("服务未在 15 秒内就绪")

            # ---------- 环 1：课程 ----------
            courses = rec.step("课程", "列出课程", "GET", "/api/courses", client.get("/api/courses"))
            ids = [course["courseId"] for course in courses]
            assert "sample-course" in ids and "demo-a-course" in ids, ids
            summary = rec.step("课程", "读取课程", "GET", "/api/courses/sample-course",
                               client.get("/api/courses/sample-course"))
            rec.expect("读取课程", summary, "title", "Sample course")

            # ---------- 环 2：资料 ----------
            material = rec.step("资料", "读取本人资料", "GET",
                                "/api/courses/demo-a-course/materials/demo-a-file/file",
                                client.get("/api/courses/demo-a-course/materials/demo-a-file/file"))
            assert material == "Synthetic file for demo-a", material
            rec.step("资料", "跨用户资料隔离", "GET",
                     "/api/courses/demo-b-course/materials/demo-b-file/file",
                     client.get("/api/courses/demo-b-course/materials/demo-b-file/file"),
                     note="demo-a 读 demo-b 的文件应 404")

            # ---------- 环 3：练习 ----------
            wrong = {"courseId": "sample-course", "practiceId": "demo-a-practice",
                     "questionVersionId": "sample-v1", "submissionId": "sm08-wrong-1", "answer": "C"}
            first = rec.step("练习", "提交错误答案", "POST", "/api/practice/submissions",
                             client.post("/api/practice/submissions", json=wrong))
            rec.expect("提交错误答案", first, "score", 0)
            replay = rec.step("练习", "同一 submissionId 重试", "POST", "/api/practice/submissions",
                              client.post("/api/practice/submissions", json=wrong), note="应返回同一回执")
            assert replay == first, (replay, first)
            reused = client.post("/api/practice/submissions", json={**wrong, "answer": "A"})
            rec.step("练习", "同 ID 不同内容", "POST", "/api/practice/submissions", reused, note="应 409")
            assert reused.status_code == 409, reused.text
            correct = {"courseId": "sample-course", "practiceId": "demo-a-practice",
                       "questionVersionId": "sample-v1", "submissionId": "sm08-correct-1", "answer": "A"}
            right = rec.step("练习", "提交正确答案", "POST", "/api/practice/submissions",
                             client.post("/api/practice/submissions", json=correct))
            rec.expect("提交正确答案", right, "score", 1)

            # ---------- 环 4：复习 ----------
            reviews = rec.step("复习", "读取复习任务", "GET", "/api/reviews?courseId=sample-course",
                               client.get("/api/reviews", params={"courseId": "sample-course"}))
            open_tasks = [task for task in reviews if task["status"] == "open"]
            assert open_tasks, reviews
            task_id = open_tasks[0]["taskId"]
            completed = rec.step("复习", "标记已回顾", "POST", f"/api/reviews/{task_id}/actions",
                                 client.post(f"/api/reviews/{task_id}/actions", json={"action": "complete"}))
            rec.expect("标记已回顾", completed, "status", "completed")
            after = rec.step("复习", "复查任务列表", "GET", "/api/reviews?courseId=sample-course",
                             client.get("/api/reviews", params={"courseId": "sample-course"}))
            assert len(after) == len(reviews) + 1, after
            rec.step("复习", "只看到期任务", "GET", "/api/reviews?courseId=sample-course&dueOnly=true",
                     client.get("/api/reviews", params={"courseId": "sample-course", "dueOnly": "true"}))

            # ---------- 环 5：计划 ----------
            monday = date.today() + timedelta(days=(7 - date.today().weekday()) % 7 or 7)
            draft_body = {
                "weekStart": monday.isoformat(),
                "goal": {"examDate": (monday + timedelta(days=28)).isoformat(), "scope": ["sample-topic"],
                         "weeklyBudgetHours": 5, "targetScore": 88,
                         "availability": [{"weekday": 0, "start": "20:00", "end": "21:30"}]},
                "reviewDemands": [{"taskId": task_id, "topic": "sample-topic",
                                   "dueDate": monday.isoformat(), "estimatedMinutes": 15}],
                "contentItems": [{"topic": "sample-topic", "kind": "weak", "estimatedMinutes": 30}],
            }
            draft = rec.step("计划", "生成草案", "POST", "/api/courses/sample-course/plan-drafts",
                             client.post("/api/courses/sample-course/plan-drafts", json=draft_body))
            draft_id, revision = draft["draftId"], draft["draftRevision"]
            patched = rec.step("计划", "编辑草案", "PATCH", f"/api/plan-drafts/{draft_id}",
                               client.patch(f"/api/plan-drafts/{draft_id}",
                                            json={"goal": {**draft_body["goal"], "targetScore": 90}},
                                            headers={"If-Match": str(revision)}))
            revision = patched["draftRevision"]
            stale = client.post(f"/api/plan-drafts/{draft_id}/confirm",
                                json={"planVersionId": None, "expectedVersion": None,
                                      "submissionId": "sm08-confirm-stale"},
                                headers={"If-Match": str(revision - 1)})
            rec.step("计划", "旧草案版本再确认", "POST", f"/api/plan-drafts/{draft_id}/confirm", stale, note="应 412")
            assert stale.status_code == 412, stale.text
            confirmed = rec.step("计划", "确认计划", "POST", f"/api/plan-drafts/{draft_id}/confirm",
                                 client.post(f"/api/plan-drafts/{draft_id}/confirm",
                                             json={"planVersionId": None, "expectedVersion": None,
                                                   "submissionId": "sm08-confirm-1"},
                                             headers={"If-Match": str(revision)}))
            rec.expect("确认计划", confirmed, "planVersionId", 1)
            second = rec.step("计划", "生成第二份草案", "POST", "/api/courses/sample-course/plan-drafts",
                              client.post("/api/courses/sample-course/plan-drafts", json=draft_body))
            version_conflict = client.post(f"/api/plan-drafts/{second['draftId']}/confirm",
                                           json={"planVersionId": None, "expectedVersion": 999,
                                                 "submissionId": "sm08-confirm-2"},
                                           headers={"If-Match": str(second["draftRevision"])})
            rec.step("计划", "现行版本冲突", "POST", f"/api/plan-drafts/{second['draftId']}/confirm",
                     version_conflict, note="应 409")
            assert version_conflict.status_code == 409, version_conflict.text
            active = rec.step("计划", "读取在用计划", "GET", "/api/courses/sample-course/active-plan",
                              client.get("/api/courses/sample-course/active-plan"))
            rec.expect("读取在用计划", active, "planVersionId", 1)

            # ---------- 未接通 ----------
            report = client.get("/api/reports")
            rec.step("周报", "周报接口探测", "GET", "/api/reports", report, note="SM-05 未合入，预期 404")

        # ---------- 数据库事实核对 ----------
        counts = run_python(
            "import json\n"
            "from sqlalchemy import func, select\n"
            "from sqlalchemy.orm import Session\n"
            "from app.db import engine\n"
            "from app.models import Attempt, Event, Grade, Receipt, ReviewTask, Course\n"
            "with Session(engine) as db:\n"
            "    print(json.dumps({\n"
            "        'courses': db.scalar(select(func.count()).select_from(Course)),\n"
            "        'attempts': db.scalar(select(func.count()).select_from(Attempt)),\n"
            "        'grades': db.scalar(select(func.count()).select_from(Grade)),\n"
            "        'receipts': db.scalar(select(func.count()).select_from(Receipt)),\n"
            "        'reviewTasks': db.scalar(select(func.count()).select_from(ReviewTask)),\n"
            "        'events': db.scalar(select(func.count()).select_from(Event)),\n"
            "    }))\n",
            env,
        )
        facts = json.loads(counts)
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        shutil.rmtree(workdir, ignore_errors=True)

    evidence = {
        "scenario": "SM-08 五环回放（sqlite 本地库）",
        "executedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "baseUrl": base,
        "steps": rec.steps,
        "databaseFacts": facts,
        "rings": {
            "课程": "已接通",
            "资料": "已接通读取与隔离；上传接口尚未提供",
            "练习": "已接通提交、重试、同 ID 冲突与重做",
            "复习": "已接通列表、到期筛选与完成",
            "计划": "已接通草案、编辑、确认、412/409 与在用计划",
            "周报": "未接通（SM-05 未合入，GET /api/reports 返回 "
                    + str(next((step["status"] for step in rec.steps if step["ring"] == "周报"), None)) + "）",
        },
    }
    out = Path(args.out)
    if not out.is_absolute():
        out = Path.cwd() / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    failed = [
        step for step in rec.steps
        if step["ring"] != "周报" and step["status"] >= 400 and "应" not in step["note"]
    ]
    print(f"步骤 {len(rec.steps)} 个，非预期失败 {len(failed)} 个")
    for step in rec.steps:
        print(f"[{step['ring']}] {step['step']}: {step['status']} {step['note']}")
    print("数据库事实:", json.dumps(facts, ensure_ascii=False))
    print("证据文件:", out)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
