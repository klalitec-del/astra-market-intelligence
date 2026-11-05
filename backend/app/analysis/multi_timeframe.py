from typing import Any

from app.analysis.market_structure import analyze_structure


TIMEFRAMES = ("1D", "4H", "1H", "15M")


def analyze_multiple_timeframes(
    timeframe_data: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """
    Analyse market structure across multiple timeframes.

    Each timeframe is analysed independently using the
    existing market structure engine.
    """

    # Check that all required timeframes are supplied.
    missing_timeframes = [
        timeframe
        for timeframe in TIMEFRAMES
        if timeframe not in timeframe_data
    ]

    if missing_timeframes:
        raise ValueError(
            f"Missing timeframe data: {', '.join(missing_timeframes)}"
        )

    # Analyse each timeframe independently.
    analyses = {}

    for timeframe in TIMEFRAMES:
        analyses[timeframe] = analyze_structure(
            timeframe_data[timeframe]
        )

    # Extract current structural directions.
    directions = {
        timeframe: analysis["current_structural_direction"]
        for timeframe, analysis in analyses.items()
    }

    # Identify timeframes without sufficient confirmed swings.
    insufficient_timeframes = [
        timeframe
        for timeframe, analysis in analyses.items()
        if analysis["market_structure_classification"] == "insufficient"
    ]

    daily_direction = directions["1D"]
    four_hour_direction = directions["4H"]

    higher_directions = [daily_direction, four_hour_direction]

    # Determine higher-timeframe bias.
    if (
        "bullish" in higher_directions
        and "bearish" in higher_directions
    ):
        higher_timeframe_bias = "conflicting"

    elif any(
        timeframe in insufficient_timeframes
        for timeframe in ("1D", "4H")
    ):
        higher_timeframe_bias = "undetermined"

    elif all(
        direction == "bullish"
        for direction in higher_directions
    ):
        higher_timeframe_bias = "bullish"

    elif all(
        direction == "bearish"
        for direction in higher_directions
    ):
        higher_timeframe_bias = "bearish"

    else:
        higher_timeframe_bias = "undetermined"

    # Compare lower timeframes with the higher-timeframe bias.
    lower_timeframes = ("1H", "15M")
    lower_directions = [
        directions[timeframe]
        for timeframe in lower_timeframes
    ]

    if higher_timeframe_bias == "conflicting":
        alignment = "higher_timeframes_conflicting"

    elif higher_timeframe_bias == "undetermined":
        alignment = "insufficient_data"

    elif any(
        timeframe in insufficient_timeframes
        for timeframe in lower_timeframes
    ):
        alignment = "insufficient_data"

    elif all(
        direction == higher_timeframe_bias
        for direction in lower_directions
    ):
        alignment = "fully_aligned"

    elif all(
        direction == "neutral"
        for direction in lower_directions
    ):
        alignment = "lower_timeframes_neutral"

    elif all(
        direction in ("bullish", "bearish")
        and direction != higher_timeframe_bias
        for direction in lower_directions
    ):
        alignment = "conflicting"

    else:
        alignment = "partially_aligned"

    return {
        "timeframe_directions": directions,
        "higher_timeframe_bias": higher_timeframe_bias,
        "alignment": alignment,
        "insufficient_timeframes": insufficient_timeframes,
        "timeframe_analyses": analyses,
    }