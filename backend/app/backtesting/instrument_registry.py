from app.backtesting.instruments import InstrumentSpec


class InstrumentRegistry:
    """Stores instrument specifications for a particular broker."""

    def __init__(self, broker_name: str):
        if not isinstance(broker_name, str) or not broker_name.strip():
            raise ValueError("Broker name cannot be empty.")

        self.broker_name = broker_name.strip()
        self._instruments: dict[str, InstrumentSpec] = {}

    def register(
        self,
        instrument: InstrumentSpec,
        replace: bool = False,
    ) -> None:
        """Register an instrument specification."""

        if not isinstance(instrument, InstrumentSpec):
            raise TypeError(
                "instrument must be an InstrumentSpec instance."
            )

        symbol = instrument.symbol.strip().upper()

        if symbol in self._instruments and not replace:
            raise ValueError(
                f"{symbol} is already registered with "
                f"{self.broker_name}."
            )

        self._instruments[symbol] = instrument

    def get(self, symbol: str) -> InstrumentSpec:
        """Retrieve an instrument specification."""

        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Symbol cannot be empty.")

        normalized_symbol = symbol.strip().upper()

        try:
            return self._instruments[normalized_symbol]
        except KeyError:
            raise KeyError(
                f"{normalized_symbol} is not registered "
                f"with {self.broker_name}."
            ) from None

    def remove(self, symbol: str) -> None:
        """Remove a registered instrument."""

        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Symbol cannot be empty.")

        normalized_symbol = symbol.strip().upper()

        if normalized_symbol not in self._instruments:
            raise KeyError(
                f"{normalized_symbol} is not registered."
            )

        del self._instruments[normalized_symbol]

    def list_symbols(self) -> list[str]:
        """Return all registered symbols."""

        return sorted(self._instruments.keys())

    def __len__(self) -> int:
        return len(self._instruments)
