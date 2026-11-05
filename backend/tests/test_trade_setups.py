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