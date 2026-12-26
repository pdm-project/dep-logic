from __future__ import annotations

from typing import TYPE_CHECKING, Any, TypeVar, overload

from dep_logic.markers.base import BaseMarker, EvaluationContext

if TYPE_CHECKING:
    from typing import Self

    from .any import AnyMarker

T = TypeVar("T", bound=BaseMarker)


class EmptyMarker(BaseMarker):
    def __invert__(self) -> AnyMarker:
        from dep_logic.markers.any import AnyMarker

        return AnyMarker()

    @overload
    def __and__(self, other: BaseMarker) -> Self: ...

    @overload
    def __and__(self, other: Any) -> BaseMarker: ...

    def __and__(self, other: Any) -> BaseMarker:
        if not isinstance(other, BaseMarker):
            return NotImplemented
        return self

    __rand__ = __and__

    @overload
    def __or__(self, other: T) -> T: ...

    @overload
    def __or__(self, other: Any) -> BaseMarker: ...

    def __or__(self, other: Any) -> BaseMarker:
        if not isinstance(other, BaseMarker):
            return NotImplemented
        return other

    __ror__ = __or__

    def is_empty(self) -> bool:
        return True

    def evaluate(
        self,
        environment: dict[str, str | set[str]] | None = None,
        context: EvaluationContext = "metadata",
    ) -> bool:
        return False

    def without_extras(self) -> Self:
        return self

    def exclude(self, marker_name: str) -> Self:
        return self

    def only(self, *marker_names: str) -> Self:
        return self

    def __str__(self) -> str:
        return "<empty>"

    def __repr__(self) -> str:
        return "<EmptyMarker>"

    def __hash__(self) -> int:
        return hash("empty")

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BaseMarker):
            return NotImplemented

        return other.is_empty()
