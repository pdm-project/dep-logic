import pytest

from dep_logic.specifiers import AnySpecifier, EmptySpecifier, parse_version_specifier


@pytest.mark.parametrize("prereleases", [None, True, False])
@pytest.mark.parametrize("version", ["1.0", "1.0a1"])
def test_empty_specifier_contains_no_version(
    version: str, prereleases: bool | None
) -> None:
    spec = parse_version_specifier(">1") & parse_version_specifier("<1")

    assert isinstance(spec, EmptySpecifier)
    assert not spec.contains(version, prereleases)


@pytest.mark.parametrize("prereleases", [None, True, False])
@pytest.mark.parametrize("version", ["1.0", "1.0a1"])
def test_any_specifier_contains_the_same_versions_as_an_unbounded_range(
    version: str, prereleases: bool | None
) -> None:
    spec = ~EmptySpecifier()
    unbounded = parse_version_specifier("")

    assert isinstance(spec, AnySpecifier)
    assert spec == unbounded
    assert spec.contains(version, prereleases) is unbounded.contains(
        version, prereleases
    )
