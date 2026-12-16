"""Run the AI worker independently of the API process."""
import argparse
import asyncio
from contextlib import asynccontextmanager
import logging
import os
from datetime import datetime, timezone
from time import sleep
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import engine
from .models import AiJob
from .provider import OutcomeUnknown, Provider, RejectedRequest, get_provider
from .service import authorize_send, claim, publish, reconcile, record_failure, record_reply, utc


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


def drain(provider):
    while process_one(engine, provider):
        pass
    with Session(engine) as db:
        expiry = db.scalar(select(func.min(AiJob.leased_until)).where(
            AiJob.status.in_(("running", "validating"))))
    return max(1, (utc(expiry) - now_utc()).total_seconds()) if expiry else None


async def run_embedded(provider, wake):
    # A single Railway process can sleep between submissions without keeping Neon active.
    while True:
        wake.clear()
        try:
            delay = await asyncio.to_thread(drain, provider)
            await asyncio.wait_for(wake.wait(), timeout=delay)
        except asyncio.TimeoutError:
            continue
        except Exception:
            # Never log a prompt, database parameters or provider headers.
            logging.warning("AI worker interrupted, retrying after backoff")
            await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    task = None
    if os.getenv("STUDYMATE_AI_EMBEDDED_WORKER") == "1":
        provider = get_provider()
        if provider:
            wake = asyncio.Event()
            loop = asyncio.get_running_loop()
            app.state.notify_ai = lambda: loop.call_soon_threadsafe(wake.set)
            task = asyncio.create_task(run_embedded(provider, wake))
    try:
        yield
    finally:
        if task:
            del app.state.notify_ai
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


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
