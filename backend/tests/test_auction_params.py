from dataclasses import replace

import pytest

from backend.indexer.auction_params import RawAuctionParams, decode_params, yearn_expiry
from backend.indexer.versioning import param_schema_for_version


def test_decode_params_scales_1_0_5_starting_and_minimum_prices_from_wad():
    assert param_schema_for_version("1.0.5") == "v1_wad_start_wad_bps"

    decoded = decode_params(
        "v1_wad_start_wad_bps",
        RawAuctionParams(
            minimum_price_raw="50000000000000000000",
            starting_price_raw="100000000000000000000",
            step_decay_rate_raw="25",
            step_duration_raw="60",
            auction_length_raw="86400",
        ),
    )

    assert decoded.starting_price == "100"
    assert decoded.minimum_price == "50"
    assert decoded.step_decay_percent == "0.25"
    assert decoded.step_duration_seconds == 60
    assert decoded.auction_length_seconds == 86400


def test_decode_params_keeps_1_0_4_starting_price_unscaled():
    decoded = decode_params(
        "v1_wad_bps",
        RawAuctionParams(
            minimum_price_raw="50000000000000000000",
            starting_price_raw="100",
            step_decay_rate_raw="25",
            step_duration_raw="60",
            auction_length_raw="86400",
        ),
    )

    assert decoded.starting_price == "100"
    assert decoded.minimum_price == "50"


@pytest.mark.parametrize(("schema", "start"), [("v1_wad_bps", 2), ("v1_wad_start_wad_bps", 2 * 10**18)])
def test_yearn_price_cutoff(schema, start):
    # One whole 6-decimal sell token. The first step lands exactly on the minimum.
    raw = RawAuctionParams(starting_price_raw=str(start), minimum_price_raw=str(10**18),
                           step_decay_rate_raw="5000", step_duration_raw="60", auction_length_raw="120")

    def expiry(params):
        return yearn_expiry(1000, schema, params, available_raw=10**6, from_decimals=6, want_decimals=18)

    assert expiry(raw) == 1120
    assert expiry(replace(raw, auction_length_raw="119")) == 1120
    assert expiry(replace(raw, auction_length_raw="118")) == 1119
    assert expiry(replace(raw, minimum_price_raw=str(3 * 10**18))) == 1000


def test_yearn_expiry_uses_contract_rounding_and_want_units():
    raw = RawAuctionParams(starting_price_raw="3", minimum_price_raw="2", step_decay_rate_raw="5000",
                           step_duration_raw="60", auction_length_raw="86400")
    # A 3-wei price goes to 2 wei on the first step (half up), then 1.
    assert yearn_expiry(0, "v1_wad_start_wad_bps", raw, available_raw=10**18, from_decimals=18, want_decimals=18) == 120
    # With a zero minimum, a USDC price still becomes inactive below one micro-USDC.
    raw = replace(raw, starting_price_raw=str(2 * 10**12), minimum_price_raw="0")
    assert yearn_expiry(0, "v1_wad_start_wad_bps", raw, available_raw=10**18, from_decimals=18, want_decimals=6) == 120
