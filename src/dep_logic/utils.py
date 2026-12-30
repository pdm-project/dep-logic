from __future__ import annotations

import functools
import re
from collections.abc import Iterable, Iterator, Sequence
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Any, Protocol, TypeVar, overload

_prefix_regex = re.compile(r"^([0-9]+)((?:a|b|c|rc)[0-9]+)$")

if TYPE_CHECKING:
    from dep_logic.markers.base import BaseMarker


class Ident(Protocol):
    def __hash__(self) -> int: ...

    def __eq__(self, __value: object, /) -> bool: ...


T = TypeVar("T", bound=Ident)
V = TypeVar("V")


def version_split(version: str) -> list[str]:
    result: list[str] = []
    for item in version.split("."):
        match = _prefix_regex.search(item)
        if match:
            result.extend(match.groups())
        else:
            result.append(item)
    return result


def is_not_suffix(segment: str) -> bool:
    return not segment.startswith(("dev", "a", "b", "rc", "post"))


def flatten_items(items: Iterable[T], flatten_cls: type[Iterable[T]]) -> list[T]:
    flattened: list[T] = []
    for item in items:
        if isinstance(item, flatten_cls):
            for subitem in flatten_items(item, flatten_cls):
                if subitem not in flattened:
                    flattened.append(subitem)
        elif item not in flattened:
            flattened.append(item)
    return flattened


def first_different_index(
    iterable1: Iterable[object], iterable2: Iterable[object]
) -> int:
    index = 0
    for index, (item1, item2) in enumerate(zip(iterable1, iterable2)):
        if item1 != item2:
            return index
    return index + 1


def pad_zeros(parts: list[int], to_length: int) -> list[int]:
    if len(parts) >= to_length:
        return parts
    return parts + [0] * (to_length - len(parts))


def _distribute(groups: Iterable[Sequence[T]]) -> Iterable[Sequence[T]]:
    """Distribute one normal form over the other, skipping redundant terms.

    This is `itertools.product(*groups)`, except that a term already containing an
    item of the next group is kept as is. Extending it with the other items would only
    give terms implied by it, since `a or (a and b)` and `a and (a or b)` are both just
    `a`. Groups often share items, so the plain product is needlessly huge.
    """
    # Use dict for deterministic order
    terms: dict[frozenset[T], tuple[T, ...]] = {frozenset(): ()}
    for group in groups:
        expanded: dict[frozenset[T], tuple[T, ...]] = {}
        for key, term in terms.items():
            if key.isdisjoint(group):
                for item in group:
                    expanded.setdefault(key | {item}, (*term, item))
            else:
                expanded.setdefault(key, term)
        terms = expanded
    return terms.values()


@functools.cache
def cnf(marker: BaseMarker) -> BaseMarker:
    """Transforms the marker into CNF (conjunctive normal form)."""
    from dep_logic.markers.multi import MultiMarker
    from dep_logic.markers.union import MarkerUnion

    if isinstance(marker, MarkerUnion):
        cnf_markers = [cnf(m) for m in marker.markers]
        sub_marker_lists = [
            m.markers if isinstance(m, MultiMarker) else [m] for m in cnf_markers
        ]
        return MultiMarker.of(
            *[MarkerUnion.of(*c) for c in _distribute(sub_marker_lists)]
        )

    if isinstance(marker, MultiMarker):
        return MultiMarker.of(*[cnf(m) for m in marker.markers])

    return marker


@functools.cache
def dnf(marker: BaseMarker) -> BaseMarker:
    """Transforms the marker into DNF (disjunctive normal form)."""
    from dep_logic.markers.multi import MultiMarker
    from dep_logic.markers.union import MarkerUnion

    if isinstance(marker, MultiMarker):
        dnf_markers = [dnf(m) for m in marker.markers]
        sub_marker_lists = [
            m.markers if isinstance(m, MarkerUnion) else [m] for m in dnf_markers
        ]
        return MarkerUnion.of(
            *[MultiMarker.of(*c) for c in _distribute(sub_marker_lists)]
        )

    if isinstance(marker, MarkerUnion):
        return MarkerUnion.of(*[dnf(m) for m in marker.markers])

    return marker


def intersection(*markers: BaseMarker) -> BaseMarker:
    from dep_logic.markers.multi import MultiMarker

    return dnf(MultiMarker(*markers))


def union(*markers: BaseMarker) -> BaseMarker:
    from dep_logic.markers.multi import MultiMarker
    from dep_logic.markers.union import MarkerUnion

    # Empty markers add nothing to the union, but the unnormalized candidate below
    # would keep them.
    markers = tuple(m for m in markers if not m.is_empty()) or markers[:1]

    # Sometimes normalization makes it more complicate instead of simple
    # -> choose candidate with the least complexity
    unnormalized: BaseMarker = MarkerUnion(*markers)
    while (
        isinstance(unnormalized, (MultiMarker, MarkerUnion))
        and len(unnormalized.markers) == 1
    ):
        unnormalized = unnormalized.markers[0]

    conjunction = cnf(unnormalized)
    if not isinstance(conjunction, MultiMarker):
        return conjunction

    disjunction = dnf(conjunction)
    if not isinstance(disjunction, MarkerUnion):
        return disjunction

    return min(disjunction, conjunction, unnormalized, key=lambda x: x.complexity)


_op_reflect_map = {
    "<": ">",
    "<=": ">=",
    ">": "<",
    ">=": "<=",
    "==": "==",
    "!=": "!=",
    "===": "===",
    "~=": "~=",
    "in": "in",
    "not in": "not in",
}


def get_reflect_op(op: str) -> str:
    return _op_reflect_map[op]


class OrderedSet(AbstractSet[T]):
    def __init__(self, iterable: Iterable[T]) -> None:
        self._data: dict[T, None] = dict.fromkeys(iterable)

    def __hash__(self) -> int:
        return self._hash()

    def __contains__(self, obj: object) -> bool:
        return obj in self._data

    def __iter__(self) -> Iterator[T]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def peek(self) -> T:
        return next(iter(self._data))

    if TYPE_CHECKING:
        S = TypeVar("S", bound=Ident)

        def __sub__(self, other: AbstractSet[Any]) -> OrderedSet[T]: ...

        def __and__(self, other: AbstractSet[Any]) -> OrderedSet[T]: ...

        @overload
        def __or__(self, other: AbstractSet[T]) -> OrderedSet[T]: ...

        @overload
        def __or__(self, other: AbstractSet[S]) -> OrderedSet[T | S]: ...

        def __or__(self, other: AbstractSet[Any]) -> OrderedSet[Any]: ...


def normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def quote(value: str) -> str:
    """Quote a marker value, which has no escapes and never contains both quotes."""
    return f"'{value}'" if '"' in value else f'"{value}"'
