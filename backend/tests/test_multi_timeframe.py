import pytest

from app.analysis.multi_timeframe import (
    analyze_multiple_timeframes,
    TIMEFRAMES,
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
        "candles_analyzed": 10,
    }


def make_timeframe_data():
    """Create placeholder candle data for all timeframes."""

    return {
        timeframe: []
        for timeframe in TIMEFRAMES
    }


def mock_analyze_structure(monkeypatch, directions, insufficient=None):
    """Replace the real analysis function with controlled results."""

    from app.analysis import multi_timeframe

    insufficient = insufficient or []

    def fake_analyze_structure(candles):
        timeframe = next(
            key
            for key, value in timeframe_data.items()
            if value is candles
        )

        classification = (
            "insufficient"
            if timeframe in insufficient
            else "bullish"
        )

        return make_analysis(
            directions[timeframe],
            classification,
        )

    timeframe_data = make_timeframe_data()

    monkeypatch.setattr(
        multi_timeframe,
        "analyze_structure",
        fake_analyze_structure,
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
