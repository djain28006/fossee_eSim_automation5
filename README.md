# esim-tm: Automated Tool Manager for eSim

Automated Tool Manager for eSim (FOSSEE Internship Task 5).

The tool inspects eSim external EDA tools (Ngspice, KiCad, GHDL, Verilator, Python), builds an anonymous environment manifest, generates a deterministic SHA-256 fingerprint, performs function-aware nearest matching against verified environments, and calculates per-tool functional risks.

## Architecture Status

| Component | Status | Details |
| :--- | :--- | :--- |
| **Tool Discovery Chain** (`discovery.py`) | **Implemented** | 7-stage fallback discovery chain (user override, `which`, OS default paths, package manager query, Windows registry, bounded search, fallback to `NOT_INSTALLED`) |
| **Environment Manifest** (`manifest.py`) | **Implemented** | Anonymized system metadata and normalized tool versions. Strict privacy validation guarantees no usernames, hostnames, or paths leak into manifest data |
| **Environment Fingerprint** (`fingerprint.py`) | **Implemented** | Deterministic canonical JSON serialization, full SHA-256 hash, 8-character short ID, and human-readable environment ID |
| **Verified Registry** (`registry.py`) | **Implemented** | Storage and atomic persistence for verified environments (`data/compat.json`). Strictly refuses unverified/failed entries or privacy-violating manifests |
| **Function-Aware Matching** (`matching.py`, `functions.py`) | **Implemented** | Weighted nearest-neighbor matching and diff calculation; tool weights are dynamically normalized based on user-selected eSim functions |
| **Risk Engine** (`risk.py`) | **Implemented** | Per-tool functional risk calculation, LOW/MEDIUM/HIGH classification based on settings thresholds, and blocking detection |
| **Smoke Tests** | **Planned** | Automated functional testing of discovered EDA binaries (L1-L4 health checks) |
| **SQLite History & Rollback** | **Planned** | Environment state tracking, transition audit logs, and restoration mechanics |

## Requirements

- Python 3.10+
- Standard library only (`tomllib`, with automatic fallback to `tomli` if Python < 3.11)
- Platform support: Linux-first, Windows paths in configuration, macOS compatible

## Configuration

- `config/tools.toml`: Tool definitions, version probe commands, regexes, package names, and platform-specific search paths.
- `config/functions.toml`: eSim workflow functions and tool weights (validated to sum to 1.0).
- `config/matching.toml`: Field weights (`os`, `arch`, `python`, `esim`, `tools`) and mismatch penalty scores.
- `config/settings.toml`: Discovery timeouts, bounded search directories, unknown distance threshold, and risk classification thresholds.
- `esim-tm.toml` *(optional)*: User override file for custom binary paths, settings, and active functions (`selected_functions`).

## Usage

### Tool Discovery & Environment Fingerprint

```bash
# Discover external tools (table or JSON)
python -m esim_tm discover
python -m esim_tm discover --json

# Build manifest and compute environment fingerprint
python -m esim_tm fingerprint
python -m esim_tm fingerprint --json
```

### Registry Lookup

Check if the current environment exactly matches a known verified fingerprint:

```bash
python -m esim_tm lookup
python -m esim_tm lookup --json
```

### Function-Aware Nearest Matching

Find the closest verified environment and view detailed version diffs weighted by the active workflow functions:

```bash
# Default: all workflow functions
python -m esim_tm match

# Specific functions
python -m esim_tm match --functions pcb_design,analog_simulation
python -m esim_tm match --functions digital_simulation --json
```

### Risk Assessment

Assess functional risk per tool against the closest verified environment:

```bash
# Risk table for selected functions
python -m esim_tm risk --functions pcb_design,analog_simulation

# JSON format
python -m esim_tm risk --json
```

*Note: Risk prioritises attention, it does NOT decide health. Functional health checks (L1-L4) arrive in a later prompt.*

## Running Tests

Run the full pytest suite:

```bash
pytest -v
```
