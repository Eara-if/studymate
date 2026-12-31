"""One explicitly requested experiment. No production data or user-supplied prompts."""
import json
import os
from threading import Lock

from app.ai.provider import INPUT_LIMIT, OUTPUT_LIMIT, RejectedRequest, YUAN

from .lab import provider
from .load import load
from .quality import quality, review_template


class Budget:
    def __init__(self, delegate):
        self.delegate = delegate
        self.name, self.model, self.pricing = delegate.name, delegate.model, delegate.pricing
        if (self.name != "DeepSeek" or self.model != "deepseek-flash"
                or self.pricing.input_rate != 2 * YUAN or self.pricing.output_rate != 8 * YUAN):
            raise ValueError("请先复核 Flash 模型及高峰费率，未发起调用。")
        self.ceiling = self.pricing.cost(INPUT_LIMIT, OUTPUT_LIMIT)
        self.calls = self.reserved = 0
        self.lock = Lock()
        self.stopped = False

    def generate(self, request, prepared):
        with self.lock:
            if self.stopped or self.calls >= 60 or self.reserved + self.ceiling > 2 * YUAN:
                raise RejectedRequest()
            self.calls += 1
            self.reserved += self.ceiling
            try:
                result = self.delegate.generate(request, prepared)
            except Exception:
                # Never retry a request whose outcome or billing is unclear.
                self.stopped = True
                raise
            if result.input_tokens > INPUT_LIMIT or result.output_tokens > OUTPUT_LIMIT:
                self.stopped = True
            return result


def run_batch(directory):
    if os.getenv("STUDYMATE_AI_EMBEDDED_WORKER") != "0" or "STUDYMATE_AI_TRIAL_USERNAME" in os.environ:
        raise ValueError("请使用独立的实验进程，关闭内嵌 Worker，保留线上试用限制。")
    adapter = Budget(provider("deepseek"))
    directory.mkdir(mode=0o700, exist_ok=False)

    def save(name, data):
        (directory / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        report = quality("deepseek", adapter=adapter)
        save("quality.json", report)
        for reviewer in ("A", "B"):
            save(f"review-{reviewer}.json", review_template(report, reviewer))
        if not adapter.stopped:
            save("load.json", load("deepseek", "asgi", 10, adapter=adapter))
    finally:
        summary = {"callsAttempted": adapter.calls, "reservedCNY": adapter.reserved / YUAN,
                   "stopped": adapter.stopped}
        save("budget.json", summary)
    return summary
