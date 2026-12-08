"""Validation helpers for operator-assisted ambiguous-buy recovery."""
import math
from datetime import timezone
from typing import Any, Mapping

MAX_SUBMISSION_TIME_DRIFT_SECONDS = 120


def validate_recovered_contract(order: Any, contract: Mapping[str, Any], contract_id: int) -> None:
    """Raise ValueError unless Deriv details match the unresolved order.

    The operator supplies the Deriv contract ID after inspecting account history;
    these checks make sure that ID belongs to the expected trade shape and time.
    """
    try:
        actual_id = int(contract.get("contract_id"))
        actual_stake = float(contract.get("buy_price"))
        contract_started = float(contract.get("date_start"))
    except (TypeError, ValueError):
        raise ValueError("Deriv returned incomplete contract identity details") from None

    symbol = contract.get("underlying") or contract.get("underlying_symbol")
    if actual_id != int(contract_id):
        raise ValueError("The contract ID returned by Deriv did not match")
    if symbol != order.symbol or contract.get("contract_type") != order.contract_type:
        raise ValueError("The Deriv contract symbol or direction does not match this order")
    if not math.isfinite(actual_stake) or actual_stake <= 0:
        raise ValueError("Deriv returned an invalid buy price")
    if abs(actual_stake - float(order.stake)) > max(0.01, float(order.stake) * 0.01):
        raise ValueError("The Deriv contract stake does not match this order")
    if not math.isfinite(contract_started):
        raise ValueError("Deriv returned an invalid contract start time")

    submitted_at = order.submitted_at
    if submitted_at:
        if submitted_at.tzinfo is None:
            submitted_at = submitted_at.replace(tzinfo=timezone.utc)
        if abs(contract_started - submitted_at.timestamp()) > MAX_SUBMISSION_TIME_DRIFT_SECONDS:
            raise ValueError("The Deriv contract start time does not match this order submission")
