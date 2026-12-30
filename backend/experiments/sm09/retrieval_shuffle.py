"""Repeat P05-A retrieval after deterministic page-order shuffles.

The experiment isolates ranking from document content. Each of the 20 labelled
queries is evaluated against its material after a fresh page permutation. A
stable sort makes tied scores depend on the permutation, which exposes how much
the original page order contributes to Recall@6.
"""
from __future__ import annotations

import json
import re
import statistics
from pathlib import Path
from random import Random


ROUNDS = 200
SEED = 20261225


def query_terms(query: str) -> list[str]:
    terms: list[str] = []
    for word in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9_]+", query.casefold()):
        if "\u4e00" <= word[0] <= "\u9fff":
            terms.extend(word[i : i + 2] for i in range(len(word) - 1))
        elif len(word) >= 2:
            terms.append(word)
    return terms


def rank_pages(pages: list[str], query: str, strategy: str, rng: Random) -> list[int]:
    order = list(range(len(pages)))
    rng.shuffle(order)
    terms = query_terms(query)
    ranked = []
    for index in order:
        text = pages[index].casefold()
        if strategy == "keyword":
            score = sum(term in text for term in terms)
        elif strategy == "tiered":
            unique = set(terms)
            score = (sum(term in text for term in unique), sum(term in text for term in terms))
        else:
            raise ValueError(strategy)
        ranked.append((score, index))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [index for score, index in ranked[:6] if score != 0]


def run(fixtures_path: Path) -> dict:
    data = json.loads(fixtures_path.read_text(encoding="utf-8"))
    results = {strategy: [] for strategy in ("keyword", "tiered")}
    for round_index in range(ROUNDS):
        rng = Random(SEED + round_index)
        for strategy in results:
            hits = 0
            for query in data["retrieval"]:
                pages = data["materials"][query["material"]]["pages"]
                top = {index + 1 for index in rank_pages(pages, query["query"], strategy, rng)}
                hits += int(set(query["expectedPages"]).issubset(top))
            results[strategy].append(hits / len(data["retrieval"]))

    summary = {}
    for strategy, values in results.items():
        summary[strategy] = {
            "rounds": ROUNDS,
            "meanRecallAt6": round(statistics.mean(values), 4),
            "minRecallAt6": round(min(values), 4),
            "maxRecallAt6": round(max(values), 4),
            "sampleCountPerRound": len(data["retrieval"]),
        }
    return {
        "experiment": "P05-A page-order shuffle",
        "fixtureVersion": data["version"],
        "seed": SEED,
        "rounds": ROUNDS,
        "queriesPerRound": len(data["retrieval"]),
        "metric": "Recall@6 against manually labelled expected pages",
        "strategies": summary,
        "limitation": "Synthetic pages and stable tie-breaking isolate page-order sensitivity. This does not measure model answer quality or real-course generalisation.",
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).with_name("fixtures.json"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(run(args.fixtures), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.out)
