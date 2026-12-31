"""Create the initial StudyMate issues using the authenticated GitHub CLI."""

import argparse
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def load_tasks():
    tasks = json.loads((ROOT / "docs/project/tasks.json").read_text(encoding="utf-8"))
    task_file = (ROOT / "docs/project/tasks.md").read_text(encoding="utf-8")
    seen = set()

    for task in tasks:
        task_id = task["id"]
        if not re.fullmatch(r"SM-\d{2}", task_id) or task_id in seen:
            raise ValueError(f"Invalid or duplicate task ID: {task_id}")
        if not all(task[field] for field in (
            "title", "phase", "owner", "reviewers", "paths", "references",
            "steps", "acceptance", "standalone", "integration"
        )):
            raise ValueError(f"{task_id} has incomplete assignment details")
        steps = task["steps"]
        if not isinstance(steps, list) or not all(
            isinstance(step, str) and step.strip() and "\n" not in step for step in steps
        ) or len(set(steps)) != len(steps):
            raise ValueError(f"{task_id} has invalid or duplicate implementation steps")
        expected = [f"## {task_id} {task['title']}", *task["acceptance"]]
        if not all(line in task_file for line in expected):
            raise ValueError(f"{task_id} differs from docs/project/tasks.md")
        seen.add(task_id)

    if not tasks:
        raise ValueError("No tasks found")
    for task in tasks:
        related = set(task["integrationWith"])
        if task["id"] in related or related - seen:
            raise ValueError(f"{task['id']} has invalid integration references")
    return tasks


def gh(*args, body=None):
    result = subprocess.run(
        ["gh", *args], input=body, encoding="utf-8", capture_output=True, check=False
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"gh exited with {result.returncode}")
    return result.stdout


def implementation_checklist(task):
    steps = "\n".join(f"- [ ] {item}" for item in task["steps"])
    return f"## 实施步骤\n\n{steps}"


def collaboration_details(task, links):
    related = [
        f"{task_id} (#{links[task_id]})" if task_id in links else task_id
        for task_id in task["integrationWith"]
    ]
    references = f"\n\n**联调涉及**　{'、'.join(related)}" if related else ""
    return (
        f"**可独立提交**　{task['standalone']}\n\n"
        f"**联调检查**　{task['integration']}{references}"
    )


def issue_body(task, links):
    criteria = "\n".join(f"- [ ] {item}" for item in task["acceptance"])
    return (
        f"**阶段**　{task['phase']}\n\n"
        f"**负责人**　{task['owner']}\n\n"
        f"**评审**　{task['reviewers']}\n\n"
        f"{collaboration_details(task, links)}\n\n"
        f"**工作位置**　{task['paths']}\n\n"
        f"**设计依据**　{task['references']}\n\n"
        f"{implementation_checklist(task)}\n\n"
        f"## 验收\n\n{criteria}\n"
    )


def publish(repo, tasks):
    issues = json.loads(gh(
        "api", "--paginate", "--slurp",
        f"repos/{repo}/issues?state=all&per_page=100",
    ))
    links = {}
    for page in issues:
        for issue in page:
            match = re.match(r"^\[(SM-\d{2})\]", issue["title"])
            if match and "pull_request" not in issue:
                links[match[1]] = issue["number"]

    for task in tasks:
        task_id = task["id"]
        if task_id in links:
            print(f"Skip {task_id} (#{links[task_id]})")
            continue
        url = gh(
            "issue", "create", "--repo", repo, "--title",
            f"[{task_id}] {task['title']}", "--body-file", "-",
            body=issue_body(task, links),
        ).strip()
        links[task_id] = int(url.rsplit("/", 1)[-1])
        print(url)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Validate task data locally")
    mode.add_argument("--repo", metavar="OWNER/REPO", help="Create missing GitHub issues")
    args = parser.parse_args()

    try:
        tasks = load_tasks()
        if args.check:
            print(f"Validated {len(tasks)} tasks")
        else:
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo):
                parser.error("--repo must be OWNER/REPO")
            publish(args.repo, tasks)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
