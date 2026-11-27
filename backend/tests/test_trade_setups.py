import pytest

from app.analysis.trade_setups import generate_trade_setup


def make_analysis(bias="bullish", alignment="fully_aligned", direction="bullish"):
    return {
        "higher_timeframe_bias": bias,
        "alignment": alignment,
        "timeframe_analyses": {
            "15M": {
                "events": [
                    {
                        "type": "BOS",
                        "direction": direction,
                        "timestamp": "2026-01-01T10:00:00+00:00",
                        "price": 100.5,
                    }
                ]
            }
        },
    }


def make_zones(bullish=True):
    if bullish:
        return {
            "zones": [
                {
                    "type": "support",
                    "lower_bound": 99.0,
                    "upper_bound": 100.0,
                    "midpoint": 99.5,
                    "status": "active",
                },
                {
                    "type": "resistance",
                    "lower_bound": 104.0,
                    "upper_bound": 105.0,
                    "midpoint": 104.5,
                    "status": "active",
                },
            ]
        }

    return {
        "zones": [
            {
                "type": "support",
                "lower_bound": 95.0,
                "upper_bound": 96.0,
                "midpoint": 95.5,
                "status": "active",
            },
            {
                "type": "resistance",
                "lower_bound": 100.0,
                "upper_bound": 101.0,
                "midpoint": 100.5,
                "status": "active",
            },
        ]
    }


def test_generates_valid_buy_setup():
    result = generate_trade_setup(
        make_analysis(),
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is True
    assert result["status"] == "candidate"

    setup = result["setup"]

    assert setup["direction"] == "BUY"
    assert setup["stop_loss"] < setup["entry_zone"]["lower_bound"]
    assert setup["take_profit"] > setup["entry_zone"]["upper_bound"]
    assert setup["risk_reward_ratio"] >= 2.0


def test_generates_valid_sell_setup():
    result = generate_trade_setup(
        make_analysis(
            bias="bearish",
            direction="bearish",
        ),
        make_zones(bullish=False),
        current_price=99.9,
    )

    assert result["setup_found"] is True

    setup = result["setup"]

    assert setup["direction"] == "SELL"
    assert setup["stop_loss"] > setup["entry_zone"]["upper_bound"]
    assert setup["take_profit"] < setup["entry_zone"]["lower_bound"]
    assert setup["risk_reward_ratio"] >= 2.0


def test_rejects_undetermined_higher_timeframe_bias():
    result = generate_trade_setup(
        make_analysis(bias="undetermined"),
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is False


def test_rejects_conflicting_timeframe_alignment():
    result = generate_trade_setup(
        make_analysis(alignment="conflicting"),
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is False


def test_rejects_opposing_structural_event():
    result = generate_trade_setup(
        make_analysis(direction="bearish"),
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is False


def test_rejects_when_entry_zone_is_too_far():
    result = generate_trade_setup(
        make_analysis(),
        make_zones(),
        current_price=102.0,
    )

    assert result["setup_found"] is False


def test_rejects_when_no_target_zone_exists():
    result = generate_trade_setup(
        make_analysis(),
        {
            "zones": [
                {
                    "type": "support",
                    "lower_bound": 99.0,
                    "upper_bound": 100.0,
                    "midpoint": 99.5,
                    "status": "active",
                }
            ]
        },
        current_price=100.2,
    )

    assert result["setup_found"] is False


def test_ignores_broken_entry_zones():
    zones = make_zones()
    zones["zones"][0]["status"] = "broken"

    result = generate_trade_setup(
        make_analysis(),
        zones,
        current_price=100.2,
    )

    assert result["setup_found"] is False


def test_rejects_invalid_current_price():
    with pytest.raises(ValueError):
        generate_trade_setup(
            make_analysis(),
            make_zones(),
            current_price=-10,
        )


def test_rejects_invalid_minimum_risk_reward():
    with pytest.raises(ValueError):
        generate_trade_setup(
            make_analysis(),
            make_zones(),
            current_price=100.2,
            min_risk_reward=0,
        )


def test_rejects_invalid_zone_proximity():
    with pytest.raises(ValueError):
        generate_trade_setup(
            make_analysis(),
            make_zones(),
            current_price=100.2,
            zone_proximity_pct=1,
        )


def test_rejects_setup_below_minimum_risk_reward():
    result = generate_trade_setup(
        make_analysis(),
        make_zones(),
        current_price=100.2,
        min_risk_reward=100,
    )

    assert result["setup_found"] is False
    assert "risk/reward ratio" in result["reason"].lower()

def test_liquidity_sweep_after_bos_does_not_hide_structural_confirmation():
    analysis = make_analysis()

    analysis["timeframe_analyses"]["15M"]["events"].append({
        "type": "liquidity_sweep",
        "direction": "below_low",
        "timestamp": "2026-01-01T10:15:00+00:00",
        "price": 99.0,
    })

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is True
    assert result["setup"]["confirmation_event"]["type"] == "BOS"


def test_rejects_setup_when_only_liquidity_sweeps_exist():
    analysis = make_analysis()

    analysis["timeframe_analyses"]["15M"]["events"] = [
        {
            "type": "liquidity_sweep",
            "direction": "below_low",
            "timestamp": "2026-01-01T10:15:00+00:00",
            "price": 99.0,
        }
    ]

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is False
    assert "structural event" in result["reason"].lower()

def test_includes_matching_internal_and_major_poi_confluence():
    analysis = make_analysis()

    analysis["internal_points_of_interest"] = {
        "1H": [
            {
                "direction": "bullish",
                "status": "fresh",
                "zone_low": 99.2,
                "zone_high": 99.8,
                "origin_timestamp": "2026-01-01T09:00:00+00:00",
                "confirmed_at_timestamp": "2026-01-01T10:00:00+00:00",
                "confirmation_event": "BOS",
            }
        ]
    }

    analysis["major_points_of_interest"] = {
        "4H": [
            {
                "direction": "bullish",
                "status": "mitigated",
                "zone_low": 99.0,
                "zone_high": 99.9,
                "origin_timestamp": "2026-01-01T06:00:00+00:00",
                "confirmed_at_timestamp": "2026-01-01T08:00:00+00:00",
                "confirmation_event": "CHOCH",
            }
        ]
    }

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is True

    confluence = result["setup"]["poi_confluence"]

    assert confluence["has_internal_overlap"] is True
    assert confluence["has_major_overlap"] is True

    assert confluence["internal"][0]["timeframe"] == "1H"
    assert confluence["internal"][0]["status"] == "fresh"

    assert confluence["major"][0]["timeframe"] == "4H"
    assert confluence["major"][0]["status"] == "mitigated"


def test_excludes_invalidated_and_opposite_direction_pois():
    analysis = make_analysis()

    analysis["internal_points_of_interest"] = {
        "1H": [
            {
                "direction": "bullish",
                "status": "invalidated",
                "zone_low": 99.2,
                "zone_high": 99.8,
            },
            {
                "direction": "bearish",
                "status": "fresh",
                "zone_low": 99.2,
                "zone_high": 99.8,
            },
        ]
    }

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is True

    confluence = result["setup"]["poi_confluence"]

    assert confluence["internal"] == []
    assert confluence["has_internal_overlap"] is False


def test_setup_remains_valid_when_no_poi_overlaps_entry_zone():
    result = generate_trade_setup(
        make_analysis(),
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is True

    confluence = result["setup"]["poi_confluence"]

    assert confluence["internal"] == []
    assert confluence["major"] == []
    assert confluence["has_internal_overlap"] is False
    assert confluence["has_major_overlap"] is False




def make_order_block(
    direction="bullish",
    status="fresh",
    zone_low=99.2,
    zone_high=99.8,
):
    return {
        "direction": direction,
        "status": status,
        "zone_low": zone_low,
        "zone_high": zone_high,
        "origin_timestamp": "2026-01-01T09:00:00+00:00",
        "confirmation_timestamp": "2026-01-01T10:00:00+00:00",
        "retest_count": 0,
        "age_candles": 5,
        "displacement_strength": 1.5,
    }


def test_includes_matching_fresh_order_block_confluence():
    analysis = make_analysis()
    analysis["order_block_analyses"] = {
        "1H": [make_order_block()]
    }

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is True

    confluence = result["setup"]["order_block_confluence"]

    assert confluence["has_overlap"] is True
    assert len(confluence["blocks"]) == 1
    assert confluence["blocks"][0]["timeframe"] == "1H"
    assert confluence["blocks"][0]["direction"] == "bullish"
    assert confluence["blocks"][0]["status"] == "fresh"
    assert confluence["blocks"][0]["displacement_strength"] == 1.5


def test_includes_matching_mitigated_order_block():
    analysis = make_analysis()
    analysis["order_block_analyses"] = {
        "4H": [make_order_block(status="mitigated")]
    }

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is True

    blocks = result["setup"]["order_block_confluence"]["blocks"]

    assert len(blocks) == 1
    assert blocks[0]["status"] == "mitigated"
    assert blocks[0]["timeframe"] == "4H"


def test_excludes_invalidated_order_blocks():
    analysis = make_analysis()
    analysis["order_block_analyses"] = {
        "1H": [make_order_block(status="invalidated")]
    }

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    confluence = result["setup"]["order_block_confluence"]

    assert confluence["blocks"] == []
    assert confluence["has_overlap"] is False


def test_excludes_opposite_direction_order_blocks():
    analysis = make_analysis()
    analysis["order_block_analyses"] = {
        "1H": [make_order_block(direction="bearish")]
    }

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    confluence = result["setup"]["order_block_confluence"]

    assert confluence["blocks"] == []
    assert confluence["has_overlap"] is False


def test_excludes_order_blocks_outside_entry_zone():
    analysis = make_analysis()
    analysis["order_block_analyses"] = {
        "1H": [
            make_order_block(zone_low=97.0, zone_high=98.0)
        ]
    }

    result = generate_trade_setup(
        analysis,
        make_zones(),
        current_price=100.2,
    )

    confluence = result["setup"]["order_block_confluence"]

    assert confluence["blocks"] == []
    assert confluence["has_overlap"] is False


def test_setup_remains_valid_when_no_order_block_overlaps_entry_zone():
    result = generate_trade_setup(
        make_analysis(),
        make_zones(),
        current_price=100.2,
    )

    assert result["setup_found"] is True

    confluence = result["setup"]["order_block_confluence"]

    assert confluence["blocks"] == []
    assert confluence["has_overlap"] is False
