# esim-tm: Automated Tool Manager for eSim

Foundational implementation of **esim-tm**, an Automated Tool Manager for eSim (FOSSEE Internship Task 5).

The tool inspects eSim external EDA tools (Ngspice, KiCad, GHDL, Verilator, Python), builds an anonymous environment manifest, and calculates a deterministic SHA-256 fingerprint.

## Architecture Status

| Component | Status | Details |
| :--- | :--- | :--- |
| **Tool Discovery Chain** (`discovery.py`) | **Implemented** | 7-stage fallback discovery chain (user override, `which`, OS default paths, package manager query, Windows registry, bounded search, fallback to `NOT_INSTALLED`) |
| **Environment Manifest** (`manifest.py`) | **Implemented** | Anonymized system metadata and normalized tool versions. Strict privacy validation guarantees no usernames, hostnames, or paths leak into manifest data |
| **Environment Fingerprint** (`fingerprint.py`) | **Implemented** | Deterministic canonical JSON serialization, full SHA-256 hash, 8-character short ID, and human-readable environment ID |
| **Verified Registry** | **Planned** | Compatibility matrix and known verified tool combinations |
| **Smoke Tests** | **Planned** | Automated functional testing of discovered EDA binaries |
| **Risk Engine** | **Planned** | Functional impact scoring and risk evaluation across circuit design workflows |
| **SQLite History & Rollback** | **Planned** | Environment state tracking, transition audit logs, and restoration mechanics |

## Requirements

- Python 3.10+
- Standard library only (`tomllib`, with automatic fallback to `tomli` if Python < 3.11)
- Platform support: Linux-first, Windows paths in configuration, macOS compatible

## Configuration

- `config/tools.toml`: Tool definitions, version probe commands, regexes, package names, and platform-specific search paths.
- `config/functions.toml`: eSim workflow functions and tool weights (validated to sum to 1.0).
- `config/settings.toml`: Discovery timeouts, bounded search directories, and risk thresholds.
- `esim-tm.toml` *(optional)*: User override file for custom binary paths and settings.

## Usage

### Tool Discovery

Inspect the system for eSim external tools and view their status:

```bash
# Human-readable table
python -m esim_tm discover

# JSON format with full discovery trace
python -m esim_tm discover --json
```

### Environment Fingerprint

Build the environment manifest and compute its cryptographic fingerprint:

```bash
# Human-readable summary
python -m esim_tm fingerprint

# JSON format
python -m esim_tm fingerprint --json
```

## Running Tests

Run the test suite using pytest:

```bash
pytest -v
```
