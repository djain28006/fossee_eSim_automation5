# Automated Tool Manager for eSim (`esim-tm`)

An automated management layer for discovering, verifying, diagnosing, and safely updating the external Electronic Design Automation (EDA) toolchain that eSim depends on — Ngspice, KiCad, GHDL, Verilator, and Python. Developed using only the Python standard library (zero external dependencies) with deterministic SHA-256 environment fingerprinting and transactional rollback safety.

| Item | Details |
| :--- | :--- |
| **Task** | eSim Winter Internship 2026 — Task 5: Automated Tool Manager |
| **Candidate** | Danish Sanjay Jain (`danishsjain@gmail.com`) |
| **Date** | 22/11/2026 |
| **Repository Visibility** | Private (Collaborator access granted to `Eyantra698Sumanto` and `OfficialVarad`) |

---

## Submission Resources

| # | Resource | Link | Description |
| :-: | :--- | :--- | :--- |
| 1 | **GitHub Repository** | [djain28006/fossee_eSim_automation5](https://github.com/djain28006/fossee_eSim_automation5) | Source repository (Private) |
| 2 | **Project Report (PDF / DOCX)** | [Google Drive (View Online)](https://drive.google.com/file/d/1XlsupbYVddKHMQWd_a0qakSPw9LTBlbJ/view?usp=sharing) · [`docs/01_Project_Report.pdf`](docs/01_Project_Report.pdf) · [`docs/01_Project_Report.docx`](docs/01_Project_Report.docx) | Full screening project report document (22 pages) |
| 3 | **Presentation (PPT)** | [`docs/02_Project_Presentation.pptx`](docs/02_Project_Presentation.pptx) · [Google Slides](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing) | Final project slide deck |
| 4 | **YouTube Demo** | [YouTube Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s) | End-to-end video walkthrough |
| 5 | **Live Dashboard** | [esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app) | Live deployed telemetry dashboard |
| 6 | **System Design** | [`docs/03_DESIGN.md`](docs/03_DESIGN.md) | Technical architecture & module breakdown |
| 7 | **Execution Guide** | [`docs/04_DEMO.md`](docs/04_DEMO.md) | Reproduction guide & CLI reference |
| 8 | **Validation Report** | [`docs/05_VALIDATION_REPORT.md`](docs/05_VALIDATION_REPORT.md) | 10/10 live validation task evidence |
| 9 | **eSim Integration Evidence** | [`docs/06_ESIM_INTEGRATION.md`](docs/06_ESIM_INTEGRATION.md) | Headless & real GUI simulation evidence |
| 10 | **Live Installation Test** | [docs/07_REAL_INSTALLATION_TEST.md](docs/07_REAL_INSTALLATION_TEST.md) | Genuine Linux APT installation & verification logs |

---

## 1. Core Innovation: Function-Centric Weighting

Traditional package managers apply a uniform pass/fail metric. In contrast, `esim-tm` weights each tool by its operational necessity for the user's active eSim workflow (`config/functions.toml`):

| Workflow | Most Important Dependency | Relative Weight | Operational Role |
| :--- | :--- | :---: | :--- |
| **Analog simulation** | Ngspice | **0.50** | Transient, AC & DC circuit solver |
| **Digital simulation** | GHDL | **0.40** | VHDL simulation & analysis |
| **Schematic capture** | KiCad (`eeschema`) | **0.70** | Schematic diagram & netlist generator |
| **PCB design** | KiCad (`pcbnew`) | **0.90** | Board layout & routing engine |

### Complete Weight Matrix

| Workflow | Ngspice | KiCad | GHDL | Verilator | Python |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `analog_simulation` | **0.50** | 0.30 | — | — | 0.20 |
| `digital_simulation` | 0.20 | — | **0.40** | **0.20** | 0.20 |
| `schematic_capture` | — | **0.70** | — | — | 0.30 |
| `pcb_design` | — | **0.90** | — | — | 0.10 |

The same weights simultaneously govern:
- **Compatibility Matching:** Missing GHDL does not penalize analog simulation; missing KiCad immediately breaks PCB design.
- **Workflow Health:** Aggregated per workflow into `WORKING`, `DEGRADED`, or `BROKEN`.
- **Targeted Smoke Testing:** Runs functional tests only for tools relevant to selected workflows.
- **Update Prioritization:** Ranks update risk by the importance of the tool to active workflows.

---

## 2. Key Features & Architecture

- **Automated Tool Discovery:** Deterministic discovery chain across system PATH, standard directories, package managers, and Windows Registry.
- **Progressive Health Diagnostics (L1–L4):** L1 Presence $\to$ L2 Version check $\to$ L3 Standalone functional simulation $\to$ L4 Genuine eSim project execution.
- **Transaction-Safe Package Operations:** State-machine lifecycle (**Snapshot $\to$ Apply $\to$ Verify $\to$ Commit / Rollback**) with automatic restore if verification fails.
- **Configuration & PATH Management:** Safe PATH editing with OS-critical directory protection, duplicate prevention, and user override validation (`esim-tm.toml`).
- **Telemetry Dashboard & Visual Dial:** Self-contained live HTML dashboard (`docs/index.html` via `docs/live_env.js`) and SVG diagnostic gear dials.

[![eSim-TM System Architecture](docs/architecture.png)](docs/03_DESIGN.md)
*Figure 1: High-level system architecture — click to open full technical design in [`docs/03_DESIGN.md`](docs/03_DESIGN.md).*

---

## 3. Task 5 Requirement Coverage

| Req | Requirement | Status | Verification Scope |
| :---: | :--- | :---: | :--- |
| **1** | Tool Installation & Versioning | ✅ PASS | Linux/APT live validated with version pinning; Windows/macOS dry-run |
| **2** | Update & Upgrade Management | ✅ PASS | Upstream APT candidate inspection with impact risk prioritization and throttling |
| **3** | Configuration & PATH Handling | ✅ PASS | PATH inspection/editing, OS-critical directory protection, `esim-tm.toml` validation |
| **4** | Dependency Checker & Diagnostics | ✅ PASS | L1–L4 progressive smoke tests, function-centric health evaluation (`doctor`) |
| **5** | User Interface & Reporting | ✅ PASS | 14 CLI subcommands with `--json`, SQLite audit trail, SVG dial, HTML dashboard |
| **6** | Cross-Platform *(optional)* | Partial | APT live; Chocolatey and Homebrew command generation and dry-run safety |

---

## 4. Verification & Test Metrics

| Environment | Result | Pass Rate | Execution Time |
| :--- | :---: | :---: | :---: |
| **Docker (Ubuntu 22.04 LTS)** | **141 passed, 0 failed** | **100%** | 28.95s |
| **Windows 11** | **138 passed, 3 skipped, 0 failed** | **100% of executed tests** | 21.43s |

- **Zero Test Failures** across all platforms (the 3 skipped tests on Windows require Linux-native binaries: ngspice, ghdl).
- **10/10 Validation Tasks Passed** in live Docker environment, including real Ngspice 36 installation, GHDL 1.0 setup, and simulated failure rollback (see [`docs/05_VALIDATION_REPORT.md`](docs/05_VALIDATION_REPORT.md)).

```bash
python3 -m pytest -v
```

---

## 5. Quick Start

**Runtime prerequisites:** Python 3.10+ (standard library only; no external runtime dependencies).
**Testing prerequisite:** pytest.

```bash
git clone https://github.com/djain28006/fossee_eSim_automation5.git
cd fossee_eSim_automation5

# Diagnostic & Discovery Commands (safe, read-only)
python3 -m esim_tm discover                             # Detect installed EDA tools
python3 -m esim_tm fingerprint                          # SHA-256 canonical environment fingerprint
python3 -m esim_tm doctor --functions analog_simulation  # L1–L4 health diagnostics
python3 -m esim_tm esim-check                           # eSim toolchain & simulation check
python3 -m esim_tm check-updates --force                # Query upstream tool updates

# Package Operations (Linux/APT, transactional)
python3 -m esim_tm install ngspice --dry-run            # Safe command preview
python3 -m esim_tm install ngspice --yes                # Live install with rollback safety

# Environment & History
python3 -m esim_tm path list                            # Inspect PATH with tool detection
python3 -m esim_tm history --limit 10                   # SQLite audit trail
python3 -m esim_tm ui --no-browser                      # Generate live dashboard
```

*All commands support `--json` for CI/CD integration. Detailed reference: [`docs/04_DEMO.md`](docs/04_DEMO.md).*

---

## 6. Important Limitations

- **Cross-Platform Package Execution:** Live package installation and rollback are fully validated on Linux (APT). Windows (Chocolatey) and macOS (Homebrew) adapters provide command generation, parameter validation, and dry-run preview.
- **KiCad Environment Availability:** KiCad was intentionally omitted in the minimal Docker validation container; `pcb_design` and `schematic_capture` workflows correctly report `BROKEN`, confirming that the diagnostic engine accurately detects missing mandatory tools.
- **Registry Scope:** The local registry (`data/compat.json`) includes verified configurations for Ubuntu 22.04 environments. A production deployment would connect to a central community registry API.
