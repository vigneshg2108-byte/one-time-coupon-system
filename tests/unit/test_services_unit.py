"""Service-level unit tests with mocked repositories/session (no database)."""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.exceptions import (
    ConcurrentRedemptionError,
    CouponAlreadyRedeemedError,
    CouponInactiveError,
    CouponNotFoundError,
    TransactionProcessingError,
    UserNotEligibleError,
    UserNotFoundError,
)
from app.services.coupon_service import CouponService
from app.services.redemption_service import RedemptionService
from app.services.transaction_service import (
    FailingPaymentProcessor,
    TransactionService,
)

pytestmark = pytest.mark.unit


def make_service(*, coupon="ok", user="ok", allowed=True, redeemed=False, processor=None, redemption_error=None):
    session = MagicMock()
    users, coupons, redemptions, txn_repo, red_repo = (MagicMock() for _ in range(5))
    coupons.get_by_code.return_value = {
        "ok": SimpleNamespace(id=1, coupon_code="C1", is_active=True, discount_percentage=Decimal("100")),
        "inactive": SimpleNamespace(id=1, coupon_code="C1", is_active=False, discount_percentage=Decimal("100")),
        "missing": None,
    }[coupon]
    users.get_by_user_id.return_value = {
        "ok": SimpleNamespace(id=7, user_id="u1", is_active=True),
        "inactive": SimpleNamespace(id=7, user_id="u1", is_active=False),
        "missing": None,
    }[user]
    coupons.is_user_allowed.return_value = allowed
    redemptions.exists.return_value = redeemed
    txn_repo.add.side_effect = lambda t: setattr(t, "id", 99) or t
    if redemption_error:
        red_repo.add.side_effect = redemption_error
    else:
        red_repo.add.side_effect = lambda r: r
    service = CouponService(
        session, users, coupons, redemptions,
        TransactionService(txn_repo, processor), RedemptionService(red_repo),
    )
    return service, session


def test_validate_success():
    service, session = make_service()
    r = service.validate("u1", "C1", Decimal("1000"))
    assert (r.original_amount, r.discount, r.final_amount) == (Decimal("1000.00"), Decimal("1000.00"), Decimal("0.00"))
    session.commit.assert_not_called()
    session.add.assert_not_called()


@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"coupon": "missing"}, CouponNotFoundError),
        ({"coupon": "inactive"}, CouponInactiveError),
        ({"user": "missing"}, UserNotFoundError),
        ({"user": "inactive"}, UserNotEligibleError),
        ({"allowed": False}, UserNotEligibleError),
        ({"redeemed": True}, CouponAlreadyRedeemedError),
    ],
)
def test_validate_failures(kwargs, error):
    service, _ = make_service(**kwargs)
    with pytest.raises(error):
        service.validate("u1", "C1", Decimal("10"))


def test_apply_commits_once_on_success():
    service, session = make_service()
    applied = service.apply_coupon("u1", "C1", Decimal("1000"))
    assert applied.transaction.status == "SUCCESS" and applied.transaction.id == 99
    session.commit.assert_called_once()
    session.rollback.assert_not_called()


def test_apply_rolls_back_and_never_commits_when_processing_fails():
    service, session = make_service(processor=FailingPaymentProcessor())
    with pytest.raises(TransactionProcessingError):
        service.apply_coupon("u1", "C1", Decimal("1000"))
    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_apply_translates_duplicate_key_to_already_redeemed():
    dup = IntegrityError("INSERT", {}, Exception(1062, "Duplicate entry"))
    service, session = make_service(redemption_error=dup)
    with pytest.raises(CouponAlreadyRedeemedError):
        service.apply_coupon("u1", "C1", Decimal("10"))
    session.rollback.assert_called_once()
    session.commit.assert_not_called()


def test_apply_translates_deadlock_to_conflict():
    deadlock = OperationalError("INSERT", {}, Exception(1213, "Deadlock found"))
    service, session = make_service(redemption_error=deadlock)
    with pytest.raises(ConcurrentRedemptionError):
        service.apply_coupon("u1", "C1", Decimal("10"))
    session.rollback.assert_called_once()


def test_apply_other_integrity_errors_become_500():
    fk = IntegrityError("INSERT", {}, Exception(1452, "FK fails"))
    service, session = make_service(redemption_error=fk)
    with pytest.raises(TransactionProcessingError):
        service.apply_coupon("u1", "C1", Decimal("10"))
    session.rollback.assert_called_once()


def test_apply_validation_failure_commits_nothing():
    service, session = make_service(redeemed=True)
    with pytest.raises(CouponAlreadyRedeemedError):
        service.apply_coupon("u1", "C1", Decimal("10"))
    session.commit.assert_not_called()
    session.rollback.assert_called_once()
