"""Modular data source integration interfaces for TREZORA AI.

These abstract base classes decouple the financial engine from specific data sources.
For the hackathon prototype, synthetic demonstration implementations are used.
Future versions can plug in live FX feeds, ERP connectors, banking APIs, or
authoritative regulatory document repositories without modifying core financial logic.
"""
from abc import ABC, abstractmethod
from datetime import date
from typing import Any, Dict, List


class EntityProvider(ABC):
    source_name: str
    is_synthetic: bool = True

    @abstractmethod
    def get_entities(self) -> List[Dict[str, Any]]:
        raise NotImplementedError


class AccountBalanceProvider(ABC):
    source_name: str
    is_synthetic: bool = True

    @abstractmethod
    def get_accounts(self) -> List[Dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_opening_balances(self, as_of_date: date) -> List[Dict[str, Any]]:
        raise NotImplementedError


class CashFlowProvider(ABC):
    source_name: str
    is_synthetic: bool = True

    @abstractmethod
    def get_historical_transactions(self, as_of_date: date, months: int = 12) -> List[Dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_scheduled_cash_flows(self, as_of_date: date) -> List[Dict[str, Any]]:
        raise NotImplementedError


class FXProvider(ABC):
    source_name: str
    is_synthetic: bool = True

    @abstractmethod
    def get_quotes(self, as_of_date: date) -> List[Dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_exposures(self, as_of_date: date) -> List[Dict[str, Any]]:
        raise NotImplementedError


class FundingSourceProvider(ABC):
    source_name: str
    is_synthetic: bool = True

    @abstractmethod
    def get_funding_sources(self) -> List[Dict[str, Any]]:
        raise NotImplementedError


class PolicyProvider(ABC):
    source_name: str
    is_synthetic: bool = True

    @abstractmethod
    def get_policies(self) -> List[Dict[str, Any]]:
        raise NotImplementedError
