"""Run the AI worker independently of the API process."""
import argparse
from datetime import datetime, timezone
from time import sleep
from typing import Callable

from sqlalchemy.orm import Session

from ..db import engine
from .provider import OutcomeUnknown, Provider, RejectedRequest, get_provider
from .service import authorize_send, claim, publish, reconcile, record_failure, record_reply


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def process_one(bind, provider: Provider | None, clock: Callable[[], datetime] = now_utc) -> bool:
    with Session(bind) as db:
        lease = claim(db, clock())
        if lease is None:
            return False
        if lease.validating:
            publish(db, lease, clock())
            return True
        invocation = authorize_send(db, lease, provider, clock())
        if invocation is None:
            return True
    try:
        reply = provider.generate(invocation.request, invocation.prepared)
    except (OutcomeUnknown, RejectedRequest) as exc:
        with Session(bind) as db:
            record_failure(db, lease, clock(), rejected=isinstance(exc, RejectedRequest))
        return True
    with Session(bind) as db:
        if record_reply(db, lease, invocation, reply, provider, clock()):
            publish(db, lease, clock())
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Process one available job and exit")
    parser.add_argument("--reconcile", metavar="JOB_ID", help="Record a verified historical charge")
    parser.add_argument("--charged-micros", type=int, help="Verified charge in millionths of CNY")
    args = parser.parse_args()
    if args.reconcile:
        if args.charged_micros is None or not 0 <= args.charged_micros <= 1_000_000_000:
            parser.error("--reconcile requires a non-negative verified --charged-micros amount")
        with Session(engine) as db:
            try:
                reconcile(db, args.reconcile, args.charged_micros)
            except ValueError as exc:
                parser.error(str(exc))
        return
    if args.charged_micros is not None:
        parser.error("--charged-micros requires --reconcile")
    provider = get_provider()
    if args.once:
        process_one(engine, provider)
        return
    try:
        while True:
            if not process_one(engine, provider):
                sleep(0.5)
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()
