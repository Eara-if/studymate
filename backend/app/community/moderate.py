"""Operator fallback for moderation and reviewer assignment. Requires database access."""
import argparse
import os
from sqlalchemy import select
from sqlalchemy.orm import Session

def main():
    raw = os.getenv("DATABASE_URL", "")
    if raw.startswith(("postgres://", "postgresql://")):
        from ..launch import database_url
        os.environ["DATABASE_URL"] = database_url(raw)
    from ..db import engine
    from ..models import Account, CommunityReviewer
    from .api import moderate, review_query

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["list", "approve", "reject", "withdraw", "grant", "revoke"])
    parser.add_argument("target", nargs="?", help="username for grant/revoke, otherwise post ID")
    args = parser.parse_args()
    with Session(engine) as db, db.begin():
        if args.action == "list":
            for item in db.scalars(review_query()):
                print(item.id, item.status, repr(item.title), repr(item.text))
        elif not args.target:
            parser.error("target required")
        elif args.action in ("grant", "revoke"):
            uid = db.scalar(select(Account.user_id).where(Account.username == args.target.lower()))
            if not uid:
                parser.error("No such registered account")
            if args.action == "grant":
                db.merge(CommunityReviewer(user_id=uid))
            elif reviewer := db.get(CommunityReviewer, uid):
                db.delete(reviewer)
        else:
            moderate(db, args.target, args.action)


if __name__ == "__main__":
    main()
