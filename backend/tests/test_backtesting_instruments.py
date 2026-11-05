import pytest

from app.backtesting.instruments import InstrumentSpec


@pytest.fixture
def eurusd():
    return InstrumentSpec(
        symbol="EUR/USD",
        asset_class="forex",
        contract_size=100_000,
        tick_size=0.00001,
        price_precision=5,
        min_quantity=0.01,
        max_quantity=100,
        quantity_step=0.01,
        profit_currency="USD",
    )


def test_valid_instrument_creation(eurusd):
    assert eurusd.symbol == "EUR/USD"
    assert eurusd.asset_class == "forex"
    assert eurusd.contract_size == 100_000


def test_normalize_quantity(eurusd):
    assert eurusd.normalize_quantity(0.157) == 0.15


def test_normalize_exact_quantity(eurusd):
    assert eurusd.normalize_quantity(0.25) == 0.25


def test_reject_quantity_below_minimum(eurusd):
    with pytest.raises(ValueError):
        eurusd.normalize_quantity(0.001)


def test_reject_quantity_above_maximum(eurusd):
    with pytest.raises(ValueError):
        eurusd.normalize_quantity(101)


def test_reject_invalid_contract_size():
    with pytest.raises(ValueError):
        InstrumentSpec(
            symbol="EUR/USD",
            asset_class="forex",
            contract_size=0,
            tick_size=0.00001,
            price_precision=5,
            min_quantity=0.01,
            max_quantity=100,
            quantity_step=0.01,
            profit_currency="USD",
        )


def test_validate_price(eurusd):
    assert eurusd.validate_price(1.105678) == 1.10568


def test_reject_invalid_price(eurusd):
    with pytest.raises(ValueError):
        eurusd.validate_price(0)
