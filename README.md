# Automated Tool Manager for eSim (`esim-tm`)

An automated management layer for discovering, verifying, diagnosing, and safely updating the external Electronic Design Automation (EDA) toolchain that eSim depends on — Ngspice, KiCad, GHDL, Verilator, and Python.

| Item | Details |
| :--- | :--- |
| **Task** | eSim Semester Long Internship — Autumn 2026, Task 5: Automated Tool Manager |
| **Candidate** | Danish Sanjay Jain (`danishsjain@gmail.com`) |
| **Date** | 22/11/2026 |
| **Live Interface** | [esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app) |
| **Repository Visibility** | Private (Collaborator access granted to `Eyantra698Sumanto` and `OfficialVarad`) |

---

## 1. Problem Statement & Objective

eSim functions as an orchestrator across independent, multi-decade open-source engineering packages (Ngspice, KiCad, GHDL, Verilator, and Python). Historically, eSim installations have suffered from silent regressions, broken student labs, and untraceable simulation failures due to uncoordinated tool updates, missing dependencies, and PATH drift.

**Objective:** Develop `esim-tm`, a lightweight, privacy-preserving, zero-dependency Python tool manager (Python 3.10+ standard library only) that automatically discovers installed EDA tools, computes deterministic environment fingerprints, evaluates operational health via progressive smoke tests (L1–L4), manages package updates with automatic rollback safety, and diagnoses compatibility through a novel **function-centric weighting model**.

---

## 2. Key Features & Unique Contribution

### Function-Centric Weighting Engine (Core USP)

Traditional package managers apply a uniform pass/fail metric. In contrast, `esim-tm` weights each tool by its operational necessity for the user's active eSim workflow (`config/functions.toml`):

| Workflow | Ngspice | KiCad | GHDL | Verilator | Python |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `analog_simulation` | **0.50** | 0.30 | — | — | 0.20 |
| `digital_simulation` | 0.20 | — | **0.40** | **0.20** | 0.20 |
| `schematic_capture` | — | **0.70** | — | — | 0.30 |
| `pcb_design` | — | **0.90** | — | — | 0.10 |

The same weights drive:
- **Compatibility Matching:** Missing GHDL does not penalize analog simulation; missing KiCad immediately breaks PCB design.
- **Workflow Health:** Aggregated per workflow into `WORKING`, `DEGRADED`, or `BROKEN`.
- **Smart Smoke Testing:** Runs functional tests only for tools relevant to selected workflows.
- **Update Prioritization:** Ranks update risk by the importance of the tool to active workflows.

### Additional Highlights

- **Progressive Health Hierarchy (L1–L4):** L1 Presence $\to$ L2 Version check $\to$ L3 Standalone functional simulation $\to$ L4 Genuine eSim project execution.
- **Transaction-Safe Operations:** State-machine lifecycle (**Snapshot $\to$ Apply $\to$ Verify $\to$ Commit / Rollback**) with automatic rollback to a healthy state if verification fails.
- **Environment Fingerprinting:** Deterministic SHA-256 fingerprint generated from canonical environment manifests (zero user paths or hostnames exposed).
- **Cross-Platform Architecture:** Linux/APT (live validated), Windows/Chocolatey (dry-run), macOS/Homebrew (dry-run), Windows Registry discovery.
- **Live Visual Telemetry:** Standalone HTML dashboard powered by real system state (`docs/index.html` via `docs/live_env.js`) and SVG diagnostic gear dials.

---

## 3. Task 5 Requirement Coverage

| Req | Requirement | Status | Verification Scope |
| :---: | :--- | :---: | :--- |
| **1** | Tool Installation & Versioning | ✅ PASS | Linux/APT live validated with version pinning; Windows/macOS command dry-run |
| **2** | Update & Upgrade Management | ✅ PASS | Upstream APT inspection with function-impact risk prioritization and throttling |
| **3** | Configuration & PATH Handling | ✅ PASS | PATH inspection/editing, OS-critical directory protection, `esim-tm.toml` validation |
| **4** | Dependency Checker & Diagnostics | ✅ PASS | L1–L4 progressive smoke tests, function-centric health evaluation (`doctor`) |
| **5** | User Interface & Reporting | ✅ PASS | 14 CLI subcommands with `--json`, SQLite audit trail, SVG dial, HTML dashboard |
| **6** | Cross-Platform *(optional)* | Partial | APT live; Chocolatey and Homebrew command generation and dry-run safety |

*Complete technical design and module breakdown: see [docs/DESIGN.md](docs/DESIGN.md).*

---

## 4. Quick Start

**Prerequisites:** Python 3.10+ (Standard Library only; no `pip install` required).

```bash
git clone https://github.com/djain28006/fossee_eSim_automation5.git
cd fossee_eSim_automation5

# Diagnostic & Discovery Commands (safe, read-only)
python3 -m esim_tm discover                             # Detect installed EDA tools
python3 -m esim_tm fingerprint                          # SHA-256 canonical environment fingerprint
python3 -m esim_tm doctor --functions analog_simulation  # L1–L4 health diagnostics
python3 -m esim_tm esim-check                           # eSim toolchain & simulation integration check
python3 -m esim_tm check-updates --force                # Check upstream tool package updates

# Transactional Package Operations (Linux/APT)
python3 -m esim_tm install ngspice --dry-run            # Preview planned package command
python3 -m esim_tm install ngspice --yes                # Live install with snapshot & rollback safety

# Environment & History Management
python3 -m esim_tm path list                            # Inspect PATH entries and detected tools
python3 -m esim_tm config validate                      # Validate configuration files
python3 -m esim_tm history --limit 10                   # SQLite audit trail
python3 -m esim_tm ui --no-browser                      # Generate self-contained live dashboard
```

All commands support `--json` for machine-readable output and automated pipeline integration. Full CLI reference: see [docs/DEMO.md](docs/DEMO.md).

---

## 5. Testing & Verification Summary

### Automated Test Suite

- **141 automated tests** across 22 test modules (discovery, manifest, fingerprint, registry, matching, health, risk, smoke L1–L4, transactions, adapters, PATH management, eSim integration, CLI).
- **Docker (Ubuntu 22.04):** `141 passed in 28.95s` (100% pass rate).
- **Windows 11:** `138 passed, 3 skipped in 21.43s` (3 skipped tests require Linux-native binaries: ngspice, ghdl).
- **Zero test failures** across all environments.

```bash
python3 -m pytest -v
```

### eSim Application Integration (L4 & GUI)

- **Headless Application Integration (L4):** Resolves tools via eSim's `maker.CosimConfig`, executes `Examples/RC` using `NgspiceWidget`'s exact argument contract (`ngspice -b -r RC.raw RC.cir.out`), and verifies binary `.raw` output and tabulated transient voltage data (`plot_data_v.txt`).
- **Real Interactive GUI Execution:** Launched the actual eSim PyQt6 desktop application inside Docker with an Xvfb virtual display (`DISPLAY=:99`), opened the RC project, triggered simulation through the GUI menu action (`app_view.ngspice.trigger()`), received the Qt `simulationEndSignal`, and rendered waveform plots in eSim's `DockArea`.
- **Screenshot Evidence:** Captured full desktop ([`esim_gui_desktop.png`](docs/esim_gui_desktop.png)), application window ([`esim_gui_window.png`](docs/esim_gui_window.png)), and plotted waveform dock ([`esim_gui_waveform.png`](docs/esim_gui_waveform.png)).
- Full verification logs and validation steps: see [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) and [docs/ESIM_INTEGRATION.md](docs/ESIM_INTEGRATION.md).

---

## 6. Important Limitations

- **Cross-Platform Package Execution:** Live package installation and rollback are fully validated on Linux (APT). Windows (Chocolatey) and macOS (Homebrew) adapters provide command generation, parameter validation, and dry-run preview.
- **KiCad Installation:** KiCad was intentionally omitted in the minimal Docker validation container; `pcb_design` and `schematic_capture` workflows correctly report `BROKEN`, verifying that the health engine accurately identifies missing mandatory tools.
- **Registry Diversity:** The prototype registry (`data/compat.json`) includes verified configurations for Ubuntu 22.04 environments. A production deployment would connect to a central community registry API.

---

## 7. Video Demonstration & Presentation

### Video Demonstration
A comprehensive walkthrough covering the problem statement, function-centric compatibility engine, live tool installation with automated rollback, and real eSim simulation verification is available on YouTube:
- **YouTube Walkthrough:** [https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s)

### Presentation Slides
- **Google Slides (Online):** [Google Slides Presentation](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing)
- **Local Presentation File:** Included directly in the repository at [`docs/presentation.pptx`](docs/presentation.pptx)

---

## 8. Documentation & Deliverables

| Deliverable | Description | File Link |
| :--- | :--- | :--- |
| **System Architecture & Design** | Complete architecture, 6 fragility gaps, module breakdown, and data schemas | [docs/DESIGN.md](docs/DESIGN.md) |
| **Execution & Demonstration Guide** | Step-by-step reproduction instructions and CLI command reference | [docs/DEMO.md](docs/DEMO.md) |
| **Validation Report** | Evidence for all 10 validation tasks in live Docker environment | [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) |
| **eSim Integration Architecture** | Toolchain launching, headless workflow, real GUI execution, and evidence | [docs/ESIM_INTEGRATION.md](docs/ESIM_INTEGRATION.md) |
| **Presentation Deck** | Final slide deck included in repository | [docs/presentation.pptx](docs/presentation.pptx) |
| **Live Web Interface** | Deployed interactive telemetry dashboard | [esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app) |
| **Project Report** | Full screening project report document | `eSim_Automated_Tool_Manager_Report.docx` |
