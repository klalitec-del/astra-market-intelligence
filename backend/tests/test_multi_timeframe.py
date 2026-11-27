import pytest

from app.analysis.multi_timeframe import (
    analyze_multiple_timeframes,
    TIMEFRAMES,
    _summarize_timeframes,
    _compare_internal_and_major,
)


def make_analysis(direction, classification="bullish"):
    """Create a simulated market structure analysis."""

    return {
        "current_structural_direction": direction,
        "market_structure_classification": classification,
        "events": [],
        "swings": [],
        "liquidity_levels": [],
        "structure_details": {},
        "protected_levels": {
            "protected_high": None,
            "protected_low": None,
        },
        "candles_analyzed": 10,
    }


def make_timeframe_data():
    """Create placeholder candle data for all timeframes."""

    return {
        timeframe: []
        for timeframe in TIMEFRAMES
    }


def mock_analyze_structure(
    monkeypatch,
    directions,
    insufficient=None,
    major_directions=None,
    major_insufficient=None,
):
    """Replace internal and major analysis with controlled results."""

    from app.analysis import multi_timeframe

    insufficient = insufficient or []
    major_insufficient = major_insufficient or []

    timeframe_data = make_timeframe_data()

    def get_timeframe(candles):
        return next(
            key
            for key, value in timeframe_data.items()
            if value is candles
        )

    def fake_analyze_structure(candles):
        timeframe = get_timeframe(candles)

        classification = (
            "insufficient"
            if timeframe in insufficient
            else "bullish"
        )

        return make_analysis(
            directions[timeframe],
            classification,
        )

    def fake_analyze_major_structure(candles):
        timeframe = get_timeframe(candles)

        classification = (
            "insufficient"
            if timeframe in major_insufficient
            else "bullish"
        )

        direction = (
            major_directions[timeframe]
            if major_directions is not None
            else directions[timeframe]
        )

        return {
            "current_major_structural_direction": direction,
            "major_market_structure_classification": classification,
            "major_swings": [],
            "major_events": [],
            "major_liquidity_levels": [],
            "major_structure_details": {},
            "protected_levels": {
    "protected_high": None,
    "protected_low": None,
},
        }

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_structure",
        fake_analyze_structure,
    )

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_major_structure",
        fake_analyze_major_structure,
    )

    return timeframe_data

def test_all_timeframes_bullish(monkeypatch):
    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bullish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    result = analyze_multiple_timeframes(data)

    assert result["higher_timeframe_bias"] == "bullish"
    assert result["alignment"] == "fully_aligned"


def test_all_timeframes_bearish(monkeypatch):
    directions = {
        "1D": "bearish",
        "4H": "bearish",
        "1H": "bearish",
        "15M": "bearish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    result = analyze_multiple_timeframes(data)

    assert result["higher_timeframe_bias"] == "bearish"
    assert result["alignment"] == "fully_aligned"


def test_lower_timeframes_conflict_with_higher_timeframes(monkeypatch):
    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bearish",
        "15M": "bearish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    result = analyze_multiple_timeframes(data)

    assert result["higher_timeframe_bias"] == "bullish"
    assert result["alignment"] == "conflicting"


def test_higher_timeframes_conflicting(monkeypatch):
    directions = {
        "1D": "bullish",
        "4H": "bearish",
        "1H": "bullish",
        "15M": "bearish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    result = analyze_multiple_timeframes(data)

    assert result["higher_timeframe_bias"] == "conflicting"
    assert result["alignment"] == "higher_timeframes_conflicting"


def test_neutral_higher_timeframe_is_undetermined(monkeypatch):
    directions = {
        "1D": "bullish",
        "4H": "neutral",
        "1H": "bullish",
        "15M": "bullish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    result = analyze_multiple_timeframes(data)

    assert result["higher_timeframe_bias"] == "undetermined"
    assert result["alignment"] == "insufficient_data"


def test_insufficient_lower_timeframe_data(monkeypatch):
    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "neutral",
    }

    data = mock_analyze_structure(
        monkeypatch,
        directions,
        insufficient=["15M"],
    )

    result = analyze_multiple_timeframes(data)

    assert result["higher_timeframe_bias"] == "bullish"
    assert result["alignment"] == "insufficient_data"
    assert "15M" in result["insufficient_timeframes"]


def test_missing_timeframe_data():
    data = {
        "1D": [],
        "4H": [],
        "1H": [],
    }

    with pytest.raises(ValueError, match="15M"):
        analyze_multiple_timeframes(data)


def test_partially_aligned_timeframes(monkeypatch):
    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bearish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    result = analyze_multiple_timeframes(data)

    assert result["higher_timeframe_bias"] == "bullish"
    assert result["alignment"] == "partially_aligned"


def test_major_structure_is_analysed_independently(monkeypatch):
    internal_directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bullish",
    }

    major_directions = {
        "1D": "bearish",
        "4H": "bearish",
        "1H": "bearish",
        "15M": "bearish",
    }

    data = mock_analyze_structure(
        monkeypatch,
        internal_directions,
        major_directions=major_directions,
    )

    result = analyze_multiple_timeframes(data)

    # Internal structure must retain its own bullish analysis.
    assert result["higher_timeframe_bias"] == "bullish"
    assert result["alignment"] == "fully_aligned"

    # Major structure must independently report bearish.
    assert result["major_higher_timeframe_bias"] == "bearish"
    assert result["major_alignment"] == "fully_aligned"

    # The two structures disagree on every timeframe.
    assert all(
        alignment == "conflicting"
        for alignment in result["internal_major_alignment"].values()
    )


def test_insufficient_major_data_does_not_change_internal_analysis(
    monkeypatch,
):
    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bullish",
    }

    data = mock_analyze_structure(
        monkeypatch,
        directions,
        major_insufficient=["15M"],
    )

    result = analyze_multiple_timeframes(data)

    # Internal analysis remains fully aligned.
    assert result["higher_timeframe_bias"] == "bullish"
    assert result["alignment"] == "fully_aligned"

    # Major analysis reports its own data limitation.
    assert "15M" in result["major_insufficient_timeframes"]
    assert result["major_alignment"] == "insufficient_data"

    assert (
        result["internal_major_alignment"]["15M"]
        == "insufficient_data"
    )


@pytest.mark.parametrize("insufficient_timeframe", ["1D", "4H"])
def test_insufficient_internal_higher_timeframe_overrides_conflict(
    monkeypatch,
    insufficient_timeframe,
):
    directions = {
        "1D": "bullish",
        "4H": "bearish",
        "1H": "bullish",
        "15M": "bearish",
    }

    data = mock_analyze_structure(
        monkeypatch,
        directions,
        insufficient=[insufficient_timeframe],
    )

    result = analyze_multiple_timeframes(data)

    assert result["higher_timeframe_bias"] == "undetermined"
    assert result["alignment"] == "insufficient_data"
    assert insufficient_timeframe in result["insufficient_timeframes"]


@pytest.mark.parametrize("insufficient_timeframe", ["1D", "4H"])
def test_insufficient_major_higher_timeframe_overrides_conflict(
    monkeypatch,
    insufficient_timeframe,
):
    directions = {
        "1D": "bullish",
        "4H": "bearish",
        "1H": "bullish",
        "15M": "bearish",
    }

    data = mock_analyze_structure(
        monkeypatch,
        directions,
        major_directions=directions,
        major_insufficient=[insufficient_timeframe],
    )

    result = analyze_multiple_timeframes(data)

    assert result["major_higher_timeframe_bias"] == "undetermined"
    assert result["major_alignment"] == "insufficient_data"
    assert (
        insufficient_timeframe
        in result["major_insufficient_timeframes"]
    )


def make_summary_analyses(directions, insufficient=None):
    insufficient = insufficient or []

    return {
        timeframe: {
            "direction": direction,
            "classification": (
                "insufficient"
                if timeframe in insufficient
                else "mixed"
            ),
        }
        for timeframe, direction in directions.items()
    }


def test_neutral_higher_timeframes_produce_undetermined_bias():
    analyses = make_summary_analyses({
        "1D": "neutral",
        "4H": "neutral",
        "1H": "bullish",
        "15M": "bullish",
    })

    result = _summarize_timeframes(
        analyses,
        direction_key="direction",
        classification_key="classification",
    )

    assert result["higher_timeframe_bias"] == "undetermined"
    assert result["alignment"] == "insufficient_data"


def test_unknown_higher_timeframe_direction_produces_undetermined_bias():
    analyses = make_summary_analyses({
        "1D": "bullish",
        "4H": "unknown",
        "1H": "bullish",
        "15M": "bullish",
    })

    result = _summarize_timeframes(
        analyses,
        direction_key="direction",
        classification_key="classification",
    )

    assert result["higher_timeframe_bias"] == "undetermined"
    assert result["alignment"] == "insufficient_data"


def test_disagreeing_lower_timeframes_produce_partial_alignment():
    analyses = make_summary_analyses({
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bearish",
    })

    result = _summarize_timeframes(
        analyses,
        direction_key="direction",
        classification_key="classification",
    )

    assert result["higher_timeframe_bias"] == "bullish"
    assert result["alignment"] == "partially_aligned"


def test_insufficient_lower_timeframe_preserves_valid_higher_bias():
    analyses = make_summary_analyses(
        {
            "1D": "bullish",
            "4H": "bullish",
            "1H": "bullish",
            "15M": "neutral",
        },
        insufficient=["15M"],
    )

    result = _summarize_timeframes(
        analyses,
        direction_key="direction",
        classification_key="classification",
    )

    assert result["higher_timeframe_bias"] == "bullish"
    assert result["alignment"] == "insufficient_data"
    assert result["insufficient_timeframes"] == ["15M"]


def test_unknown_directions_are_handled_independently(
    monkeypatch,
):
    internal_directions = {
        "1D": "bullish",
        "4H": "unknown",
        "1H": "bullish",
        "15M": "bullish",
    }

    major_directions = {
        "1D": "bearish",
        "4H": "bearish",
        "1H": "unknown",
        "15M": "bearish",
    }

    data = mock_analyze_structure(
        monkeypatch,
        internal_directions,
        major_directions=major_directions,
    )

    result = analyze_multiple_timeframes(data)

    # Unknown internal HTF direction must prevent a directional bias.
    assert result["higher_timeframe_bias"] == "undetermined"
    assert result["alignment"] == "insufficient_data"

    # Major structure must be evaluated independently.
    assert result["major_higher_timeframe_bias"] == "bearish"
    assert result["major_alignment"] == "partially_aligned"


@pytest.mark.parametrize(
    (
        "internal_direction",
        "major_direction",
        "expected",
    ),
    [
        ("bullish", "bullish", "aligned"),
        ("bullish", "bearish", "conflicting"),
        ("neutral", "neutral", "both_neutral"),
        ("neutral", "bullish", "internal_neutral"),
        ("bullish", "neutral", "major_neutral"),
        ("unknown", "bullish", "undetermined"),
    ],
)
def test_internal_major_structure_relationship(
    internal_direction,
    major_direction,
    expected,
):
    internal_analysis = {
        "market_structure_classification": "bullish",
        "current_structural_direction": internal_direction,
    }

    major_analysis = {
        "major_market_structure_classification": "bullish",
        "current_major_structural_direction": major_direction,
    }

    result = _compare_internal_and_major(
        internal_analysis,
        major_analysis,
    )

    assert result == expected



def test_internal_protected_levels_are_exposed_per_timeframe(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bullish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    expected_levels = {
        timeframe: {
            "protected_high": None,
            "protected_low": {
                "index": index,
                "price": 100.0 + index,
                "status": "active",
            },
        }
        for index, timeframe in enumerate(TIMEFRAMES)
    }

    for timeframe in TIMEFRAMES:
        analysis = multi_timeframe.analyze_structure

    # Replace the mocked internal analysis with unique levels.
    original_analyze = multi_timeframe.analyze_structure

    def fake_internal(candles):
        timeframe = next(
            key for key, value in data.items()
            if value is candles
        )
        result = original_analyze(candles)
        result["protected_levels"] = expected_levels[timeframe]
        return result

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_structure",
        fake_internal,
    )

    result = analyze_multiple_timeframes(data)

    assert result["internal_protected_levels"] == expected_levels


def test_major_protected_levels_are_exposed_per_timeframe(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bullish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    expected_levels = {
        timeframe: {
            "protected_high": {
                "index": index,
                "price": 200.0 + index,
                "status": "active",
            },
            "protected_low": None,
        }
        for index, timeframe in enumerate(TIMEFRAMES)
    }

    original_analyze = multi_timeframe.analyze_major_structure

    def fake_major(candles):
        timeframe = next(
            key for key, value in data.items()
            if value is candles
        )
        result = original_analyze(candles)
        result["protected_levels"] = expected_levels[timeframe]
        return result

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_major_structure",
        fake_major,
    )

    result = analyze_multiple_timeframes(data)

    assert result["major_protected_levels"] == expected_levels


def test_internal_and_major_protected_levels_remain_independent(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bullish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    def fake_internal(candles):
        return {
            **make_analysis("bullish"),
            "protected_levels": {
                "protected_high": None,
                "protected_low": {
                    "price": 100.0,
                    "status": "active",
                },
            },
        }

    def fake_major(candles):
        return {
            "current_major_structural_direction": "bullish",
            "major_market_structure_classification": "bullish",
            "major_swings": [],
            "major_events": [],
            "major_liquidity_levels": [],
            "major_structure_details": {},
            "protected_levels": {
                "protected_high": {
                    "price": 200.0,
                    "status": "active",
                },
                "protected_low": None,
            },
        }

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_structure",
        fake_internal,
    )
    monkeypatch.setattr(
        multi_timeframe,
        "analyze_major_structure",
        fake_major,
    )

    result = analyze_multiple_timeframes(data)

    assert result["internal_protected_levels"]["1D"]["protected_low"]["price"] == 100.0
    assert result["major_protected_levels"]["1D"]["protected_high"]["price"] == 200.0


def test_liquidity_levels_are_exposed_separately_per_timeframe(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bullish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    expected_internal = {}
    expected_major = {}

    for index, timeframe in enumerate(TIMEFRAMES):
        expected_internal[timeframe] = [
            {
                "type": "swing_high",
                "price": 100.0 + index,
                "status": "active",
            }
        ]

        expected_major[timeframe] = [
            {
                "type": "swing_low",
                "price": 90.0 + index,
                "status": "swept",
            }
        ]

    original_internal = multi_timeframe.analyze_structure
    original_major = multi_timeframe.analyze_major_structure

    def fake_internal(candles):
        timeframe = next(
            key for key, value in data.items()
            if value is candles
        )

        result = original_internal(candles)
        result["liquidity_levels"] = expected_internal[timeframe]

        return result

    def fake_major(candles):
        timeframe = next(
            key for key, value in data.items()
            if value is candles
        )

        result = original_major(candles)
        result["major_liquidity_levels"] = expected_major[timeframe]

        return result

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_structure",
        fake_internal,
    )
    monkeypatch.setattr(
        multi_timeframe,
        "analyze_major_structure",
        fake_major,
    )

    result = analyze_multiple_timeframes(data)

    assert result["internal_liquidity_levels"] == expected_internal
    assert result["major_liquidity_levels"] == expected_major


def test_liquidity_sweeps_are_exposed_separately_per_timeframe(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        "1D": "bullish",
        "4H": "bullish",
        "1H": "bullish",
        "15M": "bullish",
    }

    data = mock_analyze_structure(monkeypatch, directions)

    expected_internal = {}
    expected_major = {}

    for index, timeframe in enumerate(TIMEFRAMES):
        expected_internal[timeframe] = [
            {
                "type": "liquidity_sweep",
                "direction": "above_high",
                "level": 110.0 + index,
            }
        ]

        expected_major[timeframe] = [
            {
                "type": "liquidity_sweep",
                "direction": "below_low",
                "level": 80.0 + index,
            }
        ]

    original_internal = multi_timeframe.analyze_structure
    original_major = multi_timeframe.analyze_major_structure

    def fake_internal(candles):
        timeframe = next(
            key for key, value in data.items()
            if value is candles
        )

        result = original_internal(candles)
        result["events"] = expected_internal[timeframe]

        return result

    def fake_major(candles):
        timeframe = next(
            key for key, value in data.items()
            if value is candles
        )

        result = original_major(candles)
        result["major_events"] = expected_major[timeframe]

        return result

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_structure",
        fake_internal,
    )
    monkeypatch.setattr(
        multi_timeframe,
        "analyze_major_structure",
        fake_major,
    )

    result = analyze_multiple_timeframes(data)

    assert result["internal_liquidity_sweeps"] == expected_internal
    assert result["major_liquidity_sweeps"] == expected_major



def test_equal_liquidity_pools_are_exposed_independently_per_timeframe(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        timeframe: "bullish"
        for timeframe in TIMEFRAMES
    }

    data = mock_analyze_structure(monkeypatch, directions)

    def get_timeframe(candles):
        return next(
            timeframe
            for timeframe, value in data.items()
            if value is candles
        )

    original_internal = multi_timeframe.analyze_structure
    original_major = multi_timeframe.analyze_major_structure

    def fake_internal(candles):
        result = original_internal(candles)
        timeframe = get_timeframe(candles)

        result["liquidity_pools"] = {
            "equal_highs": [
                {"marker": f"internal-high-{timeframe}"}
            ],
            "equal_lows": [
                {"marker": f"internal-low-{timeframe}"}
            ],
        }

        return result

    def fake_major(candles):
        result = original_major(candles)
        timeframe = get_timeframe(candles)

        result["major_liquidity_pools"] = {
            "equal_highs": [
                {"marker": f"major-high-{timeframe}"}
            ],
            "equal_lows": [
                {"marker": f"major-low-{timeframe}"}
            ],
        }

        return result

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_structure",
        fake_internal,
    )
    monkeypatch.setattr(
        multi_timeframe,
        "analyze_major_structure",
        fake_major,
    )

    result = analyze_multiple_timeframes(data)

    for timeframe in TIMEFRAMES:
        assert result["internal_equal_highs"][timeframe] == [
            {"marker": f"internal-high-{timeframe}"}
        ]

        assert result["internal_equal_lows"][timeframe] == [
            {"marker": f"internal-low-{timeframe}"}
        ]

        assert result["major_equal_highs"][timeframe] == [
            {"marker": f"major-high-{timeframe}"}
        ]

        assert result["major_equal_lows"][timeframe] == [
            {"marker": f"major-low-{timeframe}"}
        ]

def test_internal_and_major_pois_are_exposed_separately(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    data = make_timeframe_data()
    internal_events = {
        timeframe: [{"type": "BOS", "index": 3}]
        for timeframe in TIMEFRAMES
    }
    major_events = {
        timeframe: [{"type": "CHOCH", "index": 5}]
        for timeframe in TIMEFRAMES
    }

    def get_timeframe(candles):
        return next(
            timeframe
            for timeframe, values in data.items()
            if values is candles
        )

    def fake_internal(candles):
        timeframe = get_timeframe(candles)
        analysis = make_analysis("bullish")
        analysis["events"] = internal_events[timeframe]
        return analysis

    def fake_major(candles):
        timeframe = get_timeframe(candles)
        return {
            "current_major_structural_direction": "bullish",
            "major_market_structure_classification": "bullish",
            "major_events": major_events[timeframe],
            "major_swings": [],
            "major_liquidity_levels": [],
            "major_structure_details": {},
            "protected_levels": {
                "protected_high": None,
                "protected_low": None,
            },
        }

    monkeypatch.setattr(
        multi_timeframe, "analyze_structure", fake_internal
    )
    monkeypatch.setattr(
        multi_timeframe, "analyze_major_structure", fake_major
    )
    monkeypatch.setattr(
        multi_timeframe,
        "detect_points_of_interest",
        lambda candles, events: events,
    )

    result = analyze_multiple_timeframes(data)

    assert set(result["internal_points_of_interest"]) == set(TIMEFRAMES)
    assert set(result["major_points_of_interest"]) == set(TIMEFRAMES)

    for timeframe in TIMEFRAMES:
        assert (
            result["internal_points_of_interest"][timeframe]
            == internal_events[timeframe]
        )
        assert (
            result["major_points_of_interest"][timeframe]
            == major_events[timeframe]
        )

def test_supply_demand_is_analysed_independently_per_timeframe(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        timeframe: "bullish"
        for timeframe in TIMEFRAMES
    }

    data = mock_analyze_structure(
        monkeypatch,
        directions,
    )

    def fake_supply_demand(candles):
        timeframe = next(
            key
            for key, value in data.items()
            if value is candles
        )

        return {
            "timeframe": timeframe,
            "zones": [{"marker": f"zone-{timeframe}"}],
        }

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_supply_demand",
        fake_supply_demand,
    )

    result = analyze_multiple_timeframes(data)

    assert set(result["supply_demand_analyses"]) == set(TIMEFRAMES)

    for timeframe in TIMEFRAMES:
        analysis = result["supply_demand_analyses"][timeframe]

        assert analysis["timeframe"] == timeframe
        assert analysis["zones"] == [
            {"marker": f"zone-{timeframe}"}
        ]

def test_order_blocks_are_detected_independently_per_timeframe(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        timeframe: "bullish"
        for timeframe in TIMEFRAMES
    }

    data = mock_analyze_structure(
        monkeypatch,
        directions,
    )

    def fake_order_blocks(candles):
        timeframe = next(
            key
            for key, value in data.items()
            if value is candles
        )

        return [
            {
                "direction": "bullish",
                "marker": f"order-block-{timeframe}",
            }
        ]

    monkeypatch.setattr(
        multi_timeframe,
        "detect_order_blocks",
        fake_order_blocks,
    )

    result = analyze_multiple_timeframes(data)

    assert set(result["order_block_analyses"]) == set(TIMEFRAMES)

    for timeframe in TIMEFRAMES:
        analysis = result["order_block_analyses"][timeframe]

        assert analysis == [
            {
                "direction": "bullish",
                "marker": f"order-block-{timeframe}",
            }
        ]



def test_volatility_is_analyzed_independently_per_timeframe(
    monkeypatch,
):
    from app.analysis import multi_timeframe

    directions = {
        timeframe: "bullish"
        for timeframe in TIMEFRAMES
    }

    data = mock_analyze_structure(
        monkeypatch,
        directions,
    )

    def fake_volatility(candles):
        timeframe = next(
            key
            for key, value in data.items()
            if value is candles
        )

        return {
            "timeframe": timeframe,
            "current": {
                "classification": "normal",
            },
        }

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_volatility",
        fake_volatility,
    )

    result = analyze_multiple_timeframes(data)

    assert set(result["volatility_analyses"]) == set(TIMEFRAMES)

    for timeframe in TIMEFRAMES:
        assert result["volatility_analyses"][timeframe] == {
            "timeframe": timeframe,
            "current": {
                "classification": "normal",
            },
        }
