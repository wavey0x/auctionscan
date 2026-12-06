from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext


WAD = 10**18
RAY = 10**27
FIXED_DECAY_FACTOR = Decimal("0.988514020352896135356867505")


@dataclass(frozen=True)
class RawAuctionParams:
    receiver: str | None = None
    minimum_price_raw: str | None = None
    starting_price_raw: str | None = None
    step_decay_rate_raw: str | None = None
    step_duration_raw: str | None = None
    auction_length_raw: str | None = None


@dataclass(frozen=True)
class DecodedAuctionParams:
    starting_price: str | None
    minimum_price: str | None
    step_decay_percent: str | None
    step_duration_seconds: int | None
    auction_length_seconds: int | None
    # Lot total the price decays to and then holds until the window ends.
    floor_price: str | None = None


def _decimal_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _raw_decimal(value: str | int | None) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _scaled_decimal(value: str | int | None, decimals: int) -> str | None:
    raw_decimal = _raw_decimal(value)
    if raw_decimal is None:
        return None
    with localcontext() as context:
        context.prec = 80
        return _decimal_text(raw_decimal / (Decimal(10) ** decimals))


def _seconds_int(value: str | int | None) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _fixed_decay_percent_text() -> str:
    with localcontext() as context:
        context.prec = 80
        value = (Decimal("1") - FIXED_DECAY_FACTOR) * Decimal("100")
    return _decimal_text(value) or "0"


def _geometric_decay_percent(start_total: Decimal | None, floor_total: Decimal | None,
                             step_seconds: int | None, length_seconds: int | None) -> str | None:
    """Per-step drop of a curve that falls from start to floor in its last active step.

    The window excludes its end, so its last active second is length - 1 and
    the curve has (length - 1) // step decay steps.
    """
    if not start_total or not floor_total or not step_seconds or not length_seconds:
        return None
    steps = (length_seconds - 1) // step_seconds
    if start_total <= 0 or floor_total <= 0 or floor_total > start_total or steps <= 0:
        return None
    with localcontext() as context:
        context.prec = 80
        ratio = ((floor_total / start_total).ln() / Decimal(steps)).exp()
        return _decimal_text((Decimal(1) - ratio) * Decimal(100))


def _rmul(x: int, y: int) -> int:
    return (x * y + RAY // 2) // RAY


def _rpow(base: int, steps: int) -> int:
    # Match Maths.rpow's order of multiplication and rounding at every step.
    factor = RAY
    while steps:
        if steps % 2:
            factor = _rmul(factor, base)
        base = _rmul(base, base)
        steps //= 2
    return factor


def yearn_expiry(
    kicked_at: int, param_schema: str | None, raw: RawAuctionParams, *,
    available_raw: int, from_decimals: int | None, want_decimals: int | None,
) -> int | None:
    """First inactive second given the settings and inventory at kick."""
    length = _seconds_int(raw.auction_length_raw)
    if length is None:
        return None
    # Yearn still trades at kicked_at + length.
    timeout = kicked_at + length + 1
    if param_schema not in {"v1_wad_bps", "v1_wad_start_wad_bps"}:
        return timeout
    if available_raw == 0:
        return kicked_at
    step = _seconds_int(raw.step_duration_raw)
    if (not step or raw.step_decay_rate_raw is None or raw.starting_price_raw is None
            or raw.minimum_price_raw is None or from_decimals is None or want_decimals is None):
        return timeout

    lot = available_raw * 10**(18 - from_decimals)
    start = int(raw.starting_price_raw)
    if param_schema == "v1_wad_bps":
        start *= WAD
    initial_price = (start * WAD + lot // 2) // lot
    # isActive requires price() to remain positive after conversion to want units.
    minimum = max(int(raw.minimum_price_raw), 10**(18 - want_decimals))
    multiplier = RAY - int(raw.step_decay_rate_raw) * 10**23
    steps = range(length // step + 1)
    first_inactive = bisect_left(steps, True, key=lambda n: _rmul(initial_price, _rpow(multiplier, n)) < minimum)
    return min(timeout, kicked_at + first_inactive * step)


def decode_params(
    param_schema: str | None, raw: RawAuctionParams, *, want_decimals: int | None = None,
) -> DecodedAuctionParams:
    if param_schema == "curve_lot_bounds":
        # Totals are raw want units for the whole lot; the decay is implied by
        # the span between them, not configured.
        step_seconds = _seconds_int(raw.step_duration_raw)
        length_seconds = _seconds_int(raw.auction_length_raw)
        return DecodedAuctionParams(
            starting_price=_scaled_decimal(raw.starting_price_raw, want_decimals) if want_decimals is not None else None,
            minimum_price=None,
            step_decay_percent=_geometric_decay_percent(
                _raw_decimal(raw.starting_price_raw), _raw_decimal(raw.minimum_price_raw), step_seconds, length_seconds,
            ),
            step_duration_seconds=step_seconds,
            auction_length_seconds=length_seconds,
            floor_price=_scaled_decimal(raw.minimum_price_raw, want_decimals) if want_decimals is not None else None,
        )
    if param_schema == "v1_fixed_decay":
        return DecodedAuctionParams(
            starting_price=_scaled_decimal(raw.starting_price_raw, 0),
            minimum_price=None,
            step_decay_percent=_fixed_decay_percent_text(),
            step_duration_seconds=None,
            auction_length_seconds=_seconds_int(raw.auction_length_raw),
        )
    if param_schema == "v1_bps_decay":
        step_decay_raw = _raw_decimal(raw.step_decay_rate_raw)
        step_decay_percent = None
        if step_decay_raw is not None:
            with localcontext() as context:
                context.prec = 80
                step_decay_percent = _decimal_text(step_decay_raw / Decimal("100"))
        return DecodedAuctionParams(
            starting_price=_scaled_decimal(raw.starting_price_raw, 0),
            # 1.0.3/1.0.3cc expose no minimumPrice getter, so this is always absent.
            minimum_price=None,
            step_decay_percent=step_decay_percent,
            step_duration_seconds=_seconds_int(raw.step_duration_raw),
            auction_length_seconds=_seconds_int(raw.auction_length_raw),
        )
    if param_schema == "v1_wad_bps":
        step_decay_raw = _raw_decimal(raw.step_decay_rate_raw)
        step_decay_percent = None
        if step_decay_raw is not None:
            with localcontext() as context:
                context.prec = 80
                step_decay_percent = _decimal_text(step_decay_raw / Decimal("100"))
        return DecodedAuctionParams(
            starting_price=_scaled_decimal(raw.starting_price_raw, 0),
            minimum_price=_scaled_decimal(raw.minimum_price_raw, 18),
            step_decay_percent=step_decay_percent,
            step_duration_seconds=_seconds_int(raw.step_duration_raw),
            auction_length_seconds=_seconds_int(raw.auction_length_raw),
        )
    if param_schema == "v1_wad_start_wad_bps":
        step_decay_raw = _raw_decimal(raw.step_decay_rate_raw)
        step_decay_percent = None
        if step_decay_raw is not None:
            with localcontext() as context:
                context.prec = 80
                step_decay_percent = _decimal_text(step_decay_raw / Decimal("100"))
        return DecodedAuctionParams(
            starting_price=_scaled_decimal(raw.starting_price_raw, 18),
            minimum_price=_scaled_decimal(raw.minimum_price_raw, 18),
            step_decay_percent=step_decay_percent,
            step_duration_seconds=_seconds_int(raw.step_duration_raw),
            auction_length_seconds=_seconds_int(raw.auction_length_raw),
        )
    return DecodedAuctionParams(
        starting_price=None,
        minimum_price=None,
        step_decay_percent=None,
        step_duration_seconds=_seconds_int(raw.step_duration_raw),
        auction_length_seconds=_seconds_int(raw.auction_length_raw),
    )
