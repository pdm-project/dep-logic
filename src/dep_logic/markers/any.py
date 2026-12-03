from __future__ import annotations

from typing import TYPE_CHECKING, Any, TypeVar, overload

from dep_logic.markers.base import BaseMarker, EvaluationContext

if TYPE_CHECKING:
    from typing import Self

    from .empty import EmptyMarker

T = TypeVar("T", bound=BaseMarker)


class AnyMarker(BaseMarker):
    def __invert__(self) -> EmptyMarker:
        from dep_logic.markers.empty import EmptyMarker

        return EmptyMarker()

    @overload
    def __and__(self, other: T) -> T: ...

    @overload
    def __and__(self, other: Any) -> BaseMarker: ...

    def __and__(self, other: Any) -> BaseMarker:
        if not isinstance(other, BaseMarker):
            return NotImplemented
        return other

    __rand__ = __and__

    @overload
    def __or__(self, other: BaseMarker) -> Self: ...

    @overload
    def __or__(self, other: Any) -> BaseMarker: ...

    def __or__(self, other: Any) -> BaseMarker:
        if not isinstance(other, BaseMarker):
            return NotImplemented
        return self

    __ror__ = __or__

    def is_any(self) -> bool:
        return True

    def evaluate(
        self,
        environment: dict[str, str | set[str]] | None = None,
        context: EvaluationContext = "metadata",
    ):
        return True

    def without_extras(self) -> Self:
        return self

    def exclude(self, marker_name: str) -> Self:
        return self

    def only(self, *marker_names: str) -> Self:
        return self

    def __str__(self) -> str:
        return ""

    def __repr__(self) -> str:
        return "<AnyMarker>"

    def __hash__(self) -> int:
        return hash("any")

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BaseMarker):
            return NotImplemented

        return other.is_any()
