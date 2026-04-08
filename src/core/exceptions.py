class TradingBotError(Exception):
    """Base exception for the trading bot."""


class ConfigError(TradingBotError):
    """Configuration error."""


class ExchangeError(TradingBotError):
    """Exchange connectivity or API error."""


class RiskLimitError(TradingBotError):
    """Risk limit breached."""


class InsufficientFundsError(TradingBotError):
    """Insufficient funds for order."""


class OrderError(TradingBotError):
    """Order placement or management error."""


class KillSwitchActiveError(TradingBotError):
    """Operation rejected because kill switch is active."""
