import pytest

from app.backtesting.instruments import InstrumentSpec
from app.backtesting.instrument_registry import InstrumentRegistry


@pytest.fixture
def registry():
    return InstrumentRegistry("Test Broker")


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


def test_registry_creation(registry):
    assert registry.broker_name == "Test Broker"
    assert len(registry) == 0


def test_register_instrument(registry, eurusd):
    registry.register(eurusd)

    assert len(registry) == 1
    assert registry.get("EUR/USD") == eurusd


def test_symbol_lookup_is_case_insensitive(registry, eurusd):
    registry.register(eurusd)

    assert registry.get("eur/usd") == eurusd


def test_duplicate_registration_rejected(registry, eurusd):
    registry.register(eurusd)

    with pytest.raises(ValueError):
        registry.register(eurusd)


def test_registration_can_be_replaced(registry, eurusd):
    registry.register(eurusd)

    replacement = InstrumentSpec(
        symbol="EUR/USD",
        asset_class="forex",
        contract_size=100_000,
        tick_size=0.00001,
        price_precision=5,
        min_quantity=0.1,
        max_quantity=50,
        quantity_step=0.1,
        profit_currency="USD",
    )

    registry.register(replacement, replace=True)

    assert registry.get("EUR/USD") == replacement


def test_unknown_instrument_rejected(registry):
    with pytest.raises(KeyError):
        registry.get("GBP/USD")


def test_remove_instrument(registry, eurusd):
    registry.register(eurusd)
    registry.remove("EUR/USD")

    assert len(registry) == 0


def test_list_symbols(registry, eurusd):
    registry.register(eurusd)

    assert registry.list_symbols() == ["EUR/USD"]
