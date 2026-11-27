from typing import Any

from app.analysis.market_structure import analyze_structure
from app.analysis.major_structure import analyze_major_structure
from app.analysis.points_of_interest import detect_points_of_interest
from app.analysis.supply_demand import analyze_supply_demand
from app.analysis.order_blocks import detect_order_blocks
from app.analysis.volatility import analyze_volatility


TIMEFRAMES = ("1D", "4H", "1H", "15M")


def _summarize_timeframes(
    analyses: dict[str, dict[str, Any]],
    direction_key: str,
    classification_key: str,
) -> dict[str, Any]:
    """Calculate bias and alignment for one type of structure."""

    directions = {
        timeframe: analysis[direction_key]
        for timeframe, analysis in analyses.items()
    }

    insufficient_timeframes = [
        timeframe
        for timeframe, analysis in analyses.items()
        if analysis[classification_key] == "insufficient"
    ]

    higher_directions = [
        directions["1D"],
        directions["4H"],
    ]

    # Determine higher-timeframe bias.
    # Insufficient data takes priority over directional conflict.
    if any(
        timeframe in insufficient_timeframes
        for timeframe in ("1D", "4H")
    ):
        higher_timeframe_bias = "undetermined"

    elif (
        "bullish" in higher_directions
        and "bearish" in higher_directions
    ):
        higher_timeframe_bias = "conflicting"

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

    # Compare lower timeframes with higher-timeframe bias.
    lower_directions = [
        directions["1H"],
        directions["15M"],
    ]

    if higher_timeframe_bias == "conflicting":
        alignment = "higher_timeframes_conflicting"

    elif higher_timeframe_bias == "undetermined":
        alignment = "insufficient_data"

    elif any(
        timeframe in insufficient_timeframes
        for timeframe in ("1H", "15M")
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
        "directions": directions,
        "higher_timeframe_bias": higher_timeframe_bias,
        "alignment": alignment,
        "insufficient_timeframes": insufficient_timeframes,
    }


def _compare_internal_and_major(
    internal_analysis: dict[str, Any],
    major_analysis: dict[str, Any],
) -> str:
    """Compare internal and major structural directions."""

    if (
        internal_analysis["market_structure_classification"]
        == "insufficient"
        or major_analysis["major_market_structure_classification"]
        == "insufficient"
    ):
        return "insufficient_data"

    internal_direction = internal_analysis[
        "current_structural_direction"
    ]

    major_direction = major_analysis[
        "current_major_structural_direction"
    ]

    if (
        internal_direction in ("bullish", "bearish")
        and major_direction in ("bullish", "bearish")
    ):
        if internal_direction == major_direction:
            return "aligned"

        return "conflicting"

    if (
        internal_direction == "neutral"
        and major_direction == "neutral"
    ):
        return "both_neutral"

    if internal_direction == "neutral":
        return "internal_neutral"

    if major_direction == "neutral":
        return "major_neutral"

    return "undetermined"


def analyze_multiple_timeframes(
    timeframe_data: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """
    Analyse internal and major market structure across four timeframes.

    Each timeframe is analysed independently. Internal and major
    structure are kept separate throughout the analysis.
    """

    missing_timeframes = [
        timeframe
        for timeframe in TIMEFRAMES
        if timeframe not in timeframe_data
    ]

    if missing_timeframes:
        raise ValueError(
            f"Missing timeframe data: {', '.join(missing_timeframes)}"
        )

    # Analyse internal structure independently.
    internal_analyses = {}

    for timeframe in TIMEFRAMES:
        internal_analyses[timeframe] = analyze_structure(
            timeframe_data[timeframe]
        )

    # Analyse major structure independently.
    major_analyses = {}

    for timeframe in TIMEFRAMES:
        major_analyses[timeframe] = analyze_major_structure(
            timeframe_data[timeframe]
        )

    # Analyse supply and demand independently on each timeframe.
    supply_demand_analyses = {
        timeframe: analyze_supply_demand(timeframe_data[timeframe])
        for timeframe in TIMEFRAMES
    }

    # Detect order blocks independently on each timeframe.
    order_block_analyses = {
        timeframe: detect_order_blocks(timeframe_data[timeframe])
        for timeframe in TIMEFRAMES
    }

    # Analyse volatility independently on each timeframe.
    volatility_analyses = {
        timeframe: analyze_volatility(timeframe_data[timeframe])
        for timeframe in TIMEFRAMES
    }

    # Detect POIs using internal BOS/CHOCH events only.
    internal_points_of_interest = {
        timeframe: detect_points_of_interest(
            timeframe_data[timeframe],
            internal_analyses[timeframe]["events"],
        )
        for timeframe in TIMEFRAMES
    }

    # Summarize internal structure across timeframes.
    internal_summary = _summarize_timeframes(
        analyses=internal_analyses,
        direction_key="current_structural_direction",
        classification_key="market_structure_classification",
    )

    # Detect POIs using major BOS/CHOCH events only.
    major_points_of_interest = {
        timeframe: detect_points_of_interest(
            timeframe_data[timeframe],
            major_analyses[timeframe]["major_events"],
        )
        for timeframe in TIMEFRAMES
    }

    # Summarize major structure across timeframes.
    major_summary = _summarize_timeframes(
        analyses=major_analyses,
        direction_key="current_major_structural_direction",
        classification_key="major_market_structure_classification",
    )

    # Compare internal and major structure on each timeframe.
    internal_major_alignment = {
        timeframe: _compare_internal_and_major(
            internal_analyses[timeframe],
            major_analyses[timeframe],
        )
        for timeframe in TIMEFRAMES
    }

    # Preserve protected levels independently for every timeframe.
    internal_protected_levels = {
        timeframe: internal_analyses[timeframe]["protected_levels"]
        for timeframe in TIMEFRAMES
    }

    major_protected_levels = {
        timeframe: major_analyses[timeframe]["protected_levels"]
        for timeframe in TIMEFRAMES
    }

    # Preserve liquidity levels independently for every timeframe.
    internal_liquidity_levels = {
        timeframe: internal_analyses[timeframe]["liquidity_levels"]
        for timeframe in TIMEFRAMES
    }

    major_liquidity_levels = {
        timeframe: major_analyses[timeframe]["major_liquidity_levels"]
        for timeframe in TIMEFRAMES
    }

    # Extract only confirmed liquidity sweep events.
    internal_liquidity_sweeps = {
        timeframe: [
            event
            for event in internal_analyses[timeframe]["events"]
            if event["type"] == "liquidity_sweep"
        ]
        for timeframe in TIMEFRAMES
    }

    major_liquidity_sweeps = {
        timeframe: [
            event
            for event in major_analyses[timeframe]["major_events"]
            if event["type"] == "liquidity_sweep"
        ]
        for timeframe in TIMEFRAMES
    }

    # Equal highs and lows from internal structure.
    internal_equal_highs = {
        timeframe: internal_analyses[timeframe]
        .get("liquidity_pools", {})
        .get("equal_highs", [])
        for timeframe in TIMEFRAMES
    }

    internal_equal_lows = {
        timeframe: internal_analyses[timeframe]
        .get("liquidity_pools", {})
        .get("equal_lows", [])
        for timeframe in TIMEFRAMES
    }

    # Equal highs and lows from major structure.
    major_equal_highs = {
        timeframe: major_analyses[timeframe]
        .get("major_liquidity_pools", {})
        .get("equal_highs", [])
        for timeframe in TIMEFRAMES
    }

    major_equal_lows = {
        timeframe: major_analyses[timeframe]
        .get("major_liquidity_pools", {})
        .get("equal_lows", [])
        for timeframe in TIMEFRAMES
    }

    return {
        # Existing internal-structure response fields.
        "timeframe_directions": internal_summary["directions"],
        "higher_timeframe_bias": (
            internal_summary["higher_timeframe_bias"]
        ),
        "alignment": internal_summary["alignment"],
        "insufficient_timeframes": (
            internal_summary["insufficient_timeframes"]
        ),
        "timeframe_analyses": internal_analyses,

        # New major-structure response fields.
        "major_timeframe_directions": major_summary["directions"],
        "major_higher_timeframe_bias": (
            major_summary["higher_timeframe_bias"]
        ),
        "major_alignment": major_summary["alignment"],
        "major_insufficient_timeframes": (
            major_summary["insufficient_timeframes"]
        ),
        "major_timeframe_analyses": major_analyses,

        # Supply and demand zones, independent of market structure.
        "supply_demand_analyses": supply_demand_analyses,

        # Order blocks, independent of market structure.
        "order_block_analyses": order_block_analyses,
        "volatility_analyses": volatility_analyses,

        # Points of interest, kept separate by structure type and timeframe.
        "internal_points_of_interest": internal_points_of_interest,
        "major_points_of_interest": major_points_of_interest,

        # Relationship between internal and major structure.
        "internal_major_alignment": internal_major_alignment,

        # Protected levels, kept separate by structure type and timeframe.
        "internal_protected_levels": internal_protected_levels,
        "major_protected_levels": major_protected_levels,

        # Liquidity levels, kept separate by structure type and timeframe.
        "internal_liquidity_levels": internal_liquidity_levels,
        "major_liquidity_levels": major_liquidity_levels,

        # Liquidity sweeps, kept separate by structure type and timeframe.
        "internal_liquidity_sweeps": internal_liquidity_sweeps,
        "major_liquidity_sweeps": major_liquidity_sweeps,

        # Internal equal liquidity pools.
        "internal_equal_highs": internal_equal_highs,
        "internal_equal_lows": internal_equal_lows,

        # Major equal liquidity pools.
        "major_equal_highs": major_equal_highs,
        "major_equal_lows": major_equal_lows,


    }
