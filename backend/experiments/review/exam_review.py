"""Compare next due dates offline with python -m experiments.review.exam_review.

Each case begins immediately after a review. The exam day is unavailable.
Days 2–30 leave at least one future study day; the eve is a separate example.
These are calendar opportunities, with no learner outcomes or timetable assumed.
"""
from datetime import date, timedelta
import json

from app.review.schedule import next_review


DAY = timedelta(days=1)
TODAY = date(2026, 12, 29)
BASELINE = (1, 3, 7, 14, 30)  # Frozen BR-13 intervals for both comparison arms.


def compare():
    results = {name: [] for name in ("fixed", "clipToEve", "examAware")}
    for remaining in range(2, 31):
        exam = TODAY + remaining * DAY
        for streak, interval in enumerate(BASELINE):
            fixed = TODAY + interval * DAY
            dates = {
                "fixed": fixed,
                "clipToEve": min(fixed, exam - DAY),
                "examAware": next_review(TODAY, streak, exam).due,
            }
            for name, due in dates.items():
                results[name].append((exam - due).days)

    return {
        name: {
            "cases": len(gaps),
            "beforeExam": sum(gap > 0 for gap in gaps),
            "onOrAfterExam": sum(gap <= 0 for gap in gaps),
            "onEve": gaps.count(1),
            "roomForNextDayRetry": sum(gap >= 2 for gap in gaps),
        }
        for name, gaps in results.items()
    }


def example():
    exam = TODAY + 10 * DAY
    check = next_review(TODAY, 4, exam)
    return {
        "today": TODAY,
        "exam": exam,
        "fixedDue": TODAY + BASELINE[4] * DAY,
        "examCheck": check.exam_check,
        "firstDue": check.due,
        "ifCorrect": next_review(check.due, 4, exam, passed=check.exam_check).due,
        "ifIncorrect": next_review(check.due, 0, exam).due,
        "newMistakeOnEve": next_review(exam - DAY, 0, exam, completed=False).due,
    }


if __name__ == "__main__":
    print(json.dumps({
        "scope": "Synthetic dates only, 2–30 days left × 5 streaks, equal weights",
        "firstDueDates": compare(),
        "fourCorrectExample": example(),
    }, default=date.isoformat, ensure_ascii=False, indent=2))
