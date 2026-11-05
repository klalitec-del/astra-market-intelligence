import pytest

from app.analysis.support_resistance import (
    analyze_support_resistance,
    _cluster_swings,
)
from app.analysis.support_resistance import (
    _calculate_zone_status,
)

def make_candles():
    highs = [
        8, 9, 12, 9, 8, 7, 8, 9, 8, 7,
        12, 9, 8, 7, 8, 9, 8, 7, 8, 9,
    ]

    lows = [
        5, 6, 7, 6, 5, 2, 5, 6, 5, 4,
        7, 6, 5, 2.01, 5, 6, 5, 4, 5, 6,
    ]

    candles = []

    for i, (high, low) in enumerate(zip(highs, lows)):
        price = (high + low) / 2

        candles.append({
            "timestamp": f"2026-01-01T00:{i:02d}:00+00:00",
            "open": price,
            "high": high,
            "low": low,
            "close": price,
        })

    return candles


# --------------------------------------------------
# GENERAL ANALYSIS TESTS
# --------------------------------------------------

def test_analysis_returns_expected_fields():
    result = analyze_support_resistance(make_candles())

    assert result["candles_analyzed"] == 20
    assert "support_zones" in result
    assert "resistance_zones" in result
    assert "zones" in result


def test_detects_support_zone():
    result = analyze_support_resistance(make_candles())

    assert len(result["support_zones"]) >= 1

    assert all(
        zone["type"] == "support"
        for zone in result["support_zones"]
    )


def test_detects_resistance_zone():
    result = analyze_support_resistance(make_candles())

    assert len(result["resistance_zones"]) >= 1

    assert all(
        zone["type"] == "resistance"
        for zone in result["resistance_zones"]
    )


def test_zone_has_valid_boundaries():
    result = analyze_support_resistance(make_candles())

    for zone in result["zones"]:
        assert zone["lower_bound"] <= zone["midpoint"]
        assert zone["midpoint"] <= zone["upper_bound"]


def test_zone_has_strength_information():
    result = analyze_support_resistance(make_candles())

    for zone in result["zones"]:
        assert "swing_count" in zone["strength"]
        assert "touch_count" in zone["strength"]
        assert zone["strength"]["swing_count"] >= 1
        assert zone["strength"]["touch_count"] >= 0


# --------------------------------------------------
# CLUSTERING TESTS
# --------------------------------------------------

def test_nearby_resistance_swings_are_clustered():
    swings = [
        {"type": "swing_high", "price": 1.1000},
        {"type": "swing_high", "price": 1.1005},
        {"type": "swing_high", "price": 1.1010},
        {"type": "swing_high", "price": 1.1100},
    ]

    clusters = _cluster_swings(swings, 0.002)

    assert len(clusters) == 2
    assert len(clusters[0]) == 3
    assert len(clusters[1]) == 1


def test_nearby_support_swings_are_clustered():
    swings = [
        {"type": "swing_low", "price": 1.1000},
        {"type": "swing_low", "price": 1.1005},
        {"type": "swing_low", "price": 1.1010},
    ]

    clusters = _cluster_swings(swings, 0.002)

    assert len(clusters) == 1
    assert len(clusters[0]) == 3


def test_support_and_resistance_are_not_mixed():
    swings = [
        {"type": "swing_high", "price": 1.1000},
        {"type": "swing_low", "price": 1.1001},
    ]

    clusters = _cluster_swings(swings, 0.01)

    assert len(clusters) == 2

    assert all(
        len({swing["type"] for swing in cluster}) == 1
        for cluster in clusters
    )


def test_cluster_drift_is_prevented():
    swings = [
        {"type": "swing_high", "price": 1.1000},
        {"type": "swing_high", "price": 1.1015},
        {"type": "swing_high", "price": 1.1030},
    ]

    clusters = _cluster_swings(swings, 0.002)

    # The first two swings can merge.
    # The third would make the complete cluster too wide.
    assert len(clusters) == 2
    assert len(clusters[0]) == 2
    assert len(clusters[1]) == 1


def test_distant_swings_remain_separate():
    swings = [
        {"type": "swing_low", "price": 1.1000},
        {"type": "swing_low", "price": 1.1100},
    ]

    clusters = _cluster_swings(swings, 0.002)

    assert len(clusters) == 2


def test_cluster_contains_only_same_type_swings():
    swings = [
        {"type": "swing_high", "price": 1.1000},
        {"type": "swing_high", "price": 1.1005},
        {"type": "swing_low", "price": 1.1001},
        {"type": "swing_low", "price": 1.1006},
    ]

    clusters = _cluster_swings(swings, 0.002)

    assert len(clusters) == 2

    for cluster in clusters:
        assert len({
            swing["type"] for swing in cluster
        }) == 1


# --------------------------------------------------
# VALIDATION TESTS
# --------------------------------------------------

def test_rejects_insufficient_candles():
    with pytest.raises(ValueError):
        analyze_support_resistance(make_candles()[:9])


def test_rejects_invalid_tolerance():
    with pytest.raises(ValueError):
        analyze_support_resistance(
            make_candles(),
            tolerance_pct=0,
        )

    with pytest.raises(ValueError):
        analyze_support_resistance(
            make_candles(),
            tolerance_pct=1,
        )


def test_rejects_unordered_candles():
    candles = make_candles()
    candles[0], candles[1] = candles[1], candles[0]

    with pytest.raises(ValueError):
        analyze_support_resistance(candles)


def test_active_support_zone_counts_touches():
    candles = [
        {"high": 12, "low": 10, "close": 11},
        {"high": 11, "low": 9, "close": 10},
        {"high": 10.5, "low": 9.5, "close": 10},
        {"high": 12, "low": 11, "close": 11.5},
    ]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="support",
        lower_bound=9.5,
        upper_bound=10.5,
        confirmed_at_index=0,
    )

    assert result["status"] == "active"
    assert result["touch_count"] == 1
    assert result["broken_at_index"] is None


def test_support_break_is_detected():
    candles = [
        {"high": 12, "low": 10, "close": 11},
        {"high": 10, "low": 9, "close": 9.4},
        {"high": 9.8, "low": 8.9, "close": 9.3},
    ]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="support",
        lower_bound=9.5,
        upper_bound=10.5,
        confirmed_at_index=0,
    )

    assert result["status"] == "broken"
    assert result["broken_at_index"] == 2
    assert result["role"] == "potential_resistance"


def test_broken_support_can_have_successful_retest():
    candles = [
        {"high": 12, "low": 10, "close": 11},
        {"high": 9.4, "low": 9.0, "close": 9.3},
        {"high": 9.4, "low": 8.9, "close": 9.2},
        {"high": 10.2, "low": 9.3, "close": 9.4},
        {"high": 9.4, "low": 8.9, "close": 9.2},
    ]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="support",
        lower_bound=9.5,
        upper_bound=10.5,
        confirmed_at_index=0,
    )

    assert result["status"] == "broken"
    assert result["retest_count"] == 1
    assert result["successful_retests"] == 1
    assert result["role"] == "resistance"


def test_broken_resistance_can_have_successful_retest():
    candles = [
    {"high": 10, "low": 8, "close": 9},
    {"high": 11.3, "low": 10.8, "close": 11.1},
    {"high": 11.5, "low": 10.9, "close": 11.2},
    {"high": 11.0, "low": 10.6, "close": 10.8},
    {"high": 11.3, "low": 10.8, "close": 11.1},
]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="resistance",
        lower_bound=10.5,
        upper_bound=11.0,
        confirmed_at_index=0,
    )

    assert result["status"] == "broken"
    assert result["retest_count"] == 1
    assert result["successful_retests"] == 1
    assert result["role"] == "support"


def test_broken_zone_without_retest_remains_potential_role():
    candles = [
    {"high": 10, "low": 8, "close": 9},
    {"high": 11.3, "low": 10.8, "close": 11.1},
    {"high": 11.5, "low": 10.9, "close": 11.2},
    {"high": 12, "low": 11.2, "close": 11.5},
]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="resistance",
        lower_bound=10.5,
        upper_bound=11.0,
        confirmed_at_index=0,
    )

    assert result["status"] == "broken"
    assert result["retest_count"] == 0
    assert result["successful_retests"] == 0
    assert result["role"] == "potential_support"

# --------------------------------------------------
# ZONE FRESHNESS TESTS
# --------------------------------------------------

def test_zone_age_is_calculated_correctly():
    candles = [
        {"high": 12, "low": 11, "close": 11.5}
        for _ in range(6)
    ]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="support",
        lower_bound=9.5,
        upper_bound=10.5,
        confirmed_at_index=2,
    )

    assert result["age_in_candles"] == 3


def test_last_touch_index_is_recorded():
    candles = [
        {"high": 12, "low": 11, "close": 11.5},
        {"high": 10.2, "low": 9.8, "close": 10},
        {"high": 12, "low": 11, "close": 11.5},
        {"high": 10.3, "low": 9.7, "close": 10},
    ]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="support",
        lower_bound=9.5,
        upper_bound=10.5,
        confirmed_at_index=0,
    )

    assert result["touch_count"] == 2
    assert result["last_touch_index"] == 3


def test_candles_since_last_touch_is_calculated():
    candles = [
        {"high": 12, "low": 11, "close": 11.5},
        {"high": 10.2, "low": 9.8, "close": 10},
        {"high": 12, "low": 11, "close": 11.5},
        {"high": 12, "low": 11, "close": 11.5},
    ]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="support",
        lower_bound=9.5,
        upper_bound=10.5,
        confirmed_at_index=0,
    )

    assert result["last_touch_index"] == 1
    assert result["candles_since_last_touch"] == 2


def test_untouched_zone_has_no_touch_recency():
    candles = [
        {"high": 12, "low": 11, "close": 11.5}
        for _ in range(5)
    ]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="support",
        lower_bound=9.5,
        upper_bound=10.5,
        confirmed_at_index=0,
    )

    assert result["touch_count"] == 0
    assert result["last_touch_index"] is None
    assert result["candles_since_last_touch"] is None


def test_retest_updates_last_interaction():
    candles = [
        {"high": 12, "low": 11, "close": 11.5},
        {"high": 9.4, "low": 9.0, "close": 9.3},
        {"high": 9.4, "low": 8.9, "close": 9.2},
        {"high": 12, "low": 11, "close": 11.5},
        {"high": 10.2, "low": 9.3, "close": 9.4},
    ]

    result = _calculate_zone_status(
        candles=candles,
        zone_type="support",
        lower_bound=9.5,
        upper_bound=10.5,
        confirmed_at_index=0,
    )

    assert result["status"] == "broken"
    assert result["retest_count"] == 1
    assert result["successful_retests"] == 1
    assert result["last_retest_index"] == 4
    assert result["candles_since_last_retest"] == 0


def test_zone_exposes_freshness_measurements():
    result = analyze_support_resistance(make_candles())

    freshness_fields = [
        "age_in_candles",
        "last_touch_index",
        "candles_since_last_touch",
        "last_retest_index",
        "candles_since_last_retest",
    ]

    assert len(result["zones"]) > 0

    for zone in result["zones"]:
        for field in freshness_fields:
            assert field in zone
