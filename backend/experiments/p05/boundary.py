"""Replay the existing regression cases and link separate review evidence."""
from pathlib import Path
from subprocess import TimeoutExpired, run
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from .lab import BACKEND, PLAN, evidence, read_json

AUTOMATED = {
    "V01": {"ai/test_ai": ["test_route_contract_and_success_from_real_pdf",
                        "test_blocked_inputs_and_partial_candidate_validation"]},
    "V03": {"ai/test_ai": ["test_reject_foreign_versions_jobs_and_stale_consent",
                        "test_http_consent_job_and_private_candidates"]},
    "V04": {"ai/test_ai": ["test_reject_foreign_versions_jobs_and_stale_consent",
                        "test_deletion_after_send_prevents_publication_and_settles_known_charge"]},
    "V05": {"ai/test_ai": ["test_deepseek_adapter_uses_only_bounded_source_context"]},
    "V06": {"ai/test_ai": ["test_concurrent_budget_accepts_at_most_one_reservation"]},
    "V07": {"ai/test_ai": ["test_input_budget_and_beijing_daily_limit",
                        "test_deepseek_adapter_uses_only_bounded_source_context"]},
    "V08": {"reports/test_reports": ["test_fixed_scoring_and_review_fixtures"]},
    "V09": {"reports/test_reports": ["test_fixed_scoring_and_review_fixtures",
                             "test_report_and_suggestion_use_real_events_and_keep_history"]},
    "V10": {"reports/test_reports": ["test_sample_thresholds_and_time_boundaries",
                             "test_report_and_suggestion_use_real_events_and_keep_history"]},
    "V11": {"planning/test_planning": ["test_draft_lifecycle_and_conflicts", "test_reject_keeps_active_plan",
                              "test_failed_commit_rolls_back_previous_plan"]},
    "V12": {"ai/test_ai": ["test_unknown_outcome_retains_budget_and_cannot_resend",
                        "test_worker_lease_recovery_before_and_after_send"]},
}
SEPARATE = {"V02": ("qualityScore", "需要两名评审的真实模型质量评分"),
            "V13": ("load", "需要负载与 Worker 恢复报告"),
            "V14": ("retrieval", "需要 20 条检索结果及 token 计量")}
HTTP_TESTS = {"test_http_consent_job_and_private_candidates", "test_draft_lifecycle_and_conflicts",
              "test_reject_keeps_active_plan"}


def selection(case_ids, offline):
    return {f"tests/{module}.py::{name}" for case_id in case_ids
            for module, names in AUTOMATED.get(case_id, {}).items() for name in names
            if not (offline and name in HTTP_TESTS)}


def replay(tests):
    if not tests:
        return {}, None
    with TemporaryDirectory(prefix="studymate-sm09-tests-") as directory:
        xml = Path(directory) / "junit.xml"
        command = [sys.executable, "-m", "pytest", "-q", "--junitxml", str(xml), *sorted(tests)]
        try:
            process = run(command, cwd=BACKEND, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        except TimeoutExpired:
            return {}, "pytest timed out"
        if not xml.exists():
            return {}, (process.stdout + process.stderr)[-1500:]
        outcomes = {}
        for test in ElementTree.parse(xml).iter("testcase"):
            path = test.attrib["classname"].replace(".", "/")
            test_id = f"{path}.py::{test.attrib['name']}"
            outcomes[test_id] = ("failed" if any(test.find(tag) is not None for tag in ("failure", "error"))
                                 else "skipped" if test.find("skipped") is not None else "passed")
        return outcomes, None if process.returncode == 0 else (process.stdout + process.stderr)[-1500:]


def evidence_status(kind, report):
    if report is None:
        return "pending"
    if kind == "qualityScore":
        decision = report["decision"]
        return decision if decision in {"passed", "failed"} else "partial"
    if kind == "retrieval":
        return "passed" if len(report["queries"]) == 20 and report["status"] == "measured" else "partial"
    return report["decision"]


def policy_status(report):
    if report is None:
        return "partial"
    details = ("reviewedBy", "checkedOn", "serviceTermsUrl", "retentionFinding", "trainingUseFinding")
    if report.get("provider") != "DeepSeek" or any(not report.get(field) for field in details):
        raise ValueError("Provider policy evidence needs a reviewer, date, terms, retention and training findings")
    if type(report.get("approved")) is not bool or type(report.get("applicationLogsExcludePrivatePrompts")) is not bool:
        raise ValueError("Provider policy evidence needs approval and a log review result")
    return "passed" if report["approved"] and report["applicationLogsExcludePrivatePrompts"] else "failed"


def boundary(case_ids, offline, inputs):
    plan = {row["id"]: row for row in read_json(PLAN)["cases"] if row["category"] == "boundary_validation"}
    selected = case_ids or list(plan)
    if len(set(selected)) != len(selected) or set(selected) - set(plan):
        raise ValueError("Boundary case IDs must be distinct and range from V01 to V14")
    linked = {}
    for path in inputs:
        report = read_json(path)
        if report["kind"] in linked:
            raise ValueError(f"Only one evidence file per kind is supported: {report['kind']}")
        linked[report["kind"]] = report
    outcomes, error = replay(selection(selected, offline))
    rows = []
    for case_id in selected:
        row = {"caseId": case_id, "name": plan[case_id]["name"], "expected": plan[case_id]["expected"]}
        if case_id in SEPARATE:
            kind, note = SEPARATE[case_id]
            source = linked.get(kind)
            row.update(status=evidence_status(kind, source), note=note, evidenceRunId=source and source["runId"])
        else:
            required = selection([case_id], False)
            result = {name: outcomes.get(name, "pending") for name in sorted(required)}
            passed = all(status == "passed" for status in result.values())
            row.update(tests=result, status="failed" if "failed" in result.values()
                       else "passed" if passed else "partial" if "passed" in result.values() else "pending")
            if case_id == "V05":
                row["note"] = "供应商条款、资料保留和训练使用说明须由团队核实"
                if passed:
                    row["status"] = policy_status(linked.get("providerPolicyReview"))
        rows.append(row)
    failed = [row["caseId"] for row in rows if row["status"] == "failed"]
    pending = [row["caseId"] for row in rows if row["status"] not in {"passed", "failed"}]
    pending.extend(case_id for case_id in plan if case_id not in selected)
    return {**evidence("boundary"), "offline": offline, "cases": rows, "runnerError": error,
            "failedCases": failed, "pendingCases": pending,
            "decision": "failed" if failed else "pending" if pending else "passed"}
