# Automated Tool Manager for eSim (esim-tm)

A Python-based tool management system for discovering, verifying, configuring and managing external dependencies used by eSim.

---

## 1. Problem Statement

eSim relies on several independent open-source EDA tools (such as Ngspice, KiCad, GHDL, Verilator and Python) for circuit simulation, schematic capture and PCB design. Managing these tools presents common operational challenges:

- **Multiple External Tools**: Each dependency has its own installation method, release cadence and system requirements.
- **Version Compatibility**: Tool syntax and behavior differ between versions (e.g., Ngspice 36 vs 38), causing circuit netlists that work on one machine to fail on another.
- **Path and Configuration Issues**: Tools installed in non-standard locations may not be detected by eSim.
- **Disruptive Updates**: System package upgrades can update tools without safety checks, potentially breaking working setups.
- **Diagnostic Difficulty**: Distinguishing between an executable being present on `$PATH` and actually being functionally operational requires dedicated testing.

---

## 2. Key Features

| Feature | Description | Implementation Scope |
| :--- | :--- | :--- |
| **Tool Discovery** | Detects external tools across a 7-stage search chain and extracts normalized versions. | All platforms |
| **Environment Fingerprinting** | Computes a canonical SHA-256 hash and readable ID from sanitized system metadata. | All platforms |
| **Compatibility Matching** | Computes nearest-neighbor distance against verified environments in `data/compat.json`. | All platforms |
| **Function-Centric Risk Assessment** | Evaluates risk per tool weighted by active eSim workflows. | All platforms |
| **Multi-Level Health Checks** | Sequential smoke test framework: L1 (Presence), L2 (Launch), L3 (Minimal operation), L4 (Integration check). | All platforms (L4 is a plug-in hook) |
| **Function-Wise Health Reporting** | Evaluates workflows (`analog_simulation`, `pcb_design`, etc.) as `WORKING`, `DEGRADED`, or `BROKEN`. | All platforms |
| **Update Management** | Checks upstream repositories for candidate versions with pre-flight risk checks. | All platforms |
| **Transactional Installation & Rollback** | State-machine install/update flow with automated rollback on health regression. | Linux (APT live); Windows/macOS (dry-run) |
| **State History & Audit Logs** | SQLite database (`data/history.db`) recording environments, test runs, and actions. | All platforms |
| **Package Manager Adapters** | Polymorphic abstraction for OS package managers. | Linux APT (live); Chocolatey & Homebrew (dry-run) |

---

## 3. Function-Centric Weighting System (USP)

In eSim, no single tool is equally important across all engineering tasks:
- An analog circuit simulation requires **Ngspice** and **Python**, while **KiCad** PCB routing is irrelevant to that simulation run.
- Conversely, a printed circuit board layout depends heavily on **KiCad**, while digital simulators like **GHDL** play no role.
- Configurable weights prioritize compatibility checks and diagnostic attention based on what the user is actually doing, rather than treating all tools as equally critical.

### Function–Tool Weight Matrix

The matrix from `config/functions.toml` defines tool weights per eSim function (each row sums to 1.0):

| eSim Function | Ngspice | KiCad | GHDL | Python |
| :--- | :---: | :---: | :---: | :---: |
| `analog_simulation` | 0.50 | 0.30 | - | 0.20 |
| `digital_simulation` | 0.30 | - | 0.40 | 0.30 |
| `schematic_capture` | - | 0.70 | - | 0.30 |
| `pcb_design` | - | 0.90 | - | 0.10 |

*(Note: Baseline weights are expert-judgement placeholders in `config/functions.toml` and can be adjusted per deployment.)*

### Applications
- **Function-Aware Compatibility Matching**: Normalizes tool weights dynamically based on active user workflows, ignoring irrelevant tool mismatches.
- **Function-Wise Health Reporting**: Diagnoses system status per workflow (`WORKING`, `DEGRADED`, or `BROKEN`) using mandatory dependencies in `config/mandatory.toml`.
- **Smart Smoke-Test Prioritization**: Skips expensive functional checks for tools that are irrelevant to the selected workflows.
- **Function-Aware Update Prioritization**: Evaluates upstream package updates against active workflows, warning when an update affects a high-impact dependency.

*Optional Risk Score Formula*:
$$\text{Risk}(\text{tool}) = \frac{\sum (\text{usage} \times \text{weight} \times \text{mismatch})}{\sum (\text{usage} \times \text{weight})}$$

---

## 4. Technology Stack

- **Python 3.10+**: Core programming language.
- **Python Standard Library**: Primary runtime (`tomllib` / `tomli`, `dataclasses`, `sqlite3`, `subprocess`, `hashlib`, `concurrent.futures`, `argparse`). Zero external production dependencies.
- **SQLite**: Local persistence for environment snapshots and audit history (`data/history.db`).
- **TOML**: Declarative configuration for tools, functions, mandatory dependencies, and settings.
- **Pytest**: Automated test framework.
- **Package Adapters**: APT (Debian/Ubuntu Linux live operations), Chocolatey (Windows command builder / dry-run), Homebrew (macOS command builder / dry-run).

---

## 5. Project Structure

```text
fossee_eSim_automation5/
├── config/              # TOML configs: tools, functions, mandatory rules, matching weights, settings
├── data/                # Local verified registry (compat.json) and SQLite database (history.db)
├── docs/                # Detailed technical design (DESIGN.md) and demonstration guide (DEMO.md)
├── esim_tm/             # Core Python package (CLI, engines, package adapters, smoke tests)
├── tests/               # Pytest unit and integration test suite
├── esim-tm.toml.example # Template for optional user configuration overrides
└── README.md            # Project overview and quickstart guide
```

---

## 6. Installation and Usage

### Setup

```bash
git clone https://github.com/djain28006/fossee_eSim_automation5.git
cd fossee_eSim_automation5
python --version   # Requires Python 3.10+
python -m esim_tm --help
```

### Key CLI Commands

- `python -m esim_tm discover` — Scan the host system to find external EDA tools and report their versions and installation sources.
- `python -m esim_tm fingerprint` — Generate an anonymized environment manifest and canonical SHA-256 fingerprint.
- `python -m esim_tm match` — Compare the current environment against verified registry entries using function-aware weights.
- `python -m esim_tm risk` — Calculate per-tool functional risk scores for active eSim workflows.
- `python -m esim_tm doctor` — Run multi-level smoke tests (L1–L4) and report per-function operational health.
- `python -m esim_tm check-updates` — Check upstream repositories for available tool updates with pre-flight risk evaluation.
- `python -m esim_tm history` — View recorded environment snapshots and operational transaction logs from SQLite.
- `python -m esim_tm rollback` — Restore the system to a previous snapshot or last known-good configuration.

For a step-by-step walkthrough of these commands, see [docs/DEMO.md](docs/DEMO.md). For detailed technical specifications, see [docs/DESIGN.md](docs/DESIGN.md).

---

## 7. Testing

The project includes an automated test suite executed with Pytest:

```bash
pytest -v
```

**Current Test Results:**
- **Collected**: 109 test items
- **Passed**: 108 passed
- **Skipped**: 1 skipped (`test_real_ngspice_execution_if_present` skips when Ngspice is not found on `$PATH`)
- **Failed**: 0 failed

Tests execute in isolated temporary directories (`tmp_path`) to prevent modification of production data files.

---

## 8. Limitations

- **Registry Scope**: Registry entries represent previously verified configurations; they provide historical evidence of compatibility, not a guarantee for every machine.
- **Workload Coverage**: Smoke tests (L3) cover minimal synthetic workloads (e.g., DC OP simulation for Ngspice); they do not exercise every advanced eSim simulation model.
- **Platform Package Mutation**: Live package installation, removal, and dependency tracking are implemented for Debian/Ubuntu (APT). Windows (Chocolatey) and macOS (Homebrew) adapters currently provide command building and dry-run execution.
- **Integration Scope**: Full eSim desktop GUI integration and complete L4 project-level netlist sweeps are future work.

---

## 9. Future Scope

- **eSim Desktop GUI Integration**: Embedding diagnostic reports and update prompts directly into the eSim desktop interface.
- **Expanded Compatibility Registry**: Supporting community-contributed verified environment manifests.
- **Deeper Integration Testing**: Running full multi-sheet eSim project netlist sweeps in L4 testing.
- **Expanded Platform Adapters**: Live package management support for Windows Chocolatey, macOS Homebrew, Arch Pacman, and Fedora DNF.

---

## 10. License and Acknowledgements

This project is developed for [eSim](https://esim.fossee.in/), an open-source initiative by **FOSSEE, IIT Bombay**. Released under the **GNU General Public License v3.0 (GPLv3)**.

### Acknowledgements
- **FOSSEE, IIT Bombay** for the eSim platform.
- **Ngspice, KiCad, GHDL, Verilator, and Python** communities for their open-source EDA tools.
