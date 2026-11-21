# Automated Tool Manager for eSim (`esim-tm`)

A tool manager for discovering, verifying, diagnosing, and safely updating external EDA dependencies for eSim.

| Item | Details |
| :--- | :--- |
| **Task** | eSim Semester Long Internship - Autumn 2026, Task 5: Automated Tool Manager |
| **Candidate** | Danish Sanjay Jain (`danishsjain@gmail.com`) |
| **Date** | 22/11/2026 |
| **Live Interface** | [esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app) |
| **Video Demo** | [YouTube Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s) |
| **Slides** | [Google Slides Presentation](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing) |
| **Repository Access** | Access invitation sent to GitHub users `Eyantra698Sumanto` and `OfficialVarad` |

---

## 1. Project Overview

eSim integrates independent external tools (Ngspice, KiCad, GHDL, Verilator, Python) that are installed, upgraded, or misconfigured independently of eSim itself. `esim-tm` provides an automated management layer that:
- **Discovers** installed tools across PATH, standard installation directories, and the Windows Registry.
- **Fingerprints** the environment using a privacy-preserving canonical SHA-256 digest.
- **Matches** the system against a registry of known-good configurations using function-aware distance scoring.
- **Diagnoses** health via 4-level progressive smoke tests (L1 presence, L2 version, L3 functional simulation, L4 integration).
- **Manages** transactional installations and updates on Linux (APT) with pre-flight snapshots and automatic rollback on verification failure.
- **Inspects and manages** user-level PATH entries with duplicate prevention, critical directory protection, and reversible backup/restore.
- **Validates** user override configuration (`esim-tm.toml`) with graceful fallback to defaults.

---

## 2. Key Features

- **Function-Centric Weighting (Core Contribution):** Evaluates environment compatibility and health according to the user's active workflow (e.g., analog simulation vs. PCB design) rather than treating all tools as equally critical.
- **Deterministic Fingerprinting:** Generates reproducible canonical SHA-256 hashes (`short_id`) to track and verify configuration drift.
- **Progressive Smoke Tests (L1–L4):** Validates real simulation execution (Ngspice transient analysis, GHDL VHDL behavioral simulation, KiCad CLI export, Verilator compilation) with fail-fast execution.
- **Transactional Package Safety:** Records pre-flight state snapshots in SQLite and triggers automatic rollback when post-change smoke tests fail.
- **Safe PATH Management:** Inspects, adds, and removes PATH entries with duplicate prevention, critical OS directory protection, and reversible backup/restore. Generates portable shell export snippets (Bash, PowerShell, CMD).
- **Configuration Validation:** Validates `esim-tm.toml` user override files with TOML syntax checking and tool path existence verification.
- **Cross-Platform Adapters:** Linux/APT for live installation; Windows/Chocolatey and macOS/Homebrew adapters for command generation, search, info, and dry-run inspection.
- **Dual Visual Interfaces:** Provides a static SVG gear dial (`--gears`) and a live mechanical watch dashboard (`ui`) with real-time tool telemetry.

---

## 3. Requirement Coverage

| Requirement | Status | Scope & Verification Command |
| :--- | :--- | :--- |
| **Req 1: Tool Installation & Versioning** | **Implemented** | Linux/APT live installation validated; Windows and macOS dry-run only.<br>`python3 -m esim_tm install ngspice --dry-run` |
| **Req 2: Update & Upgrade** | **Implemented** | Linux/APT candidate inspection and prioritisation.<br>`python3 -m esim_tm check-updates --force` |
| **Req 3: Configuration Handling** | **Implemented** | Tool discovery, `esim-tm.toml` validation, safe user-level PATH management with inspection, add/remove, export snippets, and backup/restore.<br>`python3 -m esim_tm path list` / `python3 -m esim_tm config validate` |
| **Req 4: Dependency Checker** | **Implemented** | 4-level progressive smoke testing (L1–L3 validated, L4 stub), missing-tool alerts, function health evaluation.<br>`python3 -m esim_tm doctor` |
| **Req 5: User Interface** | **Implemented** | CLI with 14 subcommands, SQLite history log, text/JSON reports, SVG/HTML watch dashboards.<br>`python3 -m esim_tm doctor --gears` / `python3 -m esim_tm ui --no-browser` |
| **Req 6 (Optional): Cross-Platform** | **Partial** | APT live validated; Chocolatey & Homebrew command generation, search, info, and dry-run; Windows Registry discovery tested on Windows host.<br>`python -m esim_tm path list` (Windows) |

### Honestly Documented Limitations

| Area | Current State |
| :--- | :--- |
| L4 eSim Integration | Stub returning `SKIPPED` — eSim IPC/socket mechanism not verified end-to-end |
| Windows/macOS Install | Chocolatey and Homebrew adapters provide command construction and `--dry-run` only; live installation not implemented |
| KiCad | Not installed in validation environment; `analog_simulation` shown as `DEGRADED` and `pcb_design` as `BROKEN` |
| Rollback Scope | Depends on locally cached packages or accessible upstream repositories |
| Registry Scope | Contains configurations validated during evaluation only |
| PATH Persistence | Session-only by default; does not mutate persistent system environment variables |

---

## 4. Actual eSim Validation Results

A complete end-to-end validation was performed in a live Ubuntu 22.04 Docker environment on 21 November 2026. All 10 tasks **PASSED**. Full evidence and terminal output are documented in [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md).

| # | Task | Description | Status |
| :--- | :--- | :--- | :---: |
| 1 | Environment Baseline | Tool discovery & fingerprint generation | ✅ PASS |
| 2 | Configuration & PATH | PATH inspection, config validation | ✅ PASS |
| 3 | Health Diagnosis | `doctor` L1–L4 smoke tests, function health | ✅ PASS |
| 4 | Tool Installation | Real `ngspice 36` install via `esim-tm` | ✅ PASS |
| 5 | Analog Simulation | Ngspice SPICE transient circuit simulation | ✅ PASS |
| 6 | Digital Simulation | Real `ghdl 1.0` install + L1–L3 smoke tests | ✅ PASS |
| 7 | Update Management | `check-updates --force`, APT query | ✅ PASS |
| 8 | Rollback Safety | Simulated failure → automatic rollback → RESTORED | ✅ PASS |
| 9 | Audit Trail | 25-entry SQLite history, full lifecycle coverage | ✅ PASS |
| 10 | Live Dashboard | `live_env.js` with real tool states, function health | ✅ PASS |

### Highlighted Validation Evidence

**Real Analog Simulation (Task 5):** An RC low-pass filter (1 kΩ, 10 nF, τ = 10 µs) was simulated through the `esim-tm`-installed `ngspice-36`. The transient analysis produced physically correct results:
- `v(out)[0] = 0.00V` — capacitor uncharged at t = 0
- `v(out)[50] = 4.86V` — capacitor fully charged at t = 50 µs (5τ)
- `v(out)[100] = 0.28V` — capacitor discharged after pulse LOW

**Transaction Rollback (Task 8):** A simulated update failure triggered automatic rollback. The environment fingerprint (`076e1df4`) remained identical before and after, confirming zero data loss.

**Final Validated Environment:**

| Tool | Version | L1 | L2 | L3 | Status |
| :--- | :--- | :---: | :---: | :---: | :--- |
| Ngspice | 36 | PASS | PASS | PASS | HEALTHY |
| GHDL | 1.0 | PASS | PASS | PASS | HEALTHY |
| Verilator | 4.038 | PASS | PASS | PASS | HEALTHY |
| Python | 3.10 | PASS | PASS | PASS | HEALTHY |
| KiCad | — | — | — | — | NOT INSTALLED |

---

## 5. Function-Centric Weighting

Rather than applying a uniform pass/fail check, `esim-tm` weights tools by their operational necessity for specific eSim workflows (`config/functions.toml`):

| Workflow Function | Ngspice | KiCad | GHDL | Verilator | Python |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `analog_simulation` | **0.50** | 0.30 | — | — | 0.20 |
| `digital_simulation` | 0.20 | — | **0.40** | **0.20** | 0.20 |
| `schematic_capture` | — | **0.70** | — | — | 0.30 |
| `pcb_design` | — | **0.90** | — | — | 0.10 |

*Note: Per-function weights sum to 1.0. These values reflect initial expert-judgement estimates and require empirical validation against production eSim user workflows.*

Weights govern:
1. **Compatibility Distance:** Tolerates benign mismatches on irrelevant tools (e.g., missing GHDL does not penalize analog simulation).
2. **Health Status:** Aggregates smoke test outcomes into `WORKING`, `DEGRADED`, or `BROKEN` workflow states.
3. **Update Prioritisation:** Flags higher risk when updating core dependencies of frequently used functions.

---

## 6. Architecture

![System Architecture](docs/architecture.png)

### Source Modules

| Module | Purpose |
| :--- | :--- |
| `esim_tm/discovery.py` | Multi-source tool discovery chain (PATH, standard directories, Windows Registry) |
| `esim_tm/fingerprint.py` | Deterministic SHA-256 environment fingerprinting |
| `esim_tm/manifest.py` | Canonical environment manifest construction |
| `esim_tm/matching.py` | Function-aware weighted nearest-match against verified registry |
| `esim_tm/health.py` | Function health evaluation (`WORKING` / `DEGRADED` / `BROKEN`) |
| `esim_tm/risk.py` | Per-tool functional risk assessment |
| `esim_tm/smoke/` | Progressive L1–L4 smoke test framework (Ngspice, GHDL, Verilator, KiCad) |
| `esim_tm/transaction.py` | Transactional install/update state machine with snapshot and rollback |
| `esim_tm/updates.py` | Upstream candidate version inspection with throttling |
| `esim_tm/path_mgr.py` | Safe PATH inspection, add/remove, backup/restore, export snippet generation |
| `esim_tm/config.py` | TOML configuration loader with user override support |
| `esim_tm/db.py` | SQLite audit trail and environment history |
| `esim_tm/gears.py` | Static SVG watch-face diagnostic dial renderer |
| `esim_tm/cli.py` | CLI entrypoint with 14 subcommands |
| `esim_tm/adapters/apt.py` | Linux APT adapter (live install, update, rollback) |
| `esim_tm/adapters/choco.py` | Windows Chocolatey adapter (command generation, dry-run) |
| `esim_tm/adapters/brew.py` | macOS Homebrew adapter (command generation, dry-run) |

---

## 7. Installation & Quick Start

### Prerequisites
- Python 3.10+ (standard library only; `tomli` required only if Python < 3.11).
- `pytest` (only required for running the test suite).

### Setup
```bash
# Clone and enter repository
git clone https://github.com/djain28006/fossee_eSim_automation5.git
cd fossee_eSim_automation5

# Optional: virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install pytest tomli
```

### CLI Commands Reference
```bash
# 1. Discover installed tools across PATH, standard paths, and registry
python3 -m esim_tm discover

# 2. Generate canonical environment fingerprint
python3 -m esim_tm fingerprint

# 3. Exact fingerprint lookup against verified registry
python3 -m esim_tm lookup

# 4. Weighted nearest-match with function-aware diff
python3 -m esim_tm match --functions analog_simulation,digital_simulation

# 5. Per-tool functional risk assessment
python3 -m esim_tm risk --functions analog_simulation

# 6. Comprehensive health diagnostic with L1–L3 smoke tests
python3 -m esim_tm doctor --functions analog_simulation

# 7. Generate SVG watch-face diagnostic dial
python3 -m esim_tm doctor --gears --out reports/diagnostic.html

# 8. Check available updates with pre-flight risk evaluation
python3 -m esim_tm check-updates --force

# 9. Install a tool with transactional safety (Linux/APT)
python3 -m esim_tm install ngspice --yes

# 10. Dry-run installation (safe on any platform)
python3 -m esim_tm install ngspice --dry-run

# 11. Update a tool or all tools
python3 -m esim_tm update ngspice --yes
python3 -m esim_tm update --all --dry-run

# 12. View environment and audit history
python3 -m esim_tm history --limit 10

# 13. Rollback to a previous environment
python3 -m esim_tm rollback --to cb76e51d --dry-run

# 14. Inspect PATH entries with tool detection
python3 -m esim_tm path list

# 15. Safely add/remove PATH entries (session-only, duplicate-safe)
python3 -m esim_tm path add /opt/esim/bin --dry-run
python3 -m esim_tm path remove /tmp/old --dry-run

# 16. Generate portable shell export snippet
python3 -m esim_tm path export --shell sh

# 17. Backup and restore PATH
python3 -m esim_tm path backup
python3 -m esim_tm path restore --dry-run

# 18. Validate user override configuration
python3 -m esim_tm config validate

# 19. Launch interactive watch dashboard
python3 -m esim_tm ui --no-browser
```

All commands support `--json` for machine-readable output.

---

## 8. Testing

### Automated Test Suite

The project maintains 133 automated tests across 21 test modules covering unit, integration, and cross-platform scenarios:

```bash
# Run full test suite
python3 -m pytest -v
```

| Platform | Collected | Passed | Skipped | Failed |
| :--- | :---: | :---: | :---: | :---: |
| Ubuntu 22.04 LTS (Docker, Python 3.10) | 133 | **131** | 2 | 0 |
| Windows 11 (Bare-metal, Python 3.10) | 133 | **131** | 2 | 0 |

The 2 conditionally skipped tests (`test_real_ngspice_execution_if_present`, `test_real_ghdl_execution_if_present`) require the respective binaries to be installed on the host. When binaries are present, all 133 tests pass.

### Test Modules

| Module | Coverage Area |
| :--- | :--- |
| `tests/test_discovery.py` | Multi-source tool discovery chain |
| `tests/test_fingerprint.py` | SHA-256 fingerprinting and manifest |
| `tests/test_matching.py` | Function-aware weighted matching |
| `tests/test_health.py` | Function health evaluation |
| `tests/test_smoke.py` | L1–L3 smoke test framework |
| `tests/test_transaction.py` | Transactional install/rollback state machine |
| `tests/test_updates.py` | Upstream candidate inspection and throttling |
| `tests/test_risk.py` | Per-tool risk assessment |
| `tests/test_path_and_crossplatform.py` | PATH management, Chocolatey/Homebrew adapters |
| `tests/test_config.py` | Configuration loading and overrides |
| `tests/test_cli.py` | CLI argument parsing and subcommands |
| `tests/test_db.py` | SQLite audit trail and history |
| `tests/test_adapters.py` | Package adapter command construction |
| `tests/test_versions.py` | Version normalisation and comparison |
| `tests/test_manifest.py` | Environment manifest building |
| `tests/test_registry.py` | Verified registry lookup and storage |
| `tests/test_report.py` | Report generation (text and JSON) |
| `tests/test_gears.py` | SVG watch-face dial rendering |
| `tests/test_trace.py` | Execution trace logging |
| `tests/test_bug_fixes.py` | Regression tests |
| `tests/test_task6.py` | Cross-platform adapter integration |

### Actual eSim Validation (Separate from Automated Tests)

In addition to the automated test suite, a 10-task end-to-end validation was performed in a live Ubuntu 22.04 Docker environment with real tool installations and genuine circuit simulations. This validation is documented separately in [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) and covers installation, simulation, rollback, and audit trail verification with actual terminal evidence.

---

## 9. Documentation & Resources

| Resource | Link |
| :--- | :--- |
| Technical Design Document | [docs/DESIGN.md](docs/DESIGN.md) |
| End-to-End Validation Report | [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) |
| Real Installation Test Evidence | [docs/REAL_INSTALLATION_TEST.md](docs/REAL_INSTALLATION_TEST.md) |
| Demonstration Walkthrough | [docs/DEMO.md](docs/DEMO.md) |
| Comprehensive Project Report | [eSim_Automated_Tool_Manager_Report.docx](eSim_Automated_Tool_Manager_Report.docx) |
| Interactive Web Interface | [esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app) |
| Video Demonstration | [YouTube Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s) |
| Presentation Slides | [Google Slides](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing) |
