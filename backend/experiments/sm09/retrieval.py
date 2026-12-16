"""Measure production retrieval against hand-labelled synthetic pages."""
from statistics import mean

from sqlalchemy.orm import Session

from app.ai.provider import prepare
from app.ai.sources import load_sources

from .lab import OWNER, evidence, fixtures, job_input, laboratory


def retrieval(tokenizer_path=None):
    tokenizer = None
    if tokenizer_path:
        try:
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ValueError("使用 --tokenizer-json 需要在评测环境安装 tokenizers") from exc
        tokenizer = Tokenizer.from_file(str(tokenizer_path))

    data = fixtures()
    rows = []
    with laboratory(data) as engine, Session(engine) as db:
        for query in data["retrieval"]:
            request = job_input({"id": query["id"], "materials": [query["material"]], "terms": [query["query"]]})
            sources = load_sources(db, OWNER, request)
            prepared = prepare(request, sources)
            top6 = [item.ref.location for item in sources.fragments[:6]]
            sent = [item.ref.location for item in prepared.fragments]
            expected = {f"page:{page}" for page in query["expectedPages"]}
            recall = len(expected.intersection(top6)) / len(expected)
            contents = [message["content"] for message in prepared.messages]
            # Uses the same bytes-plus-framing estimate as the runtime admission decision.
            estimate = sum(len(text.encode("utf-8")) for text in contents) + 256
            exact_text_tokens = (sum(len(tokenizer.encode(text, add_special_tokens=False).ids) for text in contents)
                                 if tokenizer else None)
            rows.append({"caseId": query["id"], "query": query["query"], "materialVersionId": query["material"],
                         "expectedLocations": sorted(expected), "top6": top6, "sentLocations": sent,
                         "recallAt6": recall, "promptTokenUpperEstimate": estimate,
                         "messageTextTokens": exact_text_tokens})
    return {**evidence("retrieval", data), "queries": rows, "meanRecallAt6": mean(row["recallAt6"] for row in rows),
            "tokenMethod": "localTokenizerMessageText" if tokenizer else "utf8BytesPlusFramingEstimate",
            "status": "measured" if tokenizer else "estimatedTokens"}
