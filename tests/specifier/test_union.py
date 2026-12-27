import pytest
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from dep_logic.specifiers import (
    RangeSpecifier,
    UnionSpecifier,
    parse_version_specifier,
)


@pytest.mark.parametrize(
    "spec,parsed",
    [
        (
            "!=1.2.3",
            UnionSpecifier(
                (
                    RangeSpecifier(max=Version("1.2.3")),
                    RangeSpecifier(min=Version("1.2.3")),
                )
            ),
        ),
        (
            "!=1.2.*",
            UnionSpecifier(
                (
                    RangeSpecifier(max=Version("1.2.0")),
                    RangeSpecifier(min=Version("1.3.0"), include_min=True),
                )
            ),
        ),
        (
            "!=1!2.*",
            UnionSpecifier(
                (
                    RangeSpecifier(max=Version("1!2.0")),
                    RangeSpecifier(min=Version("1!3.0"), include_min=True),
                )
            ),
        ),
    ],
)
def test_parse_simple_union_specifier(spec: str, parsed: UnionSpecifier) -> None:
    value = parse_version_specifier(spec)
    assert value.is_simple()
    assert value == parsed
    assert str(value) == spec


@pytest.mark.parametrize(
    "spec,expected",
    [
        (">=3,<4||>4", ">=3,!=4"),
        (">=3,<4||>4,<5", ">=3,!=4,<5"),
        ("<4||>4,<5", "!=4,<5"),
        (">=1,<2.0||>=3.0", ">=1,!=2.*"),
    ],
)
def test_simplify_union_with_outer_bounds(spec: str, expected: str) -> None:
    value = parse_version_specifier(spec)
    assert isinstance(value, UnionSpecifier)
    assert value.is_simple()
    assert str(value) == expected
    assert value.to_specifierset() == SpecifierSet(expected)


@pytest.mark.parametrize(
    "spec,expected,version",
    [
        ("!=3.8.0.*,!=3.8", "!=3.8.0.*", "3.8.1"),
        ("<3.7||==3.7.1.*", "!=3.7.0.*,<3.7.2.0", "3.7.1"),
        ("!=1!3.8.0.*,!=1!3.8", "!=1!3.8.0.*", "1!3.8.1"),
    ],
)
def test_simplify_union_with_short_lower_version(
    spec: str, expected: str, version: str
) -> None:
    value = parse_version_specifier(spec)
    assert str(value) == expected
    assert value.contains(version)


@pytest.mark.parametrize(
    "spec,parsed",
    [
        (
            "<3.0||>=3.6",
            UnionSpecifier(
                (
                    RangeSpecifier(max=Version("3.0.0")),
                    RangeSpecifier(min=Version("3.6.0"), include_min=True),
                )
            ),
        ),
        (
            ">=2.7,!=3.0.*,!=3.1.*,!=3.2.*,!=3.3.*,!=3.4.*,!=3.5.*,!=3.6.*",
            UnionSpecifier(
                (
                    RangeSpecifier(
                        min=Version("2.7.0"), max=Version("3.0.0"), include_min=True
                    ),
                    RangeSpecifier(min=Version("3.7.0"), include_min=True),
                )
            ),
        ),
    ],
)
def test_parse_union_specifier(spec: str, parsed: UnionSpecifier) -> None:
    value = parse_version_specifier(spec)
    assert not value.is_simple()
    assert value == parsed


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ("!=2.0", ">=1.0", ">=1.0,!=2.0"),
        ("!=2.0", ">=2.0", ">2.0"),
        ("~=2.7||>=3.6", "==3.3", "<empty>"),
        ("~=2.7||>=3.6", "<3.0", "~=2.7"),
        ("~=2.7||==3.7.*", "<2.8||>=3.6", ">=2.7,<2.8||==3.7.*"),
    ],
)
def test_union_intesection(a: str, b: str, expected: str) -> None:
    assert str(parse_version_specifier(a) & parse_version_specifier(b)) == expected


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ("!=2.0", ">=1.0", ""),
        ("~=2.7||>=3.6", ">=3.0,<3.3", ">=2.7,<3.3||>=3.6"),
        ("~=2.7||>=3.6", ">=3.1,<3.3", "~=2.7||>=3.1,<3.3||>=3.6"),
        ("~=2.7||>=3.6", ">=3.0,<3.3||==3.4.*", ">=2.7,<3.3||==3.4.*||>=3.6"),
        ("~=2.7||>=3.6", "<empty>", "~=2.7||>=3.6"),
        ("~=2.7||>=3.6", "", ""),
    ],
)
def test_union_union(a: str, b: str, expected: str) -> None:
    assert str(parse_version_specifier(a) | parse_version_specifier(b)) == expected


@pytest.mark.parametrize(
    "spec,version,prereleases,expected",
    [
        ("!=1.0", "1.0.post1", None, True),
        ("!=1.0,<2.0", "1.0.post1", None, True),
        ("!=1.0,<2.0", "1.0a1", True, True),
        ("!=1.0", "1.0+local", None, False),
        (">=0.9,!=1.0.*", "1.1a1", True, True),
        (">=0.9,!=1.0.*", "1.0a1", True, False),
        ("!=1.0,!=1.2", "1.0.post1", None, True),
        ("!=1.0,!=1.2", "1.2a1", True, True),
        ("!=1.0,!=1.2", "1.2", None, False),
        (">=0.9,!=1.0,<1.5||>=2.0,!=2.1", "1.0.post1", None, True),
        (">=0.9,!=1.0,<1.5||>=2.0,!=2.1", "2.1.post1", None, True),
        (">=0.9,!=1.0,<1.5||>=2.0,!=2.1", "1.7", None, False),
    ],
)
def test_union_contains(
    spec: str, version: str, prereleases: bool | None, expected: bool
) -> None:
    value = parse_version_specifier(spec)
    assert isinstance(value, UnionSpecifier)
    assert value.contains(version, prereleases) is expected


@pytest.mark.parametrize(
    "spec,version,expected",
    [
        ("<1.0||>=1.0.post1", "1.0", False),
        ("<1.0||>=1.0.post1", "1.0.post1", True),
        ("<1.0.post1||>=2.0", "1.0", True),
        ("<1.0.post1||>=2.0", "1.5", False),
        ("<1.0||>=2.0.post1", "2.0", False),
        ("<1.0||>=2.0.post1", "2.0.post1", True),
    ],
)
def test_union_gap_with_post_release_bound(
    spec: str, version: str, expected: bool
) -> None:
    value = parse_version_specifier(spec)
    assert isinstance(value, UnionSpecifier)
    assert str(value) == spec
    assert value.contains(version) is expected
