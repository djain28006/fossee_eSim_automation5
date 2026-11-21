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
- **Manages** transactional updates and installations on Linux (APT) with pre-flight snapshots and automatic rollback on verification failure.

---

## 2. Key Features

- **Function-Centric Weighting (Core Contribution):** Evaluates environment compatibility and health according to the user's active workflow (e.g., analog simulation vs. PCB design) rather than treating all tools as equally critical.
- **Deterministic Fingerprinting:** Generates reproducible canonical SHA-256 hashes (`short_id`) to track and verify configuration drift.
- **Progressive Smoke Tests (L1–L4):** Validates real simulation execution (Ngspice transient analysis, GHDL VHDL behavioral simulation, KiCad CLI export, Verilator compilation) with fail-fast execution.
- **Transactional Package Safety:** Records pre-flight state snapshots in SQLite and triggers automatic rollback when post-change smoke tests fail.
- **Dual Visual Interfaces:** Provides a static SVG gear dial (`--gears`) and a live mechanical watch dashboard (`ui`).

---

## 3. Requirement Coverage

| Requirement | Status | Scope & Verification Command |
| :--- | :--- | :--- |
| **Req 1: Tool Installation & Versioning** | **Implemented** | Linux/APT live; Windows and macOS dry-run only.<br>`python3 -m esim_tm install ngspice --dry-run` |
| **Req 2: Update & Upgrade** | **Implemented** | Linux/APT candidate inspection and prioritisation.<br>`python3 -m esim_tm check-updates --force` |
| **Req 3: Configuration Handling** | **Implemented** | Tool discovery, validation, user override (`esim-tm.toml`) validation, and safe user-level PATH management with export and backup/restore.<br>`python3 -m esim_tm path list` / `python3 -m esim_tm config validate` |
| **Req 4: Dependency Checker** | **Implemented** | 4-level smoke testing, missing-tool alerts, function health evaluation.<br>`python3 -m esim_tm doctor` |
| **Req 5: User Interface** | **Implemented** | CLI, SQLite history log, text/JSON reports, and SVG/HTML watch dashboards.<br>`python3 -m esim_tm doctor --gears` / `python3 -m esim_tm ui --no-browser` |
| **Req 6 (Optional): Cross-Platform Support** | **Partial** | APT live; Chocolatey & Homebrew command generation, search, info, and dry-run validation; Windows Registry discovery validated live.<br>`python -m esim_tm path list` (Windows) |

---

## 4. Function-Centric Weighting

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

## 5. Installation & Quick Start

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

### Safe Diagnostic Commands
```bash
# 1. Discover installed tools across PATH, standard paths, and registry
python3 -m esim_tm discover

# 2. Inspect canonical environment fingerprint
python3 -m esim_tm fingerprint

# 3. Match against verified configurations for target workflows
python3 -m esim_tm match --functions analog_simulation,digital_simulation

# 4. Run progressive smoke tests and system health diagnostic
python3 -m esim_tm doctor --functions analog_simulation

# 5. Check available updates with pre-flight risk evaluation
python3 -m esim_tm check-updates --force

# 6. Safe user-level PATH inspection and configuration validation
python3 -m esim_tm path list
python3 -m esim_tm config validate

# 7. Safe dry-run package operation (simulated, no system modifications)
python3 -m esim_tm install ngspice --dry-run
```

---

## 6. Testing

The project maintains comprehensive unit, integration, and platform test suites:

```bash
# Run full test suite
python3 -m pytest -v
```

### Verified Results
- **Ubuntu 22.04 LTS (Docker, Python 3.10):** `133 passed` (100% pass rate across all 133 collected tests).
- **Windows 11 (Bare-metal host, Python 3.10/3.11):** `131 passed, 2 skipped` (the 2 skipped tests require live Linux root/APT access).

---

## 7. Limitations

- **L4 eSim Integration:** Level 4 smoke testing is currently an integration stub returning `SKIPPED` (the eSim IPC/socket mechanism is not verified end-to-end).
- **Package Management:** Live package installation, updates, and rollbacks are supported only on Linux via `apt-get`. Windows (`choco`) and macOS (`brew`) adapters provide command construction and `--dry-run` inspection only.
- **Rollback Mechanism:** Rollback depends on locally cached package archives (`.deb`) or accessible upstream repositories. If the previous package version is unavailable in cache or repository indices, `ROLLBACK_INCOMPLETE` is returned.
- **Registry Scope:** The verified registry (`data/compat.json`) currently stores configurations validated during evaluation; community registry synchronization is future work.
- **Configuration Scope:** `esim-tm` does not mutate persistent system environment variables or system PATH configurations.

---

## 8. Documentation & Resources

- **Technical Design Document:** [docs/DESIGN.md](docs/DESIGN.md)
- **Demonstration Walkthrough:** [docs/DEMO.md](docs/DEMO.md)
- **Live Installation Test Report:** [docs/REAL_INSTALLATION_TEST.md](docs/REAL_INSTALLATION_TEST.md)
- **Comprehensive Project Report:** [eSim_Automated_Tool_Manager_Report.docx](eSim_Automated_Tool_Manager_Report.docx)
- **Interactive Web Interface:** [https://esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app)
- **Video Demonstration:** [YouTube Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s)
- **Presentation Slides:** [Google Slides](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing)
