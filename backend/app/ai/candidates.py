from collections import Counter
import json
import unicodedata
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .models import JobInput, QuestionType, TYPE_NAMES
from .provider import Prepared, Reply


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: QuestionType
    stem: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(default_factory=list, max_length=10)
    answer_or_points: str | list[str] | bool
    review_topic: str = Field(default="", max_length=80)
    knowledge_point_ids: list[str] = Field(max_length=30)
    source_refs: list[str] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def check_answer(self):
        if not self.stem.strip() or any(not option.strip() or len(option) > 500 for option in self.options):
            raise ValueError("Question and options must contain text")
        if len(set(self.options)) != len(self.options):
            raise ValueError("Options must be unique")
        answer = self.answer_or_points
        if isinstance(answer, str) and (not answer.strip() or len(answer) > 1000):
            raise ValueError("Answer must contain text")
        if isinstance(answer, list) and (not 1 <= len(answer) <= 15
                                         or any(not item.strip() or len(item) > 1000 for item in answer)):
            raise ValueError("Answer points must contain text")
        if self.type == "single":
            valid = isinstance(answer, str) and answer in self.options and len(self.options) >= 2
        elif self.type == "multiple":
            valid = (isinstance(answer, list) and len(set(answer)) == len(answer)
                     and 2 <= len(answer) <= len(self.options) and set(answer) <= set(self.options))
        elif self.type == "true_false":
            valid = isinstance(answer, bool)
        elif self.type == "fill":
            valid = isinstance(answer, (str, list))
        else:
            valid = isinstance(answer, list)
        if not valid:
            raise ValueError("Answer is invalid for its question type")
        return self


class LearningItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=5000)
    source_refs: list[str] = Field(min_length=1, max_length=8)


def normalized(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold()
                   if not c.isspace() and not unicodedata.category(c).startswith("P"))


def validate_reply(request: JobInput, prepared: Prepared, reply: Reply,
                   invocation_id: str) -> tuple[dict | None, str | None]:
    if not reply.complete:
        return None, "incompleteOutput"
    text = reply.content.strip()
    if not text or len(text) > 32_000:
        return None, "invalidOutput"
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return None, "invalidOutput"
    questions = request.purpose == "questionGeneration"
    key = "candidates" if questions else "items"
    if not isinstance(data, dict) or not isinstance(data.get(key), list) or len(data[key]) > 40:
        return None, "invalidOutput"
    if not data[key]:
        return None, "insufficientEvidence"

    allowed_sources = {fragment.ref.fragment_id: fragment.ref for fragment in prepared.fragments}
    requested = request.composition() if questions else {}
    known_points = set(request.knowledge_point_ids)
    used_sources, seen, accepted = {}, set(), []
    counts: Counter = Counter()
    for index, raw in enumerate(data[key]):
        try:
            record = Question.model_validate(raw, strict=True) if questions else LearningItem.model_validate(raw, strict=True)
        except ValidationError:
            continue
        if any(ref not in allowed_sources for ref in record.source_refs):
            continue
        if questions:
            if counts[record.type] >= requested.get(record.type, 0) or not set(record.knowledge_point_ids) <= known_points:
                continue
            content = normalized(record.stem)
        else:
            content = normalized(record.text)
        if not content or content in seen:
            continue
        seen.add(content)
        refs = [allowed_sources[ref].model_dump(by_alias=True) for ref in dict.fromkeys(record.source_refs)]
        used_sources.update((ref["fragmentId"], ref) for ref in refs)
        item = {"id": str(uuid5(UUID(invocation_id), str(index))), "sourceRefs": refs}
        if questions:
            counts[record.type] += 1
            if record.review_topic.strip():
                item["reviewTopic"] = " ".join(record.review_topic.split())
            item.update(type=TYPE_NAMES[record.type], stem=record.stem, options=record.options,
                        answerOrPoints=record.answer_or_points, knowledgePointIds=record.knowledge_point_ids)
        else:
            item["text"] = record.text
        accepted.append(item)
    if not accepted:
        return None, "invalidCandidate"
    partial = len(accepted) != len(data[key]) or (questions and len(accepted) != sum(requested.values()))
    return {"completionKind": "partial" if partial else "complete", "items": accepted,
            "questionVersionIds": [item["id"] for item in accepted] if questions else [],
            "actualComposition": {TYPE_NAMES[k]: v for k, v in counts.items()},
            "sourceRefs": list(used_sources.values())}, None
