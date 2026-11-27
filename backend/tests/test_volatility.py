import pytest

from app.analysis.volatility import calculate_atr


def make_candles():
    values = [
        (9, 10, 8, 9),
        (10, 12, 9, 11),
        (11, 13, 10, 12),
        (12, 14, 11, 13),
        (13, 15, 12, 14),
    ]

    return [
        {
            "timestamp": i,
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
        }
        for i, (open_price, high, low, close) in enumerate(values)
    ]


def test_atr_returns_none_during_warmup():
    result = calculate_atr(make_candles(), period=3)

    assert result[0] is None
    assert result[1] is None


def test_atr_uses_average_true_range_for_initial_value():
    result = calculate_atr(make_candles(), period=3)

    # First three true ranges are 2, 3, and 3.
    assert result[2] == pytest.approx(8 / 3)


def test_atr_uses_wilder_smoothing_after_initial_value():
    result = calculate_atr(make_candles(), period=3)

    expected = ((2 * (8 / 3)) + 3) / 3

    assert result[3] == pytest.approx(expected)


def test_atr_accounts_for_gaps_from_previous_close():
    candles = [
        {
            "timestamp": 0,
            "open": 9,
            "high": 10,
            "low": 8,
            "close": 9,
        },
        {
            "timestamp": 1,
            "open": 11,
            "high": 12,
            "low": 11,
            "close": 11.5,
        },
    ]

    result = calculate_atr(candles, period=2)

    # Second true range is 3, not 1, because of the gap.
    assert result[1] == pytest.approx(2.5)


def test_atr_returns_none_when_history_is_insufficient():
    result = calculate_atr(make_candles()[:2], period=3)

    assert result == [None, None]


def test_atr_returns_empty_list_for_empty_candles():
    assert calculate_atr([], period=3) == []


@pytest.mark.parametrize("period", [0, -1, True, 1.5, "14"])
def test_atr_rejects_invalid_period(period):
    with pytest.raises(ValueError):
        calculate_atr(make_candles(), period=period)


def test_atr_rejects_invalid_candle_prices():
    candles = make_candles()
    candles[2]["high"] = 5

    with pytest.raises(ValueError):
        calculate_atr(candles, period=3)


def test_atr_rejects_candles_out_of_order():
    candles = make_candles()
    candles[2], candles[3] = candles[3], candles[2]

    with pytest.raises(ValueError):
        calculate_atr(candles, period=3)


def test_atr_result_has_same_length_as_candles():
    candles = make_candles()

    result = calculate_atr(candles, period=3)

    assert len(result) == len(candles)


def test_atr_percentage_uses_closing_price():
    from app.analysis.volatility import calculate_atr_percentage

    result = calculate_atr_percentage(make_candles(), period=3)

    assert result[0] is None
    assert result[1] is None
    assert result[2] == pytest.approx((8 / 3) / 12 * 100)


def test_atr_percentage_handles_zero_closing_price():
    from app.analysis.volatility import calculate_atr_percentage

    candles = [
        {
            "timestamp": 0,
            "open": 0,
            "high": 0,
            "low": 0,
            "close": 0,
        }
    ]

    assert calculate_atr_percentage(candles, period=1) == [None]


def test_percentile_excludes_current_observation():
    from app.analysis.volatility import calculate_volatility_percentile

    result = calculate_volatility_percentile(
        [1.0, 3.0, 2.0],
        lookback=2,
    )

    assert result == [None, None, 50.0]


def test_percentile_uses_only_previous_lookback_values():
    from app.analysis.volatility import calculate_volatility_percentile

    result = calculate_volatility_percentile(
        [1.0, 2.0, 3.0, 1.5],
        lookback=2,
    )

    assert result == [None, None, 100.0, 0.0]


def test_percentile_requires_sufficient_history():
    from app.analysis.volatility import calculate_volatility_percentile

    result = calculate_volatility_percentile(
        [1.0, 2.0],
        lookback=2,
    )

    assert result == [None, None]


@pytest.mark.parametrize(
    ("percentile", "expected"),
    [
        (None, "insufficient_data"),
        (0, "low"),
        (24.9, "low"),
        (25, "normal"),
        (50, "normal"),
        (75, "normal"),
        (75.1, "high"),
        (100, "high"),
    ],
)
def test_volatility_classification(percentile, expected):
    from app.analysis.volatility import _classify_volatility

    assert _classify_volatility(percentile) == expected


def test_analyze_volatility_returns_insufficient_data_for_empty_candles():
    from app.analysis.volatility import analyze_volatility

    result = analyze_volatility([])

    assert result["candles_analyzed"] == 0
    assert result["current"]["atr"] is None
    assert result["current"]["atr_percentage"] is None
    assert result["current"]["volatility_percentile"] is None
    assert result["current"]["classification"] == "insufficient_data"


@pytest.mark.parametrize("lookback", [0, -1, True, 1.5, "100"])
def test_percentile_rejects_invalid_lookback(lookback):
    from app.analysis.volatility import calculate_volatility_percentile

    with pytest.raises(ValueError):
        calculate_volatility_percentile([1.0, 2.0], lookback=lookback)


@pytest.mark.parametrize(
    "values",
    [
        [1.0, -1.0],
        [1.0, float("nan")],
        [1.0, float("inf")],
        [1.0, True],
    ],
)
def test_percentile_rejects_invalid_atr_percentages(values):
    from app.analysis.volatility import calculate_volatility_percentile

    with pytest.raises(ValueError):
        calculate_volatility_percentile(values, lookback=1)


def test_atr_rejects_missing_timestamps():
    candles = make_candles()
    candles[0]["timestamp"] = None

    with pytest.raises(ValueError):
        calculate_atr(candles, period=3)


def test_atr_rejects_missing_timestamp_after_first_candle():
    candles = make_candles()
    candles[2]["timestamp"] = None

    with pytest.raises(ValueError):
        calculate_atr(candles, period=3)


def test_percentile_uses_midrank_for_equal_values():
    from app.analysis.volatility import calculate_volatility_percentile

    result = calculate_volatility_percentile(
        [5.0, 5.0, 5.0],
        lookback=2,
    )

    assert result == [None, None, 50.0]
