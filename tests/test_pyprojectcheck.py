#!/usr/bin/env python3
"""Tests for pyprojectcheck."""

import json
import os
import sys
import tempfile
import textwrap

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pyprojectcheck import PyprojectAnalyzer, parse_toml, compute_score, grade, main


def analyze(toml_str: str, **kwargs) -> list:
    data = parse_toml(textwrap.dedent(toml_str))
    a = PyprojectAnalyzer(
        filepath="pyproject.toml",
        data=data,
        verbose=kwargs.get("verbose", False),
    )
    return a.analyze()


def rules_found(findings: list) -> set:
    return {f.rule for f in findings}


# ── PP01: Missing metadata ───────────────────────────────────────────────

def test_pp01_no_project():
    findings = analyze("")
    assert "PP01" in rules_found(findings)


def test_pp01_no_name():
    findings = analyze('[project]\nversion = "1.0.0"\ndescription = "test"')
    assert "PP01" in rules_found(findings)


def test_pp01_no_version():
    findings = analyze('[project]\nname = "test"\ndescription = "test"')
    assert "PP01" in rules_found(findings)


def test_pp01_dynamic_version_ok():
    findings = analyze('[project]\nname = "test"\ndescription = "test"\ndynamic = ["version"]')
    pp01 = [f for f in findings if f.rule == "PP01"]
    assert len(pp01) == 0


def test_pp01_no_description():
    findings = analyze('[project]\nname = "test"\nversion = "1.0.0"')
    assert any(f.rule == "PP01" and "description" in f.message for f in findings)


def test_pp01_complete():
    findings = analyze('[project]\nname = "test"\nversion = "1.0.0"\ndescription = "A test"')
    assert "PP01" not in rules_found(findings)


# ── PP02: Python version ─────────────────────────────────────────────────

def test_pp02_missing():
    findings = analyze('[project]\nname = "test"\nversion = "1.0"')
    assert "PP02" in rules_found(findings)


def test_pp02_too_broad():
    findings = analyze('[project]\nname = "test"\nrequires-python = ">=3"')
    assert "PP02" in rules_found(findings)


def test_pp02_old_python():
    findings = analyze('[project]\nname = "test"\nrequires-python = ">=3.7"')
    assert "PP02" in rules_found(findings)


def test_pp02_good():
    findings = analyze('[project]\nname = "test"\nrequires-python = ">=3.9"')
    assert "PP02" not in rules_found(findings)


# ── PP03: Build system ───────────────────────────────────────────────────

def test_pp03_missing():
    findings = analyze('[project]\nname = "test"')
    assert "PP03" in rules_found(findings)


def test_pp03_present():
    findings = analyze("""
        [build-system]
        requires = ["setuptools>=61.0"]
        build-backend = "setuptools.build_meta"
    """)
    assert "PP03" not in rules_found(findings)


# ── PP05: URLs ────────────────────────────────────────────────────────────

def test_pp05_missing():
    findings = analyze('[project]\nname = "test"')
    assert "PP05" in rules_found(findings)


def test_pp05_no_repo():
    findings = analyze("""
        [project]
        name = "test"
        [project.urls]
        Homepage = "https://example.com"
    """)
    assert "PP05" in rules_found(findings)


def test_pp05_with_repo():
    findings = analyze("""
        [project]
        name = "test"
        [project.urls]
        Repository = "https://github.com/user/repo"
    """)
    assert "PP05" not in rules_found(findings)


# ── PP06: README ──────────────────────────────────────────────────────────

def test_pp06_missing():
    findings = analyze('[project]\nname = "test"')
    assert "PP06" in rules_found(findings)


def test_pp06_present():
    findings = analyze('[project]\nname = "test"\nreadme = "README.md"')
    assert "PP06" not in rules_found(findings)


# ── PP07: License ─────────────────────────────────────────────────────────

def test_pp07_missing():
    findings = analyze('[project]\nname = "test"')
    assert "PP07" in rules_found(findings)


def test_pp07_present():
    findings = analyze('[project]\nname = "test"\nlicense = "MIT"')
    assert "PP07" not in rules_found(findings)


def test_pp07_legacy_format():
    findings = analyze('[project]\nname = "test"\nlicense = {text = "MIT"}')
    # PP07 should not fire, but PP16 should
    assert "PP07" not in rules_found(findings)
    assert "PP16" in rules_found(findings)


# ── PP08: Classifiers ────────────────────────────────────────────────────

def test_pp08_missing():
    findings = analyze('[project]\nname = "test"')
    assert "PP08" in rules_found(findings)


def test_pp08_no_python_version():
    findings = analyze("""
        [project]
        name = "test"
        classifiers = ["Development Status :: 4 - Beta"]
    """)
    assert any(f.rule == "PP08" and "Python" in f.message for f in findings)


def test_pp08_complete():
    findings = analyze("""
        [project]
        name = "test"
        classifiers = [
            "Development Status :: 4 - Beta",
            "Programming Language :: Python :: 3.12",
        ]
    """)
    assert "PP08" not in rules_found(findings)


# ── PP10: Keywords ────────────────────────────────────────────────────────

def test_pp10_missing():
    findings = analyze('[project]\nname = "test"')
    assert "PP10" in rules_found(findings)


def test_pp10_present():
    findings = analyze('[project]\nname = "test"\nkeywords = ["foo", "bar"]')
    assert "PP10" not in rules_found(findings)


# ── PP12: Unpinned deps ──────────────────────────────────────────────────

def test_pp12_unpinned():
    findings = analyze("""
        [project]
        name = "test"
        dependencies = ["requests", "flask"]
    """)
    assert "PP12" in rules_found(findings)


def test_pp12_pinned():
    findings = analyze("""
        [project]
        name = "test"
        dependencies = ["requests>=2.0", "flask~=3.0"]
    """)
    assert "PP12" not in rules_found(findings)


# ── PP13: Dev deps in main ───────────────────────────────────────────────

def test_pp13_pytest_in_main():
    findings = analyze("""
        [project]
        name = "test"
        dependencies = ["requests>=2.0", "pytest>=7.0"]
    """)
    assert "PP13" in rules_found(findings)


def test_pp13_no_dev_in_main():
    findings = analyze("""
        [project]
        name = "test"
        dependencies = ["requests>=2.0", "flask>=3.0"]
    """)
    assert "PP13" not in rules_found(findings)


# ── PP18: Version format ─────────────────────────────────────────────────

def test_pp18_valid():
    findings = analyze('[project]\nname = "test"\nversion = "1.0.0"')
    assert "PP18" not in rules_found(findings)


def test_pp18_valid_prerelease():
    findings = analyze('[project]\nname = "test"\nversion = "2.0.0a1"')
    assert "PP18" not in rules_found(findings)


def test_pp18_invalid():
    findings = analyze('[project]\nname = "test"\nversion = "v1.0"')
    assert "PP18" in rules_found(findings)


# ── PP19: Optional deps ──────────────────────────────────────────────────

def test_pp19_missing():
    findings = analyze("""
        [project]
        name = "test"
        dependencies = ["requests>=2.0"]
    """)
    assert "PP19" in rules_found(findings)


def test_pp19_present():
    findings = analyze("""
        [project]
        name = "test"
        dependencies = ["requests>=2.0"]
        [project.optional-dependencies]
        dev = ["pytest>=7.0"]
    """)
    assert "PP19" not in rules_found(findings)


# ── PP20: Deprecated ─────────────────────────────────────────────────────

def test_pp20_setup_cfg():
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create pyproject.toml
        pyproject = os.path.join(tmpdir, "pyproject.toml")
        with open(pyproject, "w") as f:
            f.write('[project]\nname = "test"\n')
        # Create setup.cfg
        with open(os.path.join(tmpdir, "setup.cfg"), "w") as f:
            f.write("[metadata]\nname = test\n")

        data = parse_toml('[project]\nname = "test"')
        a = PyprojectAnalyzer(filepath=pyproject, data=data, project_dir=tmpdir)
        findings = a.analyze()

    assert "PP20" in rules_found(findings)


# ── Scoring ───────────────────────────────────────────────────────────────

def test_score_clean():
    findings = analyze("""
        [build-system]
        requires = ["setuptools>=61.0"]
        build-backend = "setuptools.build_meta"

        [project]
        name = "mypackage"
        version = "1.0.0"
        description = "A great package"
        readme = "README.md"
        license = "MIT"
        requires-python = ">=3.9"
        keywords = ["great", "package"]
        authors = [{name = "Test Author"}]
        classifiers = [
            "Development Status :: 4 - Beta",
            "Programming Language :: Python :: 3.12",
        ]
        dependencies = ["requests>=2.0"]

        [project.optional-dependencies]
        dev = ["pytest>=7.0"]

        [project.urls]
        Repository = "https://github.com/user/repo"
    """)
    score = compute_score(findings)
    assert score >= 90, f"Expected >=90, got {score}: {[f.rule + ': ' + f.message for f in findings]}"


def test_score_bad():
    findings = analyze("")
    score = compute_score(findings)
    assert score < 60


def test_grades():
    assert grade(100) == "A+"
    assert grade(95) == "A+"
    assert grade(90) == "A"
    assert grade(80) == "B"
    assert grade(70) == "C"
    assert grade(60) == "D"
    assert grade(50) == "F"


# ── CLI ───────────────────────────────────────────────────────────────────

def test_cli_json():
    with tempfile.TemporaryDirectory() as tmpdir:
        pyproject = os.path.join(tmpdir, "pyproject.toml")
        with open(pyproject, "w") as f:
            f.write('[project]\nname = "test"\nversion = "1.0.0"\n')

        import io
        old_stdout = sys.stdout
        sys.stdout = io.StringIO()
        try:
            main(["--json", tmpdir])
            output = sys.stdout.getvalue()
        finally:
            sys.stdout = old_stdout

        data = json.loads(output)
        assert "score" in data
        assert "findings" in data


def test_cli_check_mode():
    with tempfile.TemporaryDirectory() as tmpdir:
        pyproject = os.path.join(tmpdir, "pyproject.toml")
        with open(pyproject, "w") as f:
            f.write("")

        ret = main(["--check", "--no-color", tmpdir])
        assert ret == 1


def test_cli_version():
    import io
    old_stdout = sys.stdout
    sys.stdout = io.StringIO()
    try:
        ret = main(["--version"])
        output = sys.stdout.getvalue()
    finally:
        sys.stdout = old_stdout
    assert ret == 0
    assert "pyprojectcheck" in output


# ── TOML parser ──────────────────────────────────────────────────────────

def test_parse_basic():
    data = parse_toml('[project]\nname = "test"\nversion = "1.0"')
    assert data["project"]["name"] == "test"
    assert data["project"]["version"] == "1.0"


def test_parse_array():
    data = parse_toml('[project]\nkeywords = ["a", "b", "c"]')
    assert data["project"]["keywords"] == ["a", "b", "c"]


def test_parse_nested():
    data = parse_toml('[project.urls]\nHomepage = "https://example.com"')
    assert data["project"]["urls"]["Homepage"] == "https://example.com"


def test_parse_bool():
    data = parse_toml('[tool.mypy]\nignore_missing_imports = true')
    assert data["tool"]["mypy"]["ignore_missing_imports"] is True


def test_parse_inline_table():
    data = parse_toml('[project]\nlicense = {text = "MIT"}')
    assert data["project"]["license"]["text"] == "MIT"


# ── Run all tests ─────────────────────────────────────────────────────────

def run_tests():
    test_functions = [
        v for k, v in sorted(globals().items())
        if k.startswith("test_") and callable(v)
    ]

    passed = 0
    failed = 0
    errors = []

    for fn in test_functions:
        try:
            fn()
            passed += 1
            print(f"  ✅ {fn.__name__}")
        except Exception as e:
            failed += 1
            errors.append((fn.__name__, str(e)))
            print(f"  ❌ {fn.__name__}: {e}")

    print(f"\n{'=' * 60}")
    print(f"Results: {passed}/{passed + failed} passed")
    if errors:
        print("\nFailed tests:")
        for name, err in errors:
            print(f"  - {name}: {err}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run_tests())
