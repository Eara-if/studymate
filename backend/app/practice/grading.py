from decimal import Decimal, DecimalException

from fastapi import HTTPException

from ..models import QuestionVersion


VERIFIED = {"verified", "teamVerified", "selfVerified"}


def grade_question(question: QuestionVersion, answer: str | list[str] | None, skipped: bool):
    """Return the grade category and exact integer units for storage."""
    if skipped:
        return "skipped", None, None
    if question.kind == "short":
        return "selfAssessment", None, None

    category = "verified" if question.verification in VERIFIED else "reference"
    expected = question.answer
    if question.kind == "fill":
        answers = answer if isinstance(answer, list) else [answer]
        slots = expected if isinstance(expected, list) else [expected]
        if not slots or len(answers) != len(slots):
            raise HTTPException(422, "Provide one answer per blank")
        return category, sum(_matches_blank(value, slot) for value, slot in zip(answers, slots)), len(slots)

    if isinstance(expected, list) != isinstance(answer, list):
        raise HTTPException(422, "Answer shape does not match question")
    if question.kind == "multiple" and isinstance(answer, list):
        correct = sorted(answer) == sorted(expected)
    else:
        correct = answer == expected
    return category, int(correct), 1


def _matches_blank(answer: str, expected: str | dict) -> bool:
    answer = answer.strip()
    if not answer:
        return False
    if isinstance(expected, str):
        return answer == expected
    if answer in expected.get("accepted", ()):
        return True
    if "value" not in expected:
        return False
    try:
        numeric = answer.replace("−", "-").replace("－", "-")
        value, target = Decimal(numeric), Decimal(expected["value"])
        tolerance = Decimal(expected.get("tolerance", "0"))
        if not all(number.is_finite() for number in (value, target, tolerance)):
            return False
        return abs(value - target) <= tolerance
    except DecimalException:
        return False
