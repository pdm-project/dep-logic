# Modified December 2026: preserve implementation-version comparison direction.
from __future__ import annotations

import functools
import operator
import typing as t
from abc import abstractmethod
from dataclasses import dataclass, replace

from packaging.markers import default_environment
from packaging.specifiers import InvalidSpecifier, Specifier
from packaging.version import InvalidVersion, Version

from dep_logic.markers.any import AnyMarker
from dep_logic.markers.base import BaseMarker, EvaluationContext
from dep_logic.markers.empty import EmptyMarker
from dep_logic.specifiers import BaseSpecifier
from dep_logic.specifiers.base import VersionSpecifier
from dep_logic.specifiers.generic import GenericSpecifier
from dep_logic.utils import OrderedSet, get_reflect_op, normalize_name

if t.TYPE_CHECKING:
    from dep_logic.markers.multi import MultiMarker
    from dep_logic.markers.union import MarkerUnion

PYTHON_VERSION_MARKERS = {"python_version", "python_full_version"}
MARKERS_ALLOWING_SET = {"extras", "dependency_groups"}
Operator = t.Callable[[str, str | set[str]], bool]
_operators: dict[str, Operator] = {
    "in": lambda lhs, rhs: lhs in rhs,
    "not in": lambda lhs, rhs: lhs not in rhs,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.ge,
    ">": operator.gt,
}
_invert_ops = {
    "==": "!=",
    "!=": "==",
    "not in": "in",
    "in": "not in",
    "<": ">=",
    "<=": ">",
    ">": "<=",
    ">=": "<",
}


class UndefinedComparison(ValueError):
    pass


class SingleMarker(BaseMarker):
    name: str
    _VERSION_LIKE_MARKER_NAME: t.ClassVar[set[str]] = {
        "python_version",
        "python_full_version",
        "platform_release",
    }

    def without_extras(self) -> BaseMarker:
        return self.exclude("extra")

    def exclude(self, marker_name: str) -> BaseMarker:
        if self.name == marker_name:
            return AnyMarker()

        return self

    def only(self, *marker_names: str) -> BaseMarker:
        if self.name not in marker_names:
            return AnyMarker()

        return self

    def evaluate(
        self,
        environment: dict[str, str | set[str]] | None = None,
        context: EvaluationContext = "metadata",
    ) -> bool:
        current_environment = t.cast("dict[str, str|set[str]]", default_environment())
        if context == "metadata":
            current_environment["extra"] = ""
        elif context == "lock_file":
            current_environment.update(extras=set(), dependency_groups=set())
        if environment:
            current_environment.update(environment)
        if "extra" in current_environment and current_environment["extra"] is None:
            current_environment["extra"] = ""
        # Untagged builds report versions like `3.14.2+`, which PEP 440 doesn't allow
        full_version = current_environment["python_full_version"]
        if isinstance(full_version, str):
            current_environment["python_full_version"] = full_version.removesuffix("+")
        return self._evaluate(current_environment)

    @abstractmethod
    def _evaluate(self, environment: dict[str, str | set[str]]) -> bool:
        raise NotImplementedError


@dataclass(eq=False, slots=True, repr=False)
class MarkerExpression(SingleMarker):
    name: str
    op: str
    value: str
    reversed: bool = False
    _specifier: BaseSpecifier | None = None

    @property
    def is_containment(self) -> bool:
        """Whether the marker is like `"value" in name`. Unlike comparisons, it isn't
        equivalent to the marker with the operands swapped.
        """
        return self.reversed and self.op in ("in", "not in")

    def _key(self) -> tuple[str, str, str, bool]:
        return (
            self.name,
            self.op,
            self.value,
            self.is_containment
            or (self.name == "implementation_version" and self.reversed),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MarkerExpression):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash(self._key())

    @property
    def specifier(self) -> BaseSpecifier:
        if self._specifier is None:
            self._specifier = self._get_specifier()
        return self._specifier

    @classmethod
    def from_specifier(cls, name: str, specifier: BaseSpecifier) -> BaseMarker | None:
        if specifier.is_any():
            return AnyMarker()
        if specifier.is_empty():
            return EmptyMarker()
        if isinstance(specifier, VersionSpecifier):
            if not specifier.is_simple():
                return None
            pkg_specs = specifier.to_specifierset()
            if len(pkg_specs) != 1:
                return None
            pkg_spec = next(iter(pkg_specs))
            pkg_version = pkg_spec.version
            # Appending zeros is only safe when it doesn't change the meaning:
            # `~=3.11` allows 3.12 while `~=3.11.0` doesn't, and `3.*` and `3.9rc1` can't be padded.
            if (
                name == "python_full_version"
                and pkg_spec.operator != "~="
                and pkg_version.replace(".", "").isdigit()
                and (dot_num := pkg_version.count(".")) < 2
            ):
                for _ in range(2 - dot_num):
                    pkg_version += ".0"
            return MarkerExpression(
                name, pkg_spec.operator, pkg_version, _specifier=specifier
            )
        assert isinstance(specifier, GenericSpecifier)
        return MarkerExpression(
            name, specifier.op, specifier.value, _specifier=specifier
        )

    def _get_specifier(self) -> BaseSpecifier:
        if self.is_containment:
            op = "contains" if self.op == "in" else "not contains"
            return GenericSpecifier(op, self.value)
        if self.name not in self._VERSION_LIKE_MARKER_NAME:
            return GenericSpecifier(self.op, self.value)
        if self.name == "platform_release":
            # Membership compares release strings, not normalized versions.
            if self.op in ("in", "not in"):
                return GenericSpecifier(self.op, self.value)
            # Kernel releases aren't always versions: `6.1.0-generic`
            try:
                return self._get_version_specifier()
            except ValueError:
                return GenericSpecifier(self.op, self.value)
        return self._get_version_specifier()

    def _get_version_specifier(self) -> BaseSpecifier:
        from dep_logic.specifiers import parse_version_specifier

        if self.op in ("in", "not in"):
            versions: list[str] = []
            op, glue = ("==", "||") if self.op == "in" else ("!=", ",")
            for part in self.value.replace(",", " ").split():
                splitted = part.split(".")
                if part_num := len(splitted) < 3:
                    if self.name == "python_version":
                        splitted.append("*")
                    else:
                        splitted.extend(["0"] * (3 - part_num))

                versions.append(op + ".".join(splitted))
            return parse_version_specifier(glue.join(versions))
        return parse_version_specifier(f"{self.op}{self.value}")

    def __str__(self) -> str:
        if self.reversed:
            return f'"{self.value}" {get_reflect_op(self.op)} {self.name}'
        return f'{self.name} {self.op} "{self.value}"'

    def __invert__(self) -> BaseMarker:
        if inverted_op := _invert_ops.get(self.op):
            return MarkerExpression(self.name, inverted_op, self.value, self.reversed)
        return _marker_from_specifier(self.name, ~self.specifier, self.reversed)

    def __and__(self, other: t.Any) -> BaseMarker:
        from dep_logic.markers.multi import MultiMarker

        if not isinstance(other, MarkerExpression):
            return NotImplemented
        merged = _merge_single_markers(self, other, MultiMarker)
        if merged is not None:
            return merged

        return MultiMarker(self, other)

    def __or__(self, other: t.Any) -> BaseMarker:
        from dep_logic.markers.union import MarkerUnion

        if not isinstance(other, MarkerExpression):
            return NotImplemented
        merged = _merge_single_markers(self, other, MarkerUnion)
        if merged is not None:
            return merged

        return MarkerUnion(self, other)

    def _evaluate(self, environment: dict[str, str | set[str]]) -> bool:
        if self.name == "extra":
            # Support batch comparison for "extra" markers
            extra = environment["extra"]
            if isinstance(extra, str):
                extra = {extra}
            assert self.op in ("==", "!=")
            value = normalize_name(self.value)
            extra = {normalize_name(v) for v in extra}
            return value in extra if self.op == "==" else value not in extra

        target = environment[self.name]
        if self.reversed:
            lhs, rhs = self.value, target
            oper = _operators.get(get_reflect_op(self.op))
        else:
            assert isinstance(target, str)
            lhs, rhs = target, self.value
            oper = _operators.get(self.op)
        if self.name in MARKERS_ALLOWING_SET:
            lhs = normalize_name(lhs)
            if isinstance(rhs, set):
                rhs = {normalize_name(v) for v in rhs}
            else:
                rhs = normalize_name(rhs)
        if isinstance(rhs, str):
            spec_op = get_reflect_op(self.op) if self.reversed else self.op
            try:
                spec = Specifier(f"{spec_op}{rhs}")
            except InvalidSpecifier:
                pass
            else:
                try:
                    prereleases = (
                        True if self.name == "implementation_version" else None
                    )
                    return spec.contains(Version(lhs), prereleases=prereleases)
                except InvalidVersion:
                    pass

        if oper is None:
            raise UndefinedComparison(f"Undefined comparison {self}")
        return oper(lhs, rhs)


@dataclass(frozen=True, unsafe_hash=True, slots=True, repr=False)
class EqualityMarkerUnion(SingleMarker):
    name: str  # ty:ignore[incompatible-attribute-override]
    values: OrderedSet[str]

    def __str__(self) -> str:
        return " or ".join(f'{self.name} == "{value}"' for value in self.values)

    def __invert__(self) -> BaseMarker:
        return InequalityMultiMarker(self.name, self.values)

    def replace(self, values: OrderedSet[str]) -> BaseMarker:
        if not values:
            return EmptyMarker()
        if len(values) == 1:
            return MarkerExpression(self.name, "==", values.peek())
        return replace(self, values=values)

    @property
    def complexity(self) -> tuple[int, ...]:
        return len(self.values), 1

    def __and__(self, other: t.Any) -> BaseMarker:
        from dep_logic.markers.multi import MultiMarker

        if not isinstance(other, SingleMarker):
            return NotImplemented

        if self.name != other.name:
            return MultiMarker(self, other)
        if isinstance(other, MarkerExpression):
            new_values = OrderedSet([v for v in self.values if v in other.specifier])
            return self.replace(new_values)
        elif isinstance(other, EqualityMarkerUnion):
            new_values = self.values & other.values
            return self.replace(new_values)
        else:
            # intersection with InequalityMarkerUnion will be handled in the other class
            return NotImplemented

    def __or__(self, other: t.Any) -> BaseMarker:
        from dep_logic.markers.union import MarkerUnion

        if not isinstance(other, SingleMarker):
            return NotImplemented

        if self.name != other.name:
            return MarkerUnion(self, other)

        if isinstance(other, MarkerExpression):
            if other.op == "==":
                if other.value in self.values:
                    return self
                return replace(self, values=self.values | {other.value})
            if other.op == "!=":
                if other.value in self.values:
                    return AnyMarker()
                return other
            if all(v in other.specifier for v in self.values):
                return other
            else:
                return MarkerUnion(self, other)
        elif isinstance(other, EqualityMarkerUnion):
            return replace(self, values=self.values | other.values)
        else:
            # intersection with InequalityMarkerUnion will be handled in the other class
            return NotImplemented

    __rand__ = __and__
    __ror__ = __or__

    def _evaluate(self, environment: dict[str, str | set[str]]) -> bool:
        return environment[self.name] in self.values


@dataclass(frozen=True, unsafe_hash=True, slots=True, repr=False)
class InequalityMultiMarker(SingleMarker):
    name: str  # ty:ignore[incompatible-attribute-override]
    values: OrderedSet[str]

    def __str__(self) -> str:
        return " and ".join(f'{self.name} != "{value}"' for value in self.values)

    def __invert__(self) -> BaseMarker:
        return EqualityMarkerUnion(self.name, self.values)

    def replace(self, values: OrderedSet[str]) -> BaseMarker:
        if not values:
            return AnyMarker()
        if len(values) == 1:
            return MarkerExpression(self.name, "!=", values.peek())
        return replace(self, values=values)

    @property
    def complexity(self) -> tuple[int, ...]:
        return len(self.values), 1

    def __and__(self, other: t.Any) -> BaseMarker:
        from dep_logic.markers.multi import MultiMarker

        if not isinstance(other, SingleMarker):
            return NotImplemented
        if self.name != other.name:
            return MultiMarker(self, other)

        if isinstance(other, MarkerExpression):
            if other.op == "==":
                if other.value in self.values:
                    return EmptyMarker()
                return other
            elif other.op == "!=":
                if other.value in self.values:
                    return self
                return replace(self, values=self.values | {other.value})
            elif not any(v in other.specifier for v in self.values):
                return other
            else:
                return MultiMarker(self, other)
        elif isinstance(other, EqualityMarkerUnion):
            new_values = other.values - self.values
            return other.replace(new_values)
        else:
            assert isinstance(other, InequalityMultiMarker)
            return replace(self, values=self.values | other.values)

    def __or__(self, other: t.Any) -> BaseMarker:
        from dep_logic.markers.union import MarkerUnion

        if not isinstance(other, SingleMarker):
            return NotImplemented

        if self.name != other.name:
            return MarkerUnion(self, other)

        if isinstance(other, MarkerExpression):
            new_values = OrderedSet(
                [v for v in self.values if v not in other.specifier]
            )
            return self.replace(new_values)
        elif isinstance(other, EqualityMarkerUnion):
            new_values = self.values - other.values
            return self.replace(new_values)
        else:
            assert isinstance(other, InequalityMultiMarker)
            new_values = self.values & other.values
            return self.replace(new_values)

    __rand__ = __and__
    __ror__ = __or__

    def _evaluate(self, environment: dict[str, str | set[str]]) -> bool:
        return environment[self.name] not in self.values


def _marker_from_specifier(
    name: str, specifier: BaseSpecifier, reversed: bool = False
) -> BaseMarker:
    from dep_logic.markers.union import MarkerUnion
    from dep_logic.specifiers.union import UnionSpecifier

    marker = MarkerExpression.from_specifier(name, specifier)
    if marker is not None:
        if reversed and isinstance(marker, MarkerExpression):
            marker = replace(marker, reversed=True)
        return marker

    if not isinstance(specifier, UnionSpecifier):
        raise TypeError(f"Cannot represent inverted marker for {name!r}")

    markers = [
        _marker_from_specifier(name, item, reversed) for item in specifier.ranges
    ]
    return MarkerUnion.of(*markers)


@functools.cache
def _merge_single_markers(
    marker1: MarkerExpression,
    marker2: MarkerExpression,
    merge_class: type[MultiMarker | MarkerUnion],
) -> BaseMarker | None:
    from dep_logic.markers.multi import MultiMarker
    from dep_logic.markers.union import MarkerUnion

    has_containment = marker1.is_containment or marker2.is_containment
    if {marker1.name, marker2.name} == PYTHON_VERSION_MARKERS and not has_containment:
        return _merge_python_version_single_markers(marker1, marker2, merge_class)

    if marker1.name != marker2.name:
        return None

    if isinstance(marker1.specifier, GenericSpecifier) != isinstance(
        marker2.specifier, GenericSpecifier
    ):
        # String comparison can't be combined with version comparison
        return None

    # "extra" is special because it can have multiple values at the same time.
    # That's why we can only merge two "extra" markers if they have the same value.
    if marker1.name == "extra" and marker1.value != marker2.value:  # type: ignore[attr-defined]
        return None
    # String-based merging does not preserve PEP 440 implementation versions.
    if marker1.name == "implementation_version":
        return None
    try:
        if merge_class is MultiMarker:
            result_specifier = marker1.specifier & marker2.specifier
        else:
            result_specifier = marker1.specifier | marker2.specifier
    except NotImplementedError:
        if marker1.name in SingleMarker._VERSION_LIKE_MARKER_NAME:
            # The values can be merged with versions later
            return None
        if marker1.op == marker2.op == "==" and merge_class is MarkerUnion:
            return EqualityMarkerUnion(
                marker1.name, OrderedSet([marker1.value, marker2.value])
            )
        elif marker1.op == marker2.op == "!=" and merge_class is MultiMarker:
            return InequalityMultiMarker(
                marker1.name, OrderedSet([marker1.value, marker2.value])
            )
        return None
    else:
        if result_specifier == marker1.specifier:
            return marker1
        if result_specifier == marker2.specifier:
            return marker2
        return MarkerExpression.from_specifier(marker1.name, result_specifier)


def _merge_python_version_single_markers(
    marker1: MarkerExpression,
    marker2: MarkerExpression,
    merge_class: type[MultiMarker | MarkerUnion],
) -> BaseMarker | None:
    from dep_logic.markers.multi import MultiMarker

    if marker1.name == "python_version":
        version_marker = marker1
        full_version_marker = marker2
    else:
        version_marker = marker2
        full_version_marker = marker1

    normalized_specifier = _normalize_python_version_specifier(version_marker)

    if merge_class is MultiMarker:
        merged = normalized_specifier & full_version_marker.specifier
    else:
        merged = normalized_specifier | full_version_marker.specifier
    if merged == normalized_specifier:
        # prefer original marker to avoid unnecessary changes
        return version_marker

    return MarkerExpression.from_specifier("python_full_version", merged)


def _normalize_python_version_specifier(marker: MarkerExpression) -> BaseSpecifier:
    from dep_logic.specifiers import parse_version_specifier

    op, value = marker.op, marker.value
    if op in ("in", "not in"):
        # skip this case, so in the following code value must be a dotted version string
        return marker.specifier
    if op in ("<", "<=", ">", ">="):
        try:
            pkg_spec = Specifier(f"{op}{value}")
        except InvalidSpecifier:
            return marker.specifier
        # python_version is only X.Y, so both > '3.7' and >= '3.7.1' are equal to
        # python_full_version >= '3.8'
        ver = Version(pkg_spec.version)
        includes_xy = pkg_spec.contains(f"{ver.major}.{ver.minor}")
        if op in (">", ">="):
            minor = ver.minor if includes_xy else ver.minor + 1
            return parse_version_specifier(f">={ver.major}.{minor}")
        minor = ver.minor + 1 if includes_xy else ver.minor
        return parse_version_specifier(f"<{ver.major}.{minor}")
    splitted = [p.strip() for p in value.split(".")]
    if len(splitted) > 2 or "*" in splitted:
        return marker.specifier
    if op in ("==", "!="):
        splitted.append("*")

    spec = parse_version_specifier(f"{op}{'.'.join(splitted)}")
    return spec
