from unittest.mock import Mock

import pytest

from app.ai.provider import OutcomeUnknown, Pricing, RejectedRequest, Reply, YUAN
from .bounded import Budget


def fake():
    service = Mock(model="deepseek-flash", pricing=Pricing(2 * YUAN, 8 * YUAN))
    service.name = "DeepSeek"
    service.generate.return_value = Reply("", 100, 100)
    return service


def test_one_shared_allowance():
    service = fake()
    budget = Budget(service)
    for _ in range(60):
        budget.generate(None, None)
    with pytest.raises(RejectedRequest):
        budget.generate(None, None)
    assert service.generate.call_count == 60 and budget.reserved == 1_440_000
    budget = Budget(service)
    budget.reserved = 2 * YUAN - 1
    with pytest.raises(RejectedRequest):
        budget.generate(None, None)
    assert service.generate.call_count == 60


def test_refuse_unexpected_price_and_abort_on_unknown():
    service = fake()
    service.pricing = Pricing(2 * YUAN, 9 * YUAN)
    with pytest.raises(ValueError):
        Budget(service)
    service = fake()
    service.generate.side_effect = OutcomeUnknown()
    budget = Budget(service)
    with pytest.raises(OutcomeUnknown):
        budget.generate(None, None)
    with pytest.raises(RejectedRequest):
        budget.generate(None, None)
    assert service.generate.call_count == 1 and budget.reserved == 24_000
