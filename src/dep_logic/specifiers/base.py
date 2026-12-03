from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from packaging.specifiers import SpecifierSet
from packaging.version import Version

UnparsedVersion = Version | str


class InvalidSpecifier(ValueError):
    pass


class BaseSpecifier(ABC):
    @abstractmethod
    def __str__(self) -> str:
        """
        Returns the str representation of this Specifier-like object. This
        should be representative of the Specifier itself.
        """

    @abstractmethod
    def __and__(self, other: Any) -> BaseSpecifier:
        raise NotImplementedError

    @abstractmethod
    def __or__(self, other: Any) -> BaseSpecifier:
        raise NotImplementedError

    @abstractmethod
    def __invert__(self) -> BaseSpecifier:
        raise NotImplementedError

    def is_simple(self) -> bool:
        return False

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self}>"

    def is_empty(self) -> bool:
        return False

    def is_any(self) -> bool:
        return False

    @abstractmethod
    def __contains__(self, value: str, /) -> bool:
        raise NotImplementedError


class VersionSpecifier(BaseSpecifier):
    @abstractmethod
    def contains(
        self, version: UnparsedVersion, prereleases: bool | None = None
    ) -> bool:
        raise NotImplementedError

    @property
    @abstractmethod
    def num_parts(self) -> int:
        raise NotImplementedError

    def __contains__(self, version: UnparsedVersion) -> bool:
        return self.contains(version)

    @abstractmethod
    def to_specifierset(self) -> SpecifierSet:
        """Convert to a packaging.specifiers.SpecifierSet object."""
        raise NotImplementedError
