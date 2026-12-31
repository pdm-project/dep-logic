from __future__ import annotations

import os

import pytest

from dep_logic.markers import parse_marker


@pytest.mark.parametrize(
    ("marker_string", "environment", "expected"),
    [
        (f"os_name == '{os.name}'", None, True),
        ("os_name == 'foo'", {"os_name": "foo"}, True),
        ("os_name == 'foo'", {"os_name": "bar"}, False),
        ("'2.7' in python_version", {"python_version": "2.7.5"}, True),
        ("'2.7' not in python_version", {"python_version": "2.7"}, False),
        (
            "os_name == 'foo' and python_version ~= '2.7.0'",
            {"os_name": "foo", "python_version": "2.7.6"},
            True,
        ),
        (
            "python_version ~= '2.7.0' and (os_name == 'foo' or os_name == 'bar')",
            {"os_name": "foo", "python_version": "2.7.4"},
            True,
        ),
        (
            "python_version ~= '2.7.0' and (os_name == 'foo' or os_name == 'bar')",
            {"os_name": "bar", "python_version": "2.7.4"},
            True,
        ),
        (
            "python_version ~= '2.7.0' and (os_name == 'foo' or os_name == 'bar')",
            {"os_name": "other", "python_version": "2.7.4"},
            False,
        ),
        ("extra == 'security'", {"extra": "quux"}, False),
        ("extra == 'security'", {"extra": "security"}, True),
        ("extra == 'SECURITY'", {"extra": "security"}, True),
        ("extra == 'security'", {"extra": "SECURITY"}, True),
        ("extra == 'pep-685-norm'", {"extra": "PEP_685...norm"}, True),
        (
            "extra == 'Different.punctuation..is...equal'",
            {"extra": "different__punctuation_is_EQUAL"},
            True,
        ),
    ],
)
def test_evaluates(
    marker_string: str, environment: dict[str, str | set[str]], expected: bool
) -> None:
    assert parse_marker(marker_string).evaluate(environment) == expected


@pytest.mark.parametrize(
    ("op", "expected_312", "expected_308"),
    [
        ("<", True, False),
        ("<=", True, False),
        (">", False, True),
        (">=", False, True),
    ],
)
def test_evaluates_reversed_version_comparison(
    op: str, expected_312: bool, expected_308: bool
) -> None:
    marker = parse_marker(f'"3.10" {op} python_version')

    assert marker.evaluate({"python_version": "3.12"}) == expected_312
    assert marker.evaluate({"python_version": "3.8"}) == expected_308


@pytest.mark.parametrize(
    ("marker_string", "environment", "expected"),
    [
        (f"os.name == '{os.name}'", None, True),
        ("sys.platform == 'win32'", {"sys_platform": "linux2"}, False),
        ("platform.version in 'Ubuntu'", {"platform_version": "#39"}, False),
        ("platform.machine=='x86_64'", {"platform_machine": "x86_64"}, True),
        (
            "platform.python_implementation=='Jython'",
            {"platform_python_implementation": "CPython"},
            False,
        ),
        (
            "python_version == '2.5' and platform.python_implementation!= 'Jython'",
            {"python_version": "2.7"},
            False,
        ),
        (
            (
                "platform_machine in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            {"platform_machine": "foo"},
            False,
        ),
        (
            (
                "platform_machine in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            {"platform_machine": "x86_64"},
            True,
        ),
        (
            (
                "platform_machine not in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            {"platform_machine": "foo"},
            True,
        ),
        (
            (
                "platform_machine not in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            {"platform_machine": "x86_64"},
            False,
        ),
        ("platform_release >= '6'", {"platform_release": "6.1-foobar"}, True),
        # extras
        # single extra
        ("extra != 'security'", {"extra": "quux"}, True),
        ("extra != 'security'", {"extra": "security"}, False),
        ("extra != 'security'", {}, True),
        ("extra != 'security'", {"platform_machine": "x86_64"}, True),
        # normalization
        ("extra == 'Security.1'", {"extra": "security-1"}, True),
        ("extra == 'a'", {}, False),
        ("extra != 'a'", {}, True),
        ("extra == 'a' and extra == 'b'", {}, False),
        ("extra == 'a' or extra == 'b'", {}, False),
        ("extra != 'a' and extra != 'b'", {}, True),
        ("extra != 'a' or extra != 'b'", {}, True),
        ("extra != 'a' and extra == 'b'", {}, False),
        ("extra != 'a' or extra == 'b'", {}, True),
        # multiple extras
        ("extra == 'a'", {"extra": ("a", "b")}, True),
        ("extra == 'a'", {"extra": ("b", "c")}, False),
        ("extra != 'a'", {"extra": ("a", "b")}, False),
        ("extra != 'a'", {"extra": ("b", "c")}, True),
        ("extra == 'a' and extra == 'b'", {"extra": ("a", "b", "c")}, True),
        ("extra == 'a' and extra == 'b'", {"extra": ("a", "c")}, False),
        ("extra == 'a' or extra == 'b'", {"extra": ("a", "c")}, True),
        ("extra == 'a' or extra == 'b'", {"extra": ("b", "c")}, True),
        ("extra == 'a' or extra == 'b'", {"extra": ("c", "d")}, False),
        ("extra != 'a' and extra != 'b'", {"extra": ("a", "c")}, False),
        ("extra != 'a' and extra != 'b'", {"extra": ("b", "c")}, False),
        ("extra != 'a' and extra != 'b'", {"extra": ("c", "d")}, True),
        ("extra != 'a' or extra != 'b'", {"extra": ("a", "b", "c")}, False),
        ("extra != 'a' or extra != 'b'", {"extra": ("a", "c")}, True),
        ("extra != 'a' or extra != 'b'", {"extra": ("b", "c")}, True),
        ("extra != 'a' and extra == 'b'", {"extra": ("a", "b")}, False),
        ("extra != 'a' and extra == 'b'", {"extra": ("b", "c")}, True),
        ("extra != 'a' and extra == 'b'", {"extra": ("c", "d")}, False),
        ("extra != 'a' or extra == 'b'", {"extra": ("a", "b")}, True),
        ("extra != 'a' or extra == 'b'", {"extra": ("c", "d")}, True),
        ("extra != 'a' or extra == 'b'", {"extra": ("a", "c")}, False),
    ],
)
def test_evaluate_extra(
    marker_string: str, environment: dict[str, str | set[str]] | None, expected: bool
) -> None:
    m = parse_marker(marker_string)

    assert m.evaluate(environment) is expected


@pytest.mark.parametrize(
    "marker, env",
    [
        (
            'platform_release >= "9.0" and platform_release < "11.0"',
            {"platform_release": "10.0"},
        ),
        (
            'python_version >= "3" and python_full_version >= "3.9rc1"',
            {"python_version": "3.12", "python_full_version": "3.12.1"},
        ),
    ],
)
def test_parse_version_like_markers(
    marker: str, env: dict[str, str | set[str]]
) -> None:
    m = parse_marker(marker)

    assert m.evaluate(env)


@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        ('python_full_version >= "3.9"', True),
        ('python_full_version < "3.9"', False),
        ('"3.9" <= python_full_version', True),
        ('python_full_version == "3.14.*"', True),
        ('python_full_version == "3.14.2"', True),
        ('python_full_version >= "3.9" and python_full_version < "4"', True),
        ('python_full_version < "3.9" or os_name == "foo"', False),
    ],
)
def test_untagged_python_build(marker: str, expected: bool) -> None:
    # Python built from a branch rather than a tag, for example pyenv's 3.14-dev
    environment: dict[str, str | set[str]] = {
        "python_version": "3.14",
        "python_full_version": "3.14.2+",
    }
    assert parse_marker(marker).evaluate(environment) is expected
    assert environment["python_full_version"] == "3.14.2+"


@pytest.mark.parametrize("variable", ["extras", "dependency_groups"])
@pytest.mark.parametrize(
    "expression,result",
    [
        pytest.param('"foo" in {0}', True, id="value-in-foo"),
        pytest.param('"bar" in {0}', True, id="value-in-bar"),
        pytest.param('"baz" in {0}', False, id="value-not-in"),
        pytest.param('"baz" not in {0}', True, id="value-not-in-negated"),
        pytest.param('"foo" in {0} and "bar" in {0}', True, id="and-in"),
        pytest.param('"foo" in {0} or "bar" in {0}', True, id="or-in"),
        pytest.param('"baz" in {0} and "foo" in {0}', False, id="short-circuit-and"),
        pytest.param('"foo" in {0} or "baz" in {0}', True, id="short-circuit-or"),
        pytest.param('"Foo" in {0}', True, id="case-sensitive"),
    ],
)
def test_extras_and_dependency_groups(
    variable: str, expression: str, result: bool
) -> None:
    environment: dict[str, str | set[str]] = {variable: {"foo", "bar"}}
    assert parse_marker(expression.format(variable)).evaluate(environment) == result


@pytest.mark.parametrize("variable", ["extras", "dependency_groups"])
def test_extras_and_dependency_groups_disallowed(variable: str) -> None:
    marker = parse_marker(f'"foo" in {variable}')
    assert not marker.evaluate(context="lock_file")

    with pytest.raises(KeyError):
        marker.evaluate()

    with pytest.raises(KeyError):
        marker.evaluate(context="requirement")


@pytest.mark.parametrize(
    ("marker", "expected", "allowed", "excluded"),
    [
        (
            'python_full_version >= "3.11" and python_full_version < "4.0"',
            'python_full_version ~= "3.11"',
            ["3.11.0", "3.12.1"],
            ["3.10.9", "4.0.0"],
        ),
        (
            'python_version >= "3.11" and python_full_version < "4.0"',
            'python_full_version ~= "3.11"',
            ["3.11.0", "3.12.1"],
            ["3.10.9", "4.0.0"],
        ),
        (
            'python_full_version < "3.0" or python_full_version >= "4.0"',
            'python_full_version != "3.*"',
            ["2.7.18", "4.0.0"],
            ["3.0.0", "3.12.1"],
        ),
    ],
)
def test_merged_full_version_keeps_specifier_precision(
    marker: str, expected: str, allowed: list[str], excluded: list[str]
) -> None:
    merged = parse_marker(marker)

    assert str(merged) == expected
    for version, matches in [
        *((v, True) for v in allowed),
        *((v, False) for v in excluded),
    ]:
        environment: dict[str, str | set[str]] = {
            "python_version": version.rpartition(".")[0],
            "python_full_version": version,
        }
        assert merged.evaluate(environment) is matches


@pytest.mark.parametrize(
    ("comparison", "membership", "release", "expected_and", "expected_or"),
    [
        (
            'platform_release == "6"',
            'platform_release in "6.1 6.2"',
            "6",
            True,
            True,
        ),
        (
            'platform_release == "6.1.0"',
            'platform_release not in "6.1"',
            "6.1.0",
            True,
            True,
        ),
        (
            'platform_release == "1"',
            'platform_release in ""',
            "1",
            False,
            True,
        ),
        (
            'platform_release == "6.1"',
            'platform_release in "6.1.0"',
            "6.1.0",
            True,
            True,
        ),
        (
            'platform_release == "6.1"',
            'platform_release in "6.1"',
            "6.1.0",
            False,
            True,
        ),
        (
            'platform_release == "6.1-generic"',
            'platform_release in "6.1-generic 6.2-generic"',
            "6.1-generic",
            True,
            True,
        ),
        # Reverse containment compares the literal against the full release string.
        (
            'platform_release == "6.1"',
            '"6.1.0" in platform_release',
            "6.1.0",
            True,
            True,
        ),
        (
            'platform_release == "6.1"',
            '"6.1.0" in platform_release',
            "6.1",
            False,
            True,
        ),
        (
            'platform_release == "6.1.0"',
            '"6.1.0" not in platform_release',
            "6.1",
            True,
            True,
        ),
        (
            'platform_release == "6.1.0"',
            '"6.1" not in platform_release',
            "6.1.0",
            False,
            True,
        ),
        (
            'platform_release == "6.1-generic"',
            '"generic" in platform_release',
            "6.1-generic",
            True,
            True,
        ),
        (
            'platform_release == "6.1-generic"',
            '"generic" not in platform_release',
            "6.1-generic",
            False,
            True,
        ),
        # Forward membership and reverse non-containment aren't complements.
        (
            'platform_release in "6.1"',
            '"6.1" not in platform_release',
            "6",
            True,
            True,
        ),
        (
            'platform_release in "6.1"',
            '"6.1" not in platform_release',
            "6.1.0",
            False,
            False,
        ),
    ],
)
def test_platform_release_membership_merges_preserve_string_semantics(
    comparison: str,
    membership: str,
    release: str,
    expected_and: bool,
    expected_or: bool,
) -> None:
    first, second = parse_marker(comparison), parse_marker(membership)
    environment: dict[str, str | set[str]] = {"platform_release": release}

    assert (
        first.evaluate(environment) and second.evaluate(environment)
    ) is expected_and
    assert (first.evaluate(environment) or second.evaluate(environment)) is expected_or
    assert (first & second).evaluate(environment) is expected_and
    assert (second & first).evaluate(environment) is expected_and
    assert (first | second).evaluate(environment) is expected_or
    assert (second | first).evaluate(environment) is expected_or
