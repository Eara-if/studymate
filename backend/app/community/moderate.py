"""Local reviewer command. Database access required; no browser moderation privileges."""
import argparse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import engine
from ..models import Discussion, FeedbackFlag
from .api import moderate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["list", "approve", "reject", "withdraw"])
    parser.add_argument("post_id", nargs="?")
    args = parser.parse_args()
    with Session(engine) as db, db.begin():
        if args.action == "list":
            for item in db.scalars(select(Discussion).where(
                (Discussion.status == "submitted") |
                ((Discussion.status == "published") & Discussion.id.in_(select(FeedbackFlag.post_id)))
            )):
                print(item.id, item.status, repr(item.text))
        elif args.post_id:
            moderate(db, args.post_id, args.action)
        else:
            parser.error("post_id required")


if __name__ == "__main__":
    main()
