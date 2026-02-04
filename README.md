# pyprojectcheck

**pyproject.toml Best Practices Auditor** — Zero-dependency tool that goes beyond schema validation.

`validate-pyproject` checks if your TOML is *valid*. pyprojectcheck checks if it's *good*.

```
$ pyprojectcheck .

  CRITICAL  PP01  Missing project.description
      HIGH  PP02  requires-python '>=3.7' — Python 3.7 is EOL
      HIGH  PP07  No license field in [project]
    MEDIUM  PP12  Dependency 'requests' has no version constraint
    MEDIUM  PP13  Dev/test package 'pytest' in main dependencies
       LOW  PP05  No repository URL in [project.urls]

Score: 35/100 (F)
Findings: 1 critical, 2 high, 2 medium, 1 low
```

## Why?

**validate-pyproject** checks schema compliance (is the TOML structure correct?).

Nobody checks:
- Is your Python version constraint reasonable? (PP02)
- Are dev packages mixed into main dependencies? (PP13)
- Are your dependencies pinned? (PP12)
- Is your license using the new PEP 639 format? (PP16)
- Do you have project URLs, README, keywords? (PP05, PP06, PP10)
- Is your version PEP 440 compliant? (PP18)

These are the things that make the difference between a publishable package and a half-baked one.

## Install

```bash
curl -O https://raw.githubusercontent.com/kriskimmerle/pyprojectcheck/main/pyprojectcheck.py
python3 pyprojectcheck.py .

# Or via pip
pip install pyprojectcheck
```

## Rules (20)

| Rule | Severity | What it checks |
|------|----------|---------------|
| PP01 | CRITICAL | Missing project metadata (name, version, description) |
| PP02 | HIGH | Missing/weak Python version constraint, EOL versions |
| PP03 | CRITICAL | No build system defined |
| PP04 | MEDIUM | Deprecated build backend |
| PP05 | LOW | Missing project URLs (homepage, repository) |
| PP06 | MEDIUM | Missing or misconfigured README |
| PP07 | HIGH | Missing license information |
| PP08 | INFO | Missing/incomplete classifiers |
| PP09 | MEDIUM | Unpinned build requirements |
| PP10 | INFO | No keywords for discoverability |
| PP11 | LOW | Missing author/maintainer info |
| PP12 | MEDIUM | Dependencies without version constraints |
| PP13 | MEDIUM | Dev/test packages in main dependencies |
| PP14 | LOW | Entry point format issues |
| PP15 | INFO | Missing py.typed marker |
| PP16 | INFO | License not using SPDX expression (PEP 639) |
| PP17 | LOW | Tool configuration issues (ruff, mypy) |
| PP18 | HIGH | Version not following PEP 440 |
| PP19 | LOW | No optional dependency groups for dev/test |
| PP20 | MEDIUM | Deprecated patterns (setup.cfg alongside pyproject.toml) |

## Usage

```bash
# Check current directory
pyprojectcheck .

# Check specific file
pyprojectcheck path/to/pyproject.toml

# CI mode — fail if score below threshold
pyprojectcheck --check --threshold 80 .

# JSON output
pyprojectcheck --json .

# Show fix suggestions
pyprojectcheck --verbose .

# Filter by severity
pyprojectcheck --severity high .

# Ignore specific rules
pyprojectcheck --ignore PP10,PP16 .
```

## What It Catches

### Dev packages in main deps (PP13)
```toml
# BAD — pytest shouldn't ship with your package
[project]
dependencies = ["requests>=2.0", "pytest>=7.0"]

# GOOD — separate dev dependencies
[project]
dependencies = ["requests>=2.0"]

[project.optional-dependencies]
dev = ["pytest>=7.0"]
```

### Unpinned dependencies (PP12)
```toml
# BAD — no version constraint
dependencies = ["requests", "flask"]

# GOOD — pinned with minimum version
dependencies = ["requests>=2.28", "flask>=3.0"]
```

### EOL Python version (PP02)
```toml
# BAD — Python 3.7 reached EOL June 2023
requires-python = ">=3.7"

# GOOD
requires-python = ">=3.9"
```

## Requirements

- Python 3.9+
- Zero external dependencies

## License

MIT
