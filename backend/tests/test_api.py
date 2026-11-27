from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def make_candles(count=30):
    """Create valid, chronologically ordered candles for API tests."""
    candles = []
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    price = 1.1000

    for i in range(count):
        open_price = price
        close_price = price + (0.0001 if i % 2 == 0 else -0.00005)

        candles.append({
            "timestamp": (
                start + timedelta(minutes=15 * i)
            ).isoformat(),
            "open": open_price,
            "high": max(open_price, close_price) + 0.0002,
            "low": min(open_price, close_price) - 0.0002,
            "close": close_price,
            "volume": 100,
        })

        price = close_price

    return candles


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["application"] == "Astra Market Intelligence"


def test_backtesting_instruments_endpoint():
    response = client.get("/api/backtesting/instruments")

    assert response.status_code == 200

    data = response.json()

    assert data["broker"] == "Deriv MT5 Standard"
    assert data["account_type"] == "MT5 Standard"
    assert data["account_currency"] == "USD"
    assert data["count"] == 4

    symbols = {
        instrument["symbol"]
        for instrument in data["instruments"]
    }

    assert symbols == {
        "EURUSD",
        "GBPUSD",
        "USDJPY",
        "EURJPY",
    }


def test_backtesting_instruments_returns_correct_contract_specs():
    response = client.get("/api/backtesting/instruments")

    assert response.status_code == 200

    instruments = {
        instrument["symbol"]: instrument
        for instrument in response.json()["instruments"]
    }

    eurusd = instruments["EURUSD"]

    assert eurusd["contract_size"] == 100_000
    assert eurusd["min_quantity"] == 0.01
    assert eurusd["max_quantity"] == 50
    assert eurusd["quantity_step"] == 0.01
    assert eurusd["profit_currency"] == "USD"
    assert eurusd["margin_currency"] == "EUR"
    assert eurusd["swap_long"] == -11.42
    assert eurusd["swap_short"] == 2.66
    assert eurusd["triple_swap_day"] == "Wednesday"
    assert eurusd["tick_size_verified"] is False

    eurjpy = instruments["EURJPY"]

    assert eurjpy["max_quantity"] == 20
    assert eurjpy["volume_limit"] == 40
    assert eurjpy["profit_currency"] == "JPY"
    assert eurjpy["margin_currency"] == "EUR"


def test_demo_candles_returns_simulated_data():
    response = client.get("/api/demo/candles")

    assert response.status_code == 200

    data = response.json()

    assert data["symbol"] == "DEMO_EURUSD"
    assert data["timeframe"] == "M15"
    assert data["data_source"] == "SIMULATED_DEMO_NOT_MARKET_DATA"
    assert "fictional" in data["warning"].lower()
    assert len(data["candles"]) == 120


def test_demo_candles_respects_count_and_timeframe():
    response = client.get(
        "/api/demo/candles",
        params={"count": 40, "timeframe": "H1"},
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data["candles"]) == 40
    assert data["timeframe"] == "H1"


@pytest.mark.parametrize("count", [29, 501])
def test_demo_candles_rejects_count_outside_allowed_range(count):
    response = client.get(
        "/api/demo/candles",
        params={"count": count},
    )

    assert response.status_code == 422


def test_demo_candles_rejects_unsupported_timeframe():
    response = client.get(
        "/api/demo/candles",
        params={"timeframe": "M5"},
    )

    assert response.status_code == 422


def test_structure_analysis_returns_expected_fields():
    response = client.post(
        "/api/analyze/structure",
        json={
            "symbol": "eurusd",
            "timeframe": "M15",
            "candles": make_candles(),
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["symbol"] == "EURUSD"
    assert data["timeframe"] == "M15"
    assert data["data_source"] == "CLIENT_SUPPLIED"
    assert data["analysis_status"] == "completed"
    assert "not trade recommendations" in data["warning"]

    assert data["candles_analyzed"] == 30
    assert "current_structural_direction" in data
    assert "market_structure_classification" in data
    assert "swings" in data
    assert "events" in data
    assert "liquidity_levels" in data
    assert "structure_details" in data


def test_structure_analysis_rejects_too_few_candles():
    response = client.post(
        "/api/analyze/structure",
        json={
            "symbol": "EURUSD",
            "timeframe": "M15",
            "candles": make_candles(9),
        },
    )

    assert response.status_code == 422


def test_structure_analysis_rejects_unsupported_timeframe():
    response = client.post(
        "/api/analyze/structure",
        json={
            "symbol": "EURUSD",
            "timeframe": "M5",
            "candles": make_candles(),
        },
    )

    assert response.status_code == 422


def test_structure_analysis_rejects_empty_symbol():
    response = client.post(
        "/api/analyze/structure",
        json={
            "symbol": "",
            "timeframe": "M15",
            "candles": make_candles(),
        },
    )

    assert response.status_code == 422


def test_structure_analysis_rejects_candles_out_of_order():
    candles = make_candles()

    candles[1]["timestamp"], candles[2]["timestamp"] = (
        candles[2]["timestamp"],
        candles[1]["timestamp"],
    )

    response = client.post(
        "/api/analyze/structure",
        json={
            "symbol": "EURUSD",
            "timeframe": "M15",
            "candles": candles,
        },
    )

    assert response.status_code == 422


def test_structure_analysis_rejects_invalid_candle_high():
    candles = make_candles()
    candles[0]["high"] = 0.5

    response = client.post(
        "/api/analyze/structure",
        json={
            "symbol": "EURUSD",
            "timeframe": "M15",
            "candles": candles,
        },
    )

    assert response.status_code == 422


def test_structure_analysis_rejects_negative_volume():
    candles = make_candles()
    candles[0]["volume"] = -1

    response = client.post(
        "/api/analyze/structure",
        json={
            "symbol": "EURUSD",
            "timeframe": "M15",
            "candles": candles,
        },
    )

    assert response.status_code == 422


def make_multi_timeframe_payload():
    """Create valid candle data for all four timeframes."""

    return {
        "symbol": "EURUSD",
        "timeframe_data": {
            "1D": make_candles(30),
            "4H": make_candles(30),
            "1H": make_candles(30),
            "15M": make_candles(30),
        },
    }


def test_multi_timeframe_analysis_returns_expected_fields():
    response = client.post(
        "/api/analyze/multi-timeframe",
        json=make_multi_timeframe_payload(),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["symbol"] == "EURUSD"
    assert data["data_source"] == "CLIENT_SUPPLIED"
    assert data["analysis_status"] == "completed"

    # Internal structure fields.
    assert "timeframe_directions" in data
    assert "higher_timeframe_bias" in data
    assert "alignment" in data
    assert "insufficient_timeframes" in data
    assert "timeframe_analyses" in data

    assert set(data["timeframe_directions"]) == {
        "1D", "4H", "1H", "15M"
    }

    # Major structure fields.
    assert "major_timeframe_directions" in data
    assert "major_higher_timeframe_bias" in data
    assert "major_alignment" in data
    assert "major_insufficient_timeframes" in data
    assert "major_timeframe_analyses" in data

    assert set(data["major_timeframe_directions"]) == {
        "1D", "4H", "1H", "15M"
    }

    assert set(data["major_timeframe_analyses"]) == {
        "1D", "4H", "1H", "15M"
    }

    # Internal-versus-major comparison.
    assert "internal_major_alignment" in data

    assert set(data["internal_major_alignment"]) == {
        "1D", "4H", "1H", "15M"
    }


def test_multi_timeframe_analysis_rejects_missing_timeframe():
    payload = make_multi_timeframe_payload()
    del payload["timeframe_data"]["15M"]

    response = client.post(
        "/api/analyze/multi-timeframe",
        json=payload,
    )

    assert response.status_code == 422


def test_multi_timeframe_analysis_rejects_too_few_candles():
    payload = make_multi_timeframe_payload()
    payload["timeframe_data"]["1H"] = make_candles(9)

    response = client.post(
        "/api/analyze/multi-timeframe",
        json=payload,
    )

    assert response.status_code == 422


def test_multi_timeframe_analysis_rejects_invalid_timeframe():
    payload = make_multi_timeframe_payload()
    payload["timeframe_data"]["5M"] = make_candles(30)

    response = client.post(
        "/api/analyze/multi-timeframe",
        json=payload,
    )

    assert response.status_code == 422


def test_multi_timeframe_analysis_rejects_unordered_candles():
    payload = make_multi_timeframe_payload()

    candles = payload["timeframe_data"]["4H"]

    candles[1]["timestamp"], candles[2]["timestamp"] = (
        candles[2]["timestamp"],
        candles[1]["timestamp"],
    )

    response = client.post(
        "/api/analyze/multi-timeframe",
        json=payload,
    )

    assert response.status_code == 422


def test_live_multi_timeframe_analysis_fetches_all_timeframes(
    monkeypatch,
):
    from app import main

    calls = []

    def fake_fetch_candles(symbol, timeframe, count):
        calls.append(timeframe)

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "data_source": "TWELVE_DATA",
            "candles": make_candles(30),
        }

    def fake_analyze_multiple_timeframes(timeframe_data):
        assert set(timeframe_data) == {
            "1D", "4H", "1H", "15M"
        }

        return {
            # Internal structure.
            "timeframe_directions": {
                "1D": "bullish",
                "4H": "bullish",
                "1H": "bullish",
                "15M": "bullish",
            },
            "higher_timeframe_bias": "bullish",
            "alignment": "fully_aligned",
            "insufficient_timeframes": [],
            "timeframe_analyses": {},

            # Major structure.
            "major_timeframe_directions": {
                "1D": "bearish",
                "4H": "bearish",
                "1H": "bearish",
                "15M": "bearish",
            },
            "major_higher_timeframe_bias": "bearish",
            "major_alignment": "fully_aligned",
            "major_insufficient_timeframes": [],
            "major_timeframe_analyses": {},

            # Internal-versus-major comparison.
            "internal_major_alignment": {
                "1D": "conflicting",
                "4H": "conflicting",
                "1H": "conflicting",
                "15M": "conflicting",
            },
        }

    monkeypatch.setattr(
        main,
        "fetch_candles",
        fake_fetch_candles,
    )

    monkeypatch.setattr(
        main,
        "analyze_multiple_timeframes",
        fake_analyze_multiple_timeframes,
    )

    response = client.get(
        "/api/market/analyze/multi-timeframe",
        params={"symbol": "EUR/USD"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["symbol"] == "EUR/USD"
    assert data["data_source"] == "TWELVE_DATA"
    assert data["analysis_status"] == "completed"

    # Internal structure response.
    assert data["higher_timeframe_bias"] == "bullish"
    assert data["alignment"] == "fully_aligned"

    # Major structure response.
    assert data["major_higher_timeframe_bias"] == "bearish"
    assert data["major_alignment"] == "fully_aligned"

    assert set(data["major_timeframe_directions"]) == {
        "1D", "4H", "1H", "15M"
    }

    assert all(
        value == "conflicting"
        for value in data["internal_major_alignment"].values()
    )

    assert set(calls) == {"1D", "H4", "H1", "M15"}

    assert data["candles_fetched"] == {
        "1D": 30,
        "4H": 30,
        "1H": 30,
        "15M": 30,
    }


def test_support_resistance_analysis_returns_expected_fields():
    response = client.post(
        "/api/analyze/support-resistance",
        json={
            "symbol": "eurusd",
            "timeframe": "M15",
            "candles": make_candles(30),
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["symbol"] == "EURUSD"
    assert data["timeframe"] == "M15"
    assert data["data_source"] == "CLIENT_SUPPLIED"
    assert data["analysis_status"] == "completed"

    assert data["candles_analyzed"] == 30
    assert "total_zones" in data
    assert "support_zones" in data
    assert "resistance_zones" in data
    assert "zones" in data


def test_support_resistance_analysis_rejects_too_few_candles():
    response = client.post(
        "/api/analyze/support-resistance",
        json={
            "symbol": "EURUSD",
            "timeframe": "M15",
            "candles": make_candles(9),
        },
    )

    assert response.status_code == 422


def test_support_resistance_analysis_rejects_invalid_tolerance():
    response = client.post(
        "/api/analyze/support-resistance",
        json={
            "symbol": "EURUSD",
            "timeframe": "M15",
            "candles": make_candles(30),
            "tolerance_pct": 1,
        },
    )

    assert response.status_code == 422


def test_support_resistance_analysis_rejects_unsupported_timeframe():
    response = client.post(
        "/api/analyze/support-resistance",
        json={
            "symbol": "EURUSD",
            "timeframe": "M5",
            "candles": make_candles(30),
        },
    )

    assert response.status_code == 422


def test_support_resistance_analysis_rejects_unordered_candles():
    candles = make_candles(30)

    candles[1]["timestamp"], candles[2]["timestamp"] = (
        candles[2]["timestamp"],
        candles[1]["timestamp"],
    )

    response = client.post(
        "/api/analyze/support-resistance",
        json={
            "symbol": "EURUSD",
            "timeframe": "M15",
            "candles": candles,
        },
    )

    assert response.status_code == 422


def make_trade_setup_payload():
    return {
        "symbol": "EURUSD",
        "timeframe_data": {
            "1D": make_candles(30),
            "4H": make_candles(30),
            "1H": make_candles(30),
            "15M": make_candles(30),
        },
    }


def test_trade_setup_endpoint_returns_expected_fields():
    response = client.post(
        "/api/analyze/trade-setup",
        json=make_trade_setup_payload(),
    )

    assert response.status_code == 200

    data = response.json()

    assert data["symbol"] == "EURUSD"
    assert data["data_source"] == "CLIENT_SUPPLIED"
    assert data["analysis_status"] == "completed"

    assert "current_price" in data
    assert "multi_timeframe_analysis" in data
    assert "support_resistance_analysis" in data
    assert "trade_setup_analysis" in data

    # Confirm major analysis is also included.
    multi_timeframe = data["multi_timeframe_analysis"]

    assert "major_higher_timeframe_bias" in multi_timeframe
    assert "major_alignment" in multi_timeframe
    assert "internal_major_alignment" in multi_timeframe

    trade_result = data["trade_setup_analysis"]

    assert "setup_found" in trade_result
    assert "status" in trade_result
    assert "reason" in trade_result


def test_trade_setup_endpoint_rejects_missing_timeframe():
    payload = make_trade_setup_payload()
    del payload["timeframe_data"]["15M"]

    response = client.post(
        "/api/analyze/trade-setup",
        json=payload,
    )

    assert response.status_code == 422


def test_trade_setup_endpoint_rejects_invalid_risk_reward():
    payload = make_trade_setup_payload()
    payload["min_risk_reward"] = 0

    response = client.post(
        "/api/analyze/trade-setup",
        json=payload,
    )

    assert response.status_code == 422


def test_trade_setup_endpoint_rejects_insufficient_candles():
    payload = make_trade_setup_payload()
    payload["timeframe_data"]["15M"] = make_candles(9)

    response = client.post(
        "/api/analyze/trade-setup",
        json=payload,
    )

    assert response.status_code == 422