"""Tests for version parsing, normalisation, and comparison."""

import pytest
from esim_tm.versions import compare, normalise


def test_version_normalise_minor_cases() -> None:
    """Verify version normalisation with 'minor' granularity."""
    assert normalise("36", granularity="minor") == "36"
    assert normalise("8.0.4", granularity="minor") == "8.0"
    assert normalise("v3.0.0", granularity="minor") == "3.0"
    assert normalise("v1", granularity="minor") == "1"
    assert normalise("v2.5.1-rc2", granularity="minor") == "2.5"


def test_version_normalise_major_cases() -> None:
    """Verify version normalisation with 'major' granularity."""
    assert normalise("36", granularity="major") == "36"
    assert normalise("8.0.4", granularity="major") == "8"
    assert normalise("v3.0.0", granularity="major") == "3"
    assert normalise("1.2.3", granularity="major") == "1"


def test_version_normalise_tolerates_odd_strings() -> None:
    """Verify normalise tolerates odd or unexpected strings without crashing."""
    assert normalise("", granularity="minor") == ""
    assert normalise(None, granularity="minor") == ""
    assert normalise("not-installed", granularity="minor") == "not-installed"
    assert normalise("unknown", granularity="minor") == "unknown"
    assert normalise("none", granularity="minor") == "none"
    assert normalise("custom_build_v2", granularity="minor") == "2"
    assert normalise("weird-string-no-digits", granularity="minor") == "weird-string-no-digits"


def test_version_compare() -> None:
    """Verify version comparison helper."""
    assert compare("8.0", "8.0.4") == -1
    assert compare("8.0.4", "8.0") == 1
    assert compare("8.0", "8.0") == 0
    assert compare("8.0.0", "8.0") == 0
    assert compare("3.0", "v3.0.0") == 0
    assert compare("36", "35.9") == 1
    assert compare("1.0", "2.0") == -1


def test_version_compare_tolerates_odd_strings() -> None:
    """Verify compare tolerates missing or odd strings without raising."""
    assert compare(None, "1.0") == -1
    assert compare("1.0", None) == 1
    assert compare(None, None) == 0
    assert compare("odd", "1.0") in (-1, 0, 1)
    assert compare("odd", "odd") == 0
