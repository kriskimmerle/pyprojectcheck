#!/usr/bin/env python3
"""pyprojectcheck - pyproject.toml Best Practices Auditor.

Zero-dependency tool that audits your pyproject.toml beyond schema validation.
Checks for best practices, completeness, and common mistakes.

Usage:
    python pyprojectcheck.py [OPTIONS] [PATH]

Options:
    --check             Exit with code 1 if score below threshold (default: 80)
    --threshold N       Set score threshold for --check mode
    --json              Output results as JSON
    --severity LEVEL    Minimum severity: critical/high/medium/low/info
    --ignore RULES      Comma-separated rules to ignore (e.g., PP01,PP02)
    --verbose           Show fix suggestions
    --no-color          Disable colored output

Rules:
    PP01  Missing project metadata (name, version, description)
    PP02  Missing or weak Python version constraint
    PP03  No build system defined
    PP04  Outdated build backend
    PP05  Missing project URLs (homepage, repository, issues)
    PP06  Missing or empty README
    PP07  Missing license
    PP08  Missing classifiers or stale classifiers
    PP09  Unpinned build requirements
    PP10  No keywords defined
    PP11  Missing author/maintainer info
    PP12  Dependencies without version constraints
    PP13  Dev dependencies in main dependencies
    PP14  Entry points issues
    PP15  Missing py.typed marker declaration
    PP16  License not using SPDX expression (PEP 639)
    PP17  Tool configuration issues (ruff, mypy, pytest)
    PP18  Version not following PEP 440
    PP19  Missing project.optional-dependencies for dev/test
    PP20  Deprecated or removed configuration patterns
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


__version__ = "0.1.0"

# ── Severity ──────────────────────────────────────────────────────────────

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SEVERITY_WEIGHTS = {"critical": 15, "high": 10, "medium": 5, "low": 2, "info": 0}

# ── Rule metadata ─────────────────────────────────────────────────────────

RULES: dict[str, dict[str, str]] = {
    "PP01": {
        "severity": "critical",
        "description": "Missing required project metadata",
        "fix": "Add [project] table with name, version, and description fields.",
    },
    "PP02": {
        "severity": "high",
        "description": "Missing or weak Python version constraint",
        "fix": "Add requires-python = '>=3.x' to [project]. Be specific about minimum version.",
    },
    "PP03": {
        "severity": "critical",
        "description": "No build system defined",
        "fix": "Add [build-system] with requires and build-backend.",
    },
    "PP04": {
        "severity": "medium",
        "description": "Outdated or deprecated build backend",
        "fix": "Consider using modern backends: hatchling, flit_core, setuptools>=61, pdm-backend, maturin.",
    },
    "PP05": {
        "severity": "low",
        "description": "Missing project URLs",
        "fix": "Add [project.urls] with Homepage, Repository, and Issues links.",
    },
    "PP06": {
        "severity": "medium",
        "description": "Missing or misconfigured README",
        "fix": "Add readme = 'README.md' to [project] and ensure the file exists.",
    },
    "PP07": {
        "severity": "high",
        "description": "Missing license information",
        "fix": "Add license = {text = 'MIT'} or license = 'MIT' (PEP 639) to [project].",
    },
    "PP08": {
        "severity": "info",
        "description": "Missing or stale classifiers",
        "fix": "Add classifiers to [project] including Python version, license, and development status.",
    },
    "PP09": {
        "severity": "medium",
        "description": "Unpinned build requirements",
        "fix": "Pin build requirements with minimum versions: e.g., 'setuptools>=61.0'.",
    },
    "PP10": {
        "severity": "info",
        "description": "No keywords defined",
        "fix": "Add keywords = ['keyword1', 'keyword2'] to [project] for discoverability.",
    },
    "PP11": {
        "severity": "low",
        "description": "Missing author/maintainer information",
        "fix": "Add authors = [{name = 'Your Name', email = 'you@example.com'}] to [project].",
    },
    "PP12": {
        "severity": "medium",
        "description": "Dependencies without version constraints",
        "fix": "Add version constraints: 'package>=1.0' instead of just 'package'.",
    },
    "PP13": {
        "severity": "medium",
        "description": "Dev/test dependency in main dependencies",
        "fix": "Move dev/test packages to [project.optional-dependencies] dev or test group.",
    },
    "PP14": {
        "severity": "low",
        "description": "Entry point configuration issue",
        "fix": "Ensure [project.scripts] entries use 'module:function' format.",
    },
    "PP15": {
        "severity": "info",
        "description": "Missing py.typed marker for typed package",
        "fix": "If your package has type annotations, add a py.typed marker file.",
    },
    "PP16": {
        "severity": "info",
        "description": "License not using SPDX expression (PEP 639)",
        "fix": "Use license = 'MIT' (SPDX string) instead of license = {text = '...'}. Requires build backend support.",
    },
    "PP17": {
        "severity": "low",
        "description": "Tool configuration issue",
        "fix": "Check tool configuration sections for common mistakes.",
    },
    "PP18": {
        "severity": "high",
        "description": "Version not following PEP 440",
        "fix": "Use PEP 440 version format: e.g., '1.0.0', '2.1.0a1', '3.0.0.dev1'.",
    },
    "PP19": {
        "severity": "low",
        "description": "No optional dependency groups for dev/test",
        "fix": "Add [project.optional-dependencies] with dev and test groups.",
    },
    "PP20": {
        "severity": "medium",
        "description": "Deprecated or removed configuration",
        "fix": "Update deprecated config patterns to current standards.",
    },
}


# ── Finding ───────────────────────────────────────────────────────────────

@dataclass
class Finding:
    rule: str
    severity: str
    message: str
    file: str
    fix: str = ""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "rule": self.rule,
            "severity": self.severity,
            "message": self.message,
            "file": self.file,
        }
        if self.fix:
            d["fix"] = self.fix
        return d


# ── Minimal TOML parser ──────────────────────────────────────────────────

def parse_toml(content: str) -> dict[str, Any]:
    """Parse a subset of TOML sufficient for pyproject.toml."""
    result: dict[str, Any] = {}
    current_table: dict[str, Any] = result
    current_path: list[str] = []

    try:
        import tomllib
        return tomllib.loads(content)
    except ImportError:
        pass

    try:
        import tomli
        return tomli.loads(content)
    except ImportError:
        pass

    # Fallback: basic TOML parser
    lines = content.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].strip()

        # Skip empty lines and comments
        if not line or line.startswith("#"):
            i += 1
            continue

        # Table header [section] or [[array]]
        if line.startswith("["):
            if line.startswith("[["):
                # Array of tables
                table_name = line.strip("[]").strip()
                keys = _split_dotted_key(table_name)
                parent = result
                for k in keys[:-1]:
                    parent = parent.setdefault(k, {})
                arr = parent.setdefault(keys[-1], [])
                new_table: dict[str, Any] = {}
                arr.append(new_table)
                current_table = new_table
                current_path = keys
            else:
                table_name = line.strip("[]").strip()
                keys = _split_dotted_key(table_name)
                current_table = result
                for k in keys:
                    current_table = current_table.setdefault(k, {})
                current_path = keys
            i += 1
            continue

        # Key-value pair
        eq_pos = line.find("=")
        if eq_pos > 0:
            key = line[:eq_pos].strip().strip('"').strip("'")
            value_str = line[eq_pos + 1:].strip()

            # Handle inline comment
            value_str = _strip_inline_comment(value_str)

            # Multi-line arrays
            if value_str.startswith("[") and "]" not in value_str:
                while i + 1 < len(lines) and "]" not in value_str:
                    i += 1
                    value_str += " " + lines[i].strip()

            # Multi-line strings
            if value_str.startswith('"""') or value_str.startswith("'''"):
                quote = value_str[:3]
                if value_str.count(quote) < 2:
                    while i + 1 < len(lines):
                        i += 1
                        value_str += "\n" + lines[i]
                        if quote in lines[i]:
                            break

            value = _parse_value(value_str)
            current_table[key] = value

        i += 1

    return result


def _split_dotted_key(key: str) -> list[str]:
    """Split a dotted TOML key, respecting quoted segments."""
    parts = []
    current = ""
    in_quotes = False
    quote_char = ""
    for ch in key:
        if ch in ('"', "'") and not in_quotes:
            in_quotes = True
            quote_char = ch
        elif ch == quote_char and in_quotes:
            in_quotes = False
        elif ch == "." and not in_quotes:
            parts.append(current.strip().strip('"').strip("'"))
            current = ""
            continue
        current += ch
    if current.strip():
        parts.append(current.strip().strip('"').strip("'"))
    return parts


def _strip_inline_comment(s: str) -> str:
    """Strip inline comments, respecting strings."""
    in_string = False
    quote_char = ""
    for i, ch in enumerate(s):
        if ch in ('"', "'") and not in_string:
            in_string = True
            quote_char = ch
        elif ch == quote_char and in_string:
            in_string = False
        elif ch == "#" and not in_string:
            return s[:i].rstrip()
    return s


def _parse_value(s: str) -> Any:
    """Parse a TOML value."""
    s = s.strip()
    if not s:
        return ""

    # Boolean
    if s == "true":
        return True
    if s == "false":
        return False

    # String
    if s.startswith('"""') or s.startswith("'''"):
        quote = s[:3]
        end = s.rfind(quote, 3)
        if end > 0:
            return s[3:end]
        return s[3:]
    if s.startswith('"'):
        end = s.rfind('"', 1)
        return s[1:end] if end > 0 else s[1:]
    if s.startswith("'"):
        end = s.rfind("'", 1)
        return s[1:end] if end > 0 else s[1:]

    # Array
    if s.startswith("["):
        return _parse_array(s)

    # Inline table
    if s.startswith("{"):
        return _parse_inline_table(s)

    # Number
    try:
        if "." in s:
            return float(s)
        return int(s)
    except ValueError:
        return s


def _parse_array(s: str) -> list[Any]:
    """Parse a TOML array."""
    s = s.strip()
    if s == "[]":
        return []
    inner = s[1:s.rfind("]")].strip()
    if not inner:
        return []

    items = []
    depth = 0
    current = ""
    in_string = False
    quote_char = ""

    for ch in inner:
        if ch in ('"', "'") and not in_string:
            in_string = True
            quote_char = ch
            current += ch
        elif ch == quote_char and in_string:
            in_string = False
            current += ch
        elif ch == "[" and not in_string:
            depth += 1
            current += ch
        elif ch == "]" and not in_string:
            depth -= 1
            current += ch
        elif ch == "," and depth == 0 and not in_string:
            val = current.strip()
            if val:
                items.append(_parse_value(val))
            current = ""
        else:
            current += ch

    val = current.strip()
    if val:
        items.append(_parse_value(val))

    return items


def _parse_inline_table(s: str) -> dict[str, Any]:
    """Parse a TOML inline table."""
    s = s.strip()
    if s == "{}":
        return {}
    inner = s[1:s.rfind("}")].strip()
    if not inner:
        return {}

    result: dict[str, Any] = {}
    # Split on commas (simplified)
    for part in inner.split(","):
        part = part.strip()
        if "=" in part:
            key, val = part.split("=", 1)
            result[key.strip().strip('"')] = _parse_value(val.strip())

    return result


# ── Known packages that are dev/test only ─────────────────────────────────

DEV_PACKAGES = {
    "pytest", "pytest-cov", "pytest-xdist", "pytest-asyncio", "pytest-mock",
    "pytest-timeout", "pytest-randomly", "pytest-sugar", "pytest-benchmark",
    "coverage", "tox", "nox", "mypy", "pyright", "pylint", "flake8", "ruff",
    "black", "isort", "autopep8", "yapf", "bandit", "safety", "pre-commit",
    "sphinx", "mkdocs", "pdoc", "pydoc-markdown",
    "hypothesis", "faker", "factory-boy", "freezegun", "responses", "respx",
    "moto", "vcrpy", "trustme",
    "twine", "build", "wheel", "setuptools-scm",
    "ipdb", "pdb", "debugpy",
    "ipython", "jupyter", "notebook",
    "types-requests", "types-pyyaml", "types-setuptools",
}

# ── Modern build backends ─────────────────────────────────────────────────

MODERN_BACKENDS = {
    "hatchling", "flit_core", "pdm-backend", "pdm.backend",
    "maturin", "scikit-build-core", "mesonpy",
    "setuptools",  # still fine if >= 61
    "poetry.core.masonry.api", "poetry-core",
}

DEPRECATED_BACKENDS = {
    "distutils", "distutils.core",
}

# ── PEP 440 version pattern ──────────────────────────────────────────────

PEP440_PATTERN = re.compile(
    r"^([1-9][0-9]*!)?"  # epoch
    r"(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))*"  # release
    r"((a|b|rc)(0|[1-9][0-9]*))?"  # pre
    r"(\.post(0|[1-9][0-9]*))?"  # post
    r"(\.dev(0|[1-9][0-9]*))?$"  # dev
)


# ── Analyzer ──────────────────────────────────────────────────────────────

@dataclass
class PyprojectAnalyzer:
    filepath: str
    data: dict[str, Any]
    project_dir: str = ""
    ignored_rules: set[str] = field(default_factory=set)
    min_severity: int = 4
    verbose: bool = False
    findings: list[Finding] = field(default_factory=list)

    def analyze(self) -> list[Finding]:
        self._check_project_metadata()
        self._check_python_version()
        self._check_build_system()
        self._check_urls()
        self._check_readme()
        self._check_license()
        self._check_classifiers()
        self._check_keywords()
        self._check_authors()
        self._check_dependencies()
        self._check_entry_points()
        self._check_version()
        self._check_optional_deps()
        self._check_tool_config()
        self._check_deprecated()
        return self.findings

    def _add(self, rule: str, message: str) -> None:
        if rule in self.ignored_rules:
            return
        meta = RULES.get(rule, {})
        severity = meta.get("severity", "info")
        if SEVERITY_ORDER.get(severity, 4) > self.min_severity:
            return
        fix = meta.get("fix", "") if self.verbose else ""
        self.findings.append(Finding(
            rule=rule, severity=severity, message=message,
            file=self.filepath, fix=fix,
        ))

    def _get(self, *keys: str, default: Any = None) -> Any:
        """Navigate nested dict."""
        current = self.data
        for key in keys:
            if isinstance(current, dict):
                current = current.get(key, None)
                if current is None:
                    return default
            else:
                return default
        return current

    # ── PP01: Project metadata ────────────────────────────────────────

    def _check_project_metadata(self) -> None:
        project = self._get("project")
        if not project:
            self._add("PP01", "No [project] table found — PEP 621 metadata missing")
            return
        if not self._get("project", "name"):
            self._add("PP01", "Missing project.name")
        if not self._get("project", "version"):
            # Dynamic version is OK
            dynamic = self._get("project", "dynamic", default=[])
            if "version" not in dynamic:
                self._add("PP01", "Missing project.version (and 'version' not in dynamic)")
        if not self._get("project", "description"):
            self._add("PP01", "Missing project.description — one-line summary of your project")

    # ── PP02: Python version ──────────────────────────────────────────

    def _check_python_version(self) -> None:
        requires = self._get("project", "requires-python")
        if not requires:
            self._add("PP02", "Missing requires-python — specify minimum Python version")
            return
        if isinstance(requires, str):
            # Check for overly broad constraints
            if requires.strip() == ">=3":
                self._add("PP02", "requires-python '>=3' is too broad — specify minor version (e.g., '>=3.9')")
            elif requires.strip() == ">=2":
                self._add("PP02", "requires-python '>=2' includes Python 2 — update to '>=3.x'")
            # Check for old Python versions
            match = re.search(r">=\s*3\.(\d+)", requires)
            if match:
                minor = int(match.group(1))
                if minor < 8:
                    self._add("PP02", f"requires-python '>=3.{minor}' — Python 3.{minor} is EOL, consider >=3.9+")

    # ── PP03: Build system ────────────────────────────────────────────

    def _check_build_system(self) -> None:
        bs = self._get("build-system")
        if not bs:
            self._add("PP03", "No [build-system] table — required for building/publishing")
            return
        if not self._get("build-system", "requires"):
            self._add("PP03", "Missing build-system.requires")
        if not self._get("build-system", "build-backend"):
            self._add("PP03", "Missing build-system.build-backend")

    # ── PP04: Build backend ───────────────────────────────────────────

        backend = self._get("build-system", "build-backend")
        if backend:
            if isinstance(backend, str):
                if any(d in backend for d in DEPRECATED_BACKENDS):
                    self._add("PP04", f"Build backend '{backend}' is deprecated — use setuptools, hatchling, or flit_core")

    # ── PP05: Project URLs ────────────────────────────────────────────

    def _check_urls(self) -> None:
        urls = self._get("project", "urls")
        if not urls:
            self._add("PP05", "No [project.urls] — add Homepage, Repository, and Issues links")
            return
        if isinstance(urls, dict):
            has_repo = any(
                k.lower() in ("repository", "source", "github", "source code", "code")
                for k in urls.keys()
            )
            if not has_repo:
                self._add("PP05", "No repository URL in [project.urls]")

    # ── PP06: README ──────────────────────────────────────────────────

    def _check_readme(self) -> None:
        readme = self._get("project", "readme")
        if not readme:
            # Check dynamic
            dynamic = self._get("project", "dynamic", default=[])
            if "readme" not in dynamic:
                self._add("PP06", "No readme field in [project] — add readme = 'README.md'")
            return
        # Check file exists
        if isinstance(readme, str) and self.project_dir:
            readme_path = os.path.join(self.project_dir, readme)
            if not os.path.exists(readme_path):
                self._add("PP06", f"README file '{readme}' declared but not found")

    # ── PP07: License ─────────────────────────────────────────────────

    def _check_license(self) -> None:
        license_val = self._get("project", "license")
        if not license_val:
            # Check dynamic or classifiers
            dynamic = self._get("project", "dynamic", default=[])
            classifiers = self._get("project", "classifiers", default=[])
            has_license_classifier = any("License" in c for c in classifiers if isinstance(c, str))
            if "license" not in dynamic and not has_license_classifier:
                self._add("PP07", "No license field in [project]")
            return

        # PP16: Check for SPDX expression (PEP 639)
        if isinstance(license_val, dict):
            if "text" in license_val or "file" in license_val:
                self._add("PP16", "License uses legacy format — PEP 639 prefers license = 'MIT' (SPDX expression)")

    # ── PP08: Classifiers ─────────────────────────────────────────────

    def _check_classifiers(self) -> None:
        classifiers = self._get("project", "classifiers", default=[])
        if not classifiers:
            self._add("PP08", "No classifiers — add Python version, license, and status classifiers")
            return

        has_python = any("Python :: 3" in c for c in classifiers if isinstance(c, str))
        has_status = any("Development Status" in c for c in classifiers if isinstance(c, str))

        if not has_python:
            self._add("PP08", "No Python version classifiers — add 'Programming Language :: Python :: 3.x'")
        if not has_status:
            self._add("PP08", "No development status classifier — add 'Development Status :: X'")

    # ── PP10: Keywords ────────────────────────────────────────────────

    def _check_keywords(self) -> None:
        keywords = self._get("project", "keywords")
        if not keywords:
            self._add("PP10", "No keywords — add for PyPI discoverability")

    # ── PP11: Authors ─────────────────────────────────────────────────

    def _check_authors(self) -> None:
        authors = self._get("project", "authors")
        maintainers = self._get("project", "maintainers")
        if not authors and not maintainers:
            self._add("PP11", "No authors or maintainers defined")

    # ── PP12 & PP13: Dependencies ─────────────────────────────────────

    def _check_dependencies(self) -> None:
        deps = self._get("project", "dependencies", default=[])
        if not isinstance(deps, list):
            return

        for dep in deps:
            if not isinstance(dep, str):
                continue
            # Extract package name
            pkg_name = re.split(r"[><=!~\[;]", dep)[0].strip().lower()

            # PP12: No version constraint
            if dep.strip() == pkg_name or dep.strip() == pkg_name.replace("-", "_"):
                self._add("PP12", f"Dependency '{dep.strip()}' has no version constraint")

            # PP13: Dev/test package in main deps
            normalized = pkg_name.replace("-", "").replace("_", "")
            if pkg_name in DEV_PACKAGES or normalized in {p.replace("-", "").replace("_", "") for p in DEV_PACKAGES}:
                self._add("PP13", f"Dev/test package '{pkg_name}' in main dependencies — move to optional-dependencies")

    # ── PP09: Build requirements ──────────────────────────────────────

        build_requires = self._get("build-system", "requires", default=[])
        if isinstance(build_requires, list):
            for req in build_requires:
                if isinstance(req, str):
                    pkg = re.split(r"[><=!~\[;]", req)[0].strip()
                    if req.strip() == pkg:
                        self._add("PP09", f"Build requirement '{pkg}' unpinned — add minimum version")

    # ── PP14: Entry points ────────────────────────────────────────────

    def _check_entry_points(self) -> None:
        scripts = self._get("project", "scripts")
        if scripts and isinstance(scripts, dict):
            for name, target in scripts.items():
                if isinstance(target, str) and ":" not in target:
                    self._add("PP14", f"Script '{name}' target '{target}' should use 'module:function' format")

    # ── PP18: Version format ──────────────────────────────────────────

    def _check_version(self) -> None:
        version = self._get("project", "version")
        if not version or not isinstance(version, str):
            return
        if not PEP440_PATTERN.match(version):
            self._add("PP18", f"Version '{version}' doesn't follow PEP 440 format")

    # ── PP19: Optional dependencies ───────────────────────────────────

    def _check_optional_deps(self) -> None:
        opt_deps = self._get("project", "optional-dependencies")
        deps = self._get("project", "dependencies", default=[])
        if deps and not opt_deps:
            self._add("PP19", "No [project.optional-dependencies] — consider adding dev/test groups")

    # ── PP15 & PP17: Tool config ──────────────────────────────────────

    def _check_tool_config(self) -> None:
        tool = self._get("tool")
        if not tool or not isinstance(tool, dict):
            return

        # PP17: Check for common tool config mistakes
        ruff = tool.get("ruff")
        if isinstance(ruff, dict):
            line_length = ruff.get("line-length")
            if isinstance(line_length, (int, float)) and line_length > 200:
                self._add("PP17", f"Ruff line-length={line_length} seems excessive — standard is 79-120")

        mypy = tool.get("mypy")
        if isinstance(mypy, dict):
            if mypy.get("ignore_missing_imports") is True:
                self._add("PP17", "mypy ignore_missing_imports=true globally — prefer per-module overrides")

        pytest_ini = tool.get("pytest", {})
        if isinstance(pytest_ini, dict):
            ini = pytest_ini.get("ini_options", {})
            if isinstance(ini, dict):
                if ini.get("filterwarnings"):
                    warnings_val = ini["filterwarnings"]
                    if isinstance(warnings_val, list) and any("ignore" in str(w) for w in warnings_val):
                        pass  # Ignoring warnings is sometimes fine

    # ── PP20: Deprecated patterns ─────────────────────────────────────

    def _check_deprecated(self) -> None:
        # Check for setup.cfg or setup.py alongside pyproject.toml
        if self.project_dir:
            setup_cfg = os.path.join(self.project_dir, "setup.cfg")
            setup_py = os.path.join(self.project_dir, "setup.py")
            if os.path.exists(setup_cfg):
                self._add("PP20", "setup.cfg found alongside pyproject.toml — consider migrating all config to pyproject.toml")
            if os.path.exists(setup_py):
                # setup.py is still needed for some build backends, so just info
                pass  # Not flagging — some backends require it

        # Check for [tool.setuptools.packages.find] without src layout
        packages_find = self._get("tool", "setuptools", "packages", "find")
        if isinstance(packages_find, dict):
            where = packages_find.get("where", [])
            if not where:
                pass  # Auto-discovery is fine


# ── Scoring ───────────────────────────────────────────────────────────────

def compute_score(findings: list[Finding]) -> int:
    total_penalty = sum(SEVERITY_WEIGHTS.get(f.severity, 0) for f in findings)
    return max(0, 100 - total_penalty)


def grade(score: int) -> str:
    if score >= 95:
        return "A+"
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


# ── Output ────────────────────────────────────────────────────────────────

COLORS = {
    "critical": "\033[91m",
    "high": "\033[31m",
    "medium": "\033[33m",
    "low": "\033[36m",
    "info": "\033[90m",
    "reset": "\033[0m",
    "bold": "\033[1m",
    "grade_good": "\033[92m",
    "grade_ok": "\033[93m",
    "grade_bad": "\033[91m",
}


def format_output(
    findings: list[Finding],
    score: int,
    as_json: bool = False,
    no_color: bool = False,
    verbose: bool = False,
) -> str:
    if as_json:
        return json.dumps({
            "score": score,
            "grade": grade(score),
            "findings": [f.to_dict() for f in findings],
            "summary": _counts(findings),
        }, indent=2)

    c = COLORS if not no_color else {k: "" for k in COLORS}
    lines: list[str] = []

    sorted_findings = sorted(
        findings,
        key=lambda f: (SEVERITY_ORDER.get(f.severity, 4), f.rule),
    )

    for f in sorted_findings:
        sc = c.get(f.severity, "")
        lines.append(f"{sc}{f.severity.upper():>8}{c['reset']}  {c['bold']}{f.rule}{c['reset']}  {f.message}")
        if verbose and f.fix:
            lines.append(f"          💡 {f.fix}")

    lines.append("")
    g = grade(score)
    gc = c["grade_good"] if score >= 80 else (c["grade_ok"] if score >= 60 else c["grade_bad"])
    lines.append(f"{gc}{c['bold']}Score: {score}/100 ({g}){c['reset']}")

    counts = _counts(findings)
    parts = [f"{v} {k}" for k, v in sorted(counts.items(), key=lambda x: SEVERITY_ORDER.get(x[0], 4)) if v > 0]
    if parts:
        lines.append(f"Findings: {', '.join(parts)}")
    else:
        lines.append("No issues found ✨")

    return "\n".join(lines)


def _counts(findings: list[Finding]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1
    return counts


# ── CLI ───────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    args = argv or sys.argv[1:]

    check_mode = False
    threshold = 80
    json_mode = False
    no_color = False
    verbose = False
    min_severity = 4
    ignored_rules: set[str] = set()
    target: str | None = None

    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--check":
            check_mode = True
        elif arg == "--threshold" and i + 1 < len(args):
            i += 1
            threshold = int(args[i])
        elif arg == "--json":
            json_mode = True
        elif arg == "--no-color":
            no_color = True
        elif arg == "--verbose":
            verbose = True
        elif arg == "--severity" and i + 1 < len(args):
            i += 1
            min_severity = SEVERITY_ORDER.get(args[i].lower(), 4)
        elif arg == "--ignore" and i + 1 < len(args):
            i += 1
            ignored_rules = {r.strip().upper() for r in args[i].split(",")}
        elif arg == "--version":
            print(f"pyprojectcheck {__version__}")
            return 0
        elif arg in ("--help", "-h"):
            print(__doc__)
            return 0
        else:
            target = arg
        i += 1

    # Find pyproject.toml
    if target is None:
        target = "."

    if os.path.isdir(target):
        filepath = os.path.join(target, "pyproject.toml")
    else:
        filepath = target

    if not os.path.exists(filepath):
        if not json_mode:
            print(f"Error: {filepath} not found")
        return 1

    project_dir = os.path.dirname(os.path.abspath(filepath))

    # Parse
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        data = parse_toml(content)
    except Exception as e:
        if not json_mode:
            print(f"Error parsing {filepath}: {e}")
        return 1

    # Analyze
    analyzer = PyprojectAnalyzer(
        filepath=filepath,
        data=data,
        project_dir=project_dir,
        ignored_rules=ignored_rules,
        min_severity=min_severity,
        verbose=verbose,
    )
    findings = analyzer.analyze()

    # Output
    score = compute_score(findings)
    output = format_output(findings, score, json_mode, no_color, verbose)
    print(output)

    if check_mode and score < threshold:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
