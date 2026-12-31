"""Inspect sourced prerequisite drafts and exercise review and traversal boundaries."""
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class Edge:
    topic: str
    requires: str
    source: str
    status: str = "draft"


def validate_edges(topics: dict[str, str], edges: list[Edge]) -> None:
    graph = defaultdict(set)
    for edge in edges:
        if (edge.topic not in topics or edge.requires not in topics
                or topics[edge.topic] != topics[edge.requires]):
            raise ValueError("Invalid cross-course or unknown edge")
        if not edge.source.strip() or edge.status not in {"draft", "reviewed", "rejected"}:
            raise ValueError("Prerequisite source and review status are required")
        if edge.status != "rejected":
            graph[edge.topic].add(edge.requires)

    visiting = set()
    checked = set()

    def visit(topic: str) -> None:
        if topic in visiting:
            raise ValueError("Cyclic prerequisite")
        if topic not in checked:
            visiting.add(topic)
            for requires in graph[topic]:
                visit(requires)
            visiting.remove(topic)
            checked.add(topic)

    for topic in topics:
        visit(topic)


def follow_prerequisites(topics: dict[str, str], edges: list[Edge], target: str) -> list[str]:
    validate_edges(topics, edges)
    if target not in topics:
        raise ValueError("Unknown target topic")
    graph = defaultdict(set)
    for edge in edges:
        if edge.status == "reviewed":
            graph[edge.topic].add(edge.requires)
    direct = graph[target]
    return sorted(direct | {second for first in direct for second in graph[first]})


def _fixture() -> tuple[dict[str, str], list[Edge], dict[str, str]]:
    with Path(__file__).with_name("prerequisites.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    topics = {row["topic"]: row["course"] for row in rows}
    if len(topics) != len(rows):
        raise ValueError("Duplicate topic labels in experiment fixture")
    scopes = {row["course"]: row["kind"] for row in rows}
    edges = [
        Edge(row["topic"], prerequisite, row["syntheticLessonCriterion"], row["reviewStatus"])
        for row in rows if row["requires"] for prerequisite in row["requires"].split("|")
    ]
    return topics, edges, scopes


def graph_checks() -> dict:
    topics, edges, scopes = _fixture()
    validate_edges(topics, edges)
    if Counter(scopes.values()) != {"preset": 1, "personal": 1}:
        raise AssertionError("Expected one preset and one personal course")
    topic_counts = Counter(topics.values())
    if any(count != 20 for count in topic_counts.values()):
        raise AssertionError("Expected 20 topics per course")

    reviewed = [replace(edge, status="reviewed") for edge in edges]
    if follow_prerequisites(topics, edges, "商集"):
        raise AssertionError("Drafts must remain unavailable")
    if follow_prerequisites(topics, reviewed, "商集") != sorted(["等价关系", "关系性质"]):
        raise AssertionError("Expected exactly two levels of reviewed prerequisites")
    for edge in (Edge("命题", "等值式", "cycle"), Edge("命题", "变量", "cross-course")):
        try:
            validate_edges(topics, edges + [edge])
        except ValueError:
            continue
        raise AssertionError(f"Accepted invalid edge {edge}")

    return {"courses": {scopes[course]: count for course, count in topic_counts.items()},
            "draftEdges": sum(edge.status == "draft" for edge in edges),
            "reviewedEdges": sum(edge.status == "reviewed" for edge in edges),
            "maximumDepth": 2, "rejected": ["cycle", "cross-course"]}
