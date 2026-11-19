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
| **Smoke Tests L1-L3** (`smoke/`) | **Implemented** | Parallel functional smoke testing: L1 Presence, L2 Launch, L3 Functionality (real voltage-divider batch DC op simulation for Ngspice, Python stdlib check, GHDL entity analysis, Verilator lint, KiCad CLI probe) |
| **L4 Integration Test** (`smoke/base.py`) | **Partial** | Plug-in integration stub returning `SKIPPED` with reason `"eSim integration mechanism not verified"` (never treated as `PASS`) |
| **Trace Logger** (`trace.py`) | **Implemented** | Thread-safe in-memory execution trace and file logger recording step, tool, outcome, reason, and duration |
| **Function Health Assessment** (`health.py`) | **Implemented** | Per-function health evaluation (`WORKING`, `DEGRADED`, `BROKEN`) based on mandatory and optional tool status; determines verification eligibility |
| **Diagnostic Reporting & Doctor** (`report.py`, `cli.py`) | **Implemented** | Unified `doctor` command producing clear terminal or JSON reports with actionable problem resolution steps and optional verification saving |
| **History SQLite Database** (`db.py`) | **Implemented** | Parameterized relational history storing environments, multi-level test results, package installs, operational audit actions, and failed fingerprint queries |
| **APT Adapter** (`adapters/apt.py`) | **Implemented** | Real Debian/Ubuntu package adapter (dpkg-query, apt-cache policy, root-less package downloading, hold, and dpkg install) |
| **Choco & Brew Adapters** (`adapters/`) | **Partial** | Command builders and dry-run execution only (real package execution is prototype-stubbed) |
| **Pre-Flight & Check-Updates** (`updates.py`) | **Implemented** | Update detection, pre-flight compatibility evaluation (VERIFIED_COMPATIBLE vs NOT_YET_VERIFIED vs PREVIOUSLY_FAILED_HERE), function impact sorting, and check throttling |
| **Transaction State Machine** (`transaction.py`) | **Implemented** | `IDLE -> SNAPSHOT -> PREFLIGHT -> APPLY -> VERIFY -> COMMIT or ROLLBACK` lifecycle with mandatory user confirmation and dry-run planning |
| **Rollback Restoration** (`transaction.py`) | **Partial** | Best-effort multi-stage rollback (cache file -> repository -> remove). Strictly validates post-rollback fingerprint against snapshot, honestly reporting `ROLLBACK_INCOMPLETE` if diffs remain |
| **HTML Watch-Face UI & Community Registry** | **Planned** | Real-time web visualization and community verification exchange |

## Requirements

- Python 3.10+
- Standard library only (`tomllib`, with automatic fallback to `tomli` if Python < 3.11)
- Platform support: Linux-first, Windows paths in configuration, macOS compatible

## Configuration

- `config/tools.toml`: Tool definitions, version probe commands, regexes, package names, and platform-specific search paths.
- `config/functions.toml`: eSim workflow functions and tool weights (validated to sum to 1.0).
- `config/mandatory.toml`: Mandatory tools required per eSim function (used for health determination).
- `config/matching.toml`: Field weights (`os`, `arch`, `python`, `esim`, `tools`) and mismatch penalty scores.
- `config/settings.toml`: Discovery timeouts, bounded search directories, unknown distance threshold, smoke worker concurrency, and risk classification thresholds.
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

*Note: Risk prioritises attention, while smoke tests and health assessment determine functional readiness.*

### System Diagnostics & Doctor

Run end-to-end diagnostics (discovery, matching, risk, parallel L1-L4 smoke tests, and per-function health assessment):

```bash
# Diagnostic report with remediation advice
python -m esim_tm doctor

# Filter diagnostics for specific functions
python -m esim_tm doctor --functions analog_simulation,schematic_capture

# Machine-readable output
python -m esim_tm doctor --json

# Append execution trace to log file
python -m esim_tm doctor --log-file logs/esim-tm.log

# If all smoke tests pass and all selected functions are WORKING, save environment as verified:
python -m esim_tm doctor --save-verified --verified-by maintainer
```

### Checking Updates & Pre-Flight Compatibility

Check for external tool updates with pre-flight compatibility evaluation and impact sorting:

```bash
# Check available updates (throttled every 24 hours)
python -m esim_tm check-updates

# Force immediate check bypassing throttle and previous failure locks
python -m esim_tm check-updates --force

# JSON output format
python -m esim_tm check-updates --json
```

### Tool Installation, Updates & Rollback

Perform safe transactional operations with automatic pre-mutation snapshotting, verification, and rollback safety:

```bash
# Dry-run planning (prints commands without system mutations)
python -m esim_tm install ngspice --version 42 --dry-run
python -m esim_tm update ngspice --dry-run
python -m esim_tm update --all --dry-run

# Interactive install (prompts confirmation)
python -m esim_tm install ngspice --version 42

# Non-interactive install (auto-confirmed)
python -m esim_tm install ngspice --version 42 --yes

# Demo / testing: simulate verification failure to trigger automatic rollback
python -m esim_tm install ngspice --version 42 --simulate-failure --yes

# Rollback to designated environment or latest known good state
python -m esim_tm rollback --dry-run
python -m esim_tm rollback --to 1 --yes

# View audit history of environments and transactions
python -m esim_tm history
python -m esim_tm history --limit 5 --json
```

## Running Tests

Run the full pytest suite:

```bash
pytest -v
```
