"""Personal question annotations. Run as a module for a local read-only public-bank review queue."""
from sqlalchemy import select

from ..models import Course, Event

QUESTION_EVENTS = ("questionChecked", "questionReported", "questionRestored")


def question_states(db, user, course, question_id=None):
    query = select(Event).where(Event.user_id == user, Event.course_id == course,
                                Event.kind.in_(QUESTION_EVENTS))
    if question_id is not None:
        query = query.where(Event.payload["questionVersionId"].as_string() == question_id)
    states = {}
    for event in db.scalars(query.order_by(Event.id)):
        state = states.setdefault(event.payload["questionVersionId"], {})
        if event.kind == "questionChecked":
            state.update(checkedBy=user, checkedAt=event.payload["checkedAt"])
        else:
            state["paused"] = event.kind == "questionReported"
            state["reportAttemptId"] = event.payload["attemptId"] if state["paused"] else None
    return states


def pending_reports(db):
    query = select(Event).join(Course, Course.id == Event.course_id).where(
        Course.owner_id.is_(None), Course.archived.is_(False),
        Event.kind.in_(("questionReported", "questionRestored")))
    pending = {}
    for event in db.scalars(query.order_by(Event.id)):
        version = event.payload["questionVersionId"]
        key = event.user_id, event.course_id, version
        if event.kind == "questionReported":
            pending[key] = {"eventId": event.id, "courseId": event.course_id,
                            "questionVersionId": version, "reason": event.payload["reason"]}
        else:
            pending.pop(key, None)
    return list(pending.values())


if __name__ == "__main__":
    from sqlalchemy.orm import Session
    from ..db import engine

    with Session(engine) as session:
        for report in pending_reports(session):
            print(report)
