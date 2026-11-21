# Automated Tool Manager for eSim (`esim-tm`)

An automated management layer for discovering, verifying, diagnosing, and safely updating the external EDA toolchain that eSim depends on — Ngspice, KiCad, GHDL, Verilator, and Python.

| Item | Details |
| :--- | :--- |
| **Task** | eSim Semester Long Internship — Autumn 2026, Task 5: Automated Tool Manager |
| **Candidate** | Danish Sanjay Jain (`danishsjain@gmail.com`) |
| **Date** | 22/11/2026 |
| **Live Interface** | [esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app) |
| **Video Demo** | [YouTube Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s) |
| **Slides** | [Google Slides Presentation](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing) |
| **Repository Access** | Access invitation sent to GitHub users `Eyantra698Sumanto` and `OfficialVarad` |

---

## Core Contributions

### 1. Function-Centric Compatibility Engine

Rather than applying a uniform pass/fail check across all tools, `esim-tm` weights each tool by its operational necessity for the user's active eSim workflow (`config/functions.toml`):

| Workflow | Ngspice | KiCad | GHDL | Verilator | Python |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `analog_simulation` | **0.50** | 0.30 | — | — | 0.20 |
| `digital_simulation` | 0.20 | — | **0.40** | **0.20** | 0.20 |
| `schematic_capture` | — | **0.70** | — | — | 0.30 |
| `pcb_design` | — | **0.90** | — | — | 0.10 |

This governs **compatibility distance** (missing GHDL does not penalise analog simulation), **health status** (aggregated into `WORKING` / `DEGRADED` / `BROKEN` per workflow), and **update risk** (flags higher risk when updating core dependencies of frequently used functions).

### 2. Progressive Tool Health Diagnostics (L1–L4)

A four-level diagnostic architecture that goes beyond checking whether a binary exists:

| Level | Test | Example |
| :--- | :--- | :--- |
| **L1** Presence | Binary found on PATH or standard directories | `which ngspice` → `/usr/bin/ngspice` |
| **L2** Version | Launches tool and parses version output | `ngspice-36` parsed and normalised |
| **L3** Functional | Executes real simulation workload | Ngspice DC op-point, GHDL VHDL compile, Verilator lint |
| **L4** Integration | Verifies eSim application simulation workflow | Real eSim `Examples/RC` deck execution via `NgspiceWidget` contract (raw + `plot_data_v.txt`) |

```bash
python3 -m esim_tm doctor --functions analog_simulation
```

### 3. Transaction-Safe Installation & Rollback

Every package operation follows a state machine: **Snapshot → Apply → Verify → Commit** or **Rollback**.

```
┌──────────┐    ┌───────┐    ┌────────┐    ┌────────┐
│ SNAPSHOT  │───▶│ APPLY │───▶│ VERIFY │───▶│ COMMIT │  (L1–L3 pass)
│ (SQLite)  │    │ (APT) │    │(Smoke) │    │ (good) │
└──────────┘    └───────┘    └───┬────┘    └────────┘
                                 │ FAIL
                            ┌────▼─────┐
                            │ ROLLBACK │  (auto-restore)
                            │(RESTORED)│
                            └──────────┘
```

If post-installation smoke tests fail, the previous environment is automatically restored. All lifecycle events are durably recorded in a SQLite audit trail.

### 4. Environment Fingerprinting & Registry Matching

Builds a canonical environment manifest and computes a deterministic SHA-256 fingerprint. The fingerprint is matched against a registry of known-good configurations using function-aware weighted distance scoring.

```bash
python3 -m esim_tm fingerprint
# Short ID: 076e1df4
# Readable: esim-unknown|ghdl1.0|kicad-none|ngspice36|verilator4.038|py3.10|ubuntu22.04
```

### 5. Live Tool Monitoring Dashboard

A self-contained HTML dashboard displays real-time tool health, L-level smoke test results, risk classifications, and workflow status. Powered by `live_env.js` telemetry generated from the actual system state.

```bash
python3 -m esim_tm ui --no-browser     # Generate dashboard
python3 -m esim_tm doctor --gears      # Static SVG diagnostic dial
```

### Additional Capabilities

| Capability | Description |
| :--- | :--- |
| PATH Management | Inspect, add, remove PATH entries with duplicate prevention, OS-critical directory protection, backup/restore, and shell export snippets |
| Configuration Validation | Validates `esim-tm.toml` user overrides with TOML syntax and tool-path existence checks |
| Cross-Platform Adapters | Linux/APT (live), Windows/Chocolatey (dry-run), macOS/Homebrew (dry-run); Windows Registry discovery |
| SQLite Audit History | Full environment history with snapshot/commit pairs and timestamped action log |
| JSON Output | All 14 CLI subcommands support `--json` for machine-readable output and CI integration |

---

## Architecture

![System Architecture](docs/architecture.png)

The codebase is organised into 17 modules across discovery, fingerprinting, matching, health evaluation, smoke testing, transaction management, platform adapters (APT/Chocolatey/Homebrew), PATH management, and UI generation. See [docs/DESIGN.md](docs/DESIGN.md) for the full technical design.

---

## Requirement Coverage & Verification

| Req | Description | Status | Verification Scope |
| :---: | :--- | :---: | :--- |
| 1 | Tool Installation & Versioning | ✅ | Linux/APT live validated; Windows/macOS dry-run only |
| 2 | Update & Upgrade | ✅ | APT candidate inspection with risk-sorted prioritisation |
| 3 | Configuration Handling | ✅ | PATH management, `esim-tm.toml` validation, backup/restore |
| 4 | Dependency Checker | ✅ | L1–L3 progressive smoke testing, function health evaluation |
| 5 | User Interface | ✅ | CLI (14 subcommands), SQLite history, text/JSON reports, SVG/HTML dashboards |
| 6 | Cross-Platform *(optional)* | Partial | Chocolatey & Homebrew command generation and dry-run; live install on Linux only |

---

## Validation Results

A 10-task end-to-end validation was performed in a live Ubuntu 22.04 Docker environment with real tool installations and genuine circuit simulations. **All 10 tasks passed.** Full evidence: [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md).

| # | Task | Status |
| :---: | :--- | :---: |
| 1 | Environment baseline & tool discovery | ✅ |
| 2 | Configuration & PATH management | ✅ |
| 3 | Health diagnosis (L1–L3 smoke tests) | ✅ |
| 4 | Real Ngspice 36 installation via `esim-tm` | ✅ |
| 5 | Actual analog RC circuit simulation | ✅ |
| 6 | Real GHDL 1.0 installation + digital smoke tests | ✅ |
| 7 | Update management (`check-updates --force`) | ✅ |
| 8 | Simulated failure → automatic rollback → RESTORED | ✅ |
| 9 | SQLite audit trail (25 entries, multi-session) | ✅ |
| 10 | Live telemetry dashboard generation | ✅ |

**Key evidence highlights:**

- **Analog simulation:** An RC low-pass filter (1 kΩ, 10 nF) simulated through `esim-tm`-installed `ngspice-36` produced physically correct transient results — capacitor charges to 4.86 V at 50 µs (5τ) and decays to 0.28 V at 100 µs.
- **Digital simulation:** `ghdl 1.0` installed and passed L1–L3 smoke tests; `digital_simulation` function status: `WORKING`.
- **Rollback:** Simulated update failure triggered automatic rollback; fingerprint `076e1df4` remained identical before and after — zero data loss confirmed.

### Automated Tests

141 tests across 22 modules; **141 passed in Docker (Ubuntu 22.04)**; **138 passed, 3 conditionally skipped** on Windows 11 (requiring Linux binaries). Zero failures reported on either platform.

```bash
python3 -m pytest -v    # 141 passed in Docker / 138 passed, 3 skipped on Windows
```

---

## Quick Start

**Prerequisites:** Python 3.10+ (standard library only; `tomli` for Python < 3.11).

```bash
git clone https://github.com/djain28006/fossee_eSim_automation5.git
cd fossee_eSim_automation5

# Core diagnostic commands (safe, read-only)
python3 -m esim_tm discover                            # Detect installed tools
python3 -m esim_tm fingerprint                         # SHA-256 environment fingerprint
python3 -m esim_tm doctor --functions analog_simulation # L1–L4 health check
python3 -m esim_tm check-updates --force               # Query upstream updates
python3 -m esim_tm esim-check                          # eSim EDA toolchain & simulation check

# Package operations (Linux/APT, transactional)
python3 -m esim_tm install ngspice --dry-run           # Safe preview (any platform)
python3 -m esim_tm install ngspice --yes               # Live install with rollback safety

# Environment management
python3 -m esim_tm path list                           # Inspect PATH with tool detection
python3 -m esim_tm config validate                     # Validate esim-tm.toml
python3 -m esim_tm history --limit 10                  # SQLite audit trail
python3 -m esim_tm ui --no-browser                     # Generate live dashboard
```

All commands support `--json` for machine-readable output. Full CLI reference: [docs/DEMO.md](docs/DEMO.md).

---

## Limitations

- **Windows/macOS installation** — Chocolatey and Homebrew adapters provide command construction and dry-run only; native live installation is not yet validated.
- **eSim GUI interactive execution** — Fully verified in Docker with Xvfb virtual display: the real eSim PyQt6 application launches, opens the RC project, triggers Ngspice simulation via the GUI Simulate action, and renders waveform plots in the DockArea. Screenshots captured as evidence (see [docs/ESIM_INTEGRATION.md](docs/ESIM_INTEGRATION.md#5-real-interactive-gui-simulation-docker--xvfb--novnc)).
- **KiCad** — Not installed in the Docker validation environment; `pcb_design` and `schematic_capture` workflows are reported as `BROKEN` accordingly.
- **Verilator telemetry status** — L1–L3 smoke tests all pass (`HEALTHY`), but the live dashboard flags it as `DEGRADED` because it was not present in the closest registry entry. This is correct risk-engine behaviour, not a defect.

See [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) and [docs/ESIM_INTEGRATION.md](docs/ESIM_INTEGRATION.md) for detailed findings.

---

## Documentation

| Resource | Link |
| :--- | :--- |
| Technical Design | [docs/DESIGN.md](docs/DESIGN.md) |
| Validation Report | [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) |
| eSim Application Integration | [docs/ESIM_INTEGRATION.md](docs/ESIM_INTEGRATION.md) |
| Installation Evidence | [docs/REAL_INSTALLATION_TEST.md](docs/REAL_INSTALLATION_TEST.md) |
| Demo Walkthrough | [docs/DEMO.md](docs/DEMO.md) |
| Project Report | [eSim_Automated_Tool_Manager_Report.docx](eSim_Automated_Tool_Manager_Report.docx) |
| Live Web Interface | [esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app) |
| Video Demo | [YouTube Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s) |
| Slides | [Google Slides](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing) |
