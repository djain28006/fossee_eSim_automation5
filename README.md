# Automated Tool Manager for eSim (esim-tm)

A Python-based tool management system for discovering, verifying, configuring and managing external dependencies used by eSim.

---

## 1. Submission Information

| Item | Details |
| :--- | :--- |
| **Task** | eSim Semester Long Internship - Autumn 2026, Task 5: Automated Tool Manager |
| **Candidate** | Danish Sanjay Jain |
| **Email** | danishsjain@gmail.com |
| **College** | SVKM's Dwarkadas J. Sanghvi College of Engineering |
| **Date** | 20/11/2026 |
| **Live Web Interface** | [https://esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app) |
| **Video Demonstration** | [YouTube Video Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s) |
| **Repository Access** | Private repository; access invitation sent to GitHub user Eyantra698Sumanto |

---

## 2. Aim and Problem Statement

### Aim
To develop an automated tool management system (`esim-tm`) that automates the discovery, installation, verification, configuration and lifecycle management of external tools required by eSim (such as Ngspice, KiCad, GHDL, Verilator and Python).

### Problem Statement
eSim relies on several independent external open-source EDA tools to perform schematic capture, circuit simulation, PCB design, and mixed-signal verification. Managing these external dependencies manually creates recurring operational friction:
- **Fragmented Tool Installation**: Each tool follows its own packaging conventions, release cycle, and installation paths.
- **Version Compatibility Uncertainty**: EDA tools undergo syntax and behavioral changes across versions (e.g. Ngspice 36 vs 38), leading to simulation failures when project files move across machines.
- **Configuration and PATH Mismatches**: Valid tools installed in custom locations are frequently missed if PATH or local configurations are not set.
- **Disruptive System Upgrades**: Unchecked package updates can overwrite working dependencies and disrupt active lab environments.
- **Shallow Diagnostics**: An executable being present on `$PATH` does not guarantee that it functions correctly or that its dynamic library dependencies are intact.

---

## 3. Requirements Coverage

The two primary requirements submitted for evaluation are **Req 1 (Tool installation and version management)** and **Req 5 (User interface)**, with **Req 2, 3, 4 and 6 partially covered**.

| FOSSEE Requirement | Status | Where in the Project | Evidence Command |
| :--- | :--- | :--- | :--- |
| **Req 1: Tool installation and version management** | Implemented on Linux/APT; Windows and macOS command builders and dry-run only | `esim_tm/adapters/apt.py`<br/>`esim_tm/transaction.py` | `python3 -m esim_tm install ngspice --dry-run` |
| **Req 2: Update and upgrade** | Partial | `esim_tm/updates.py`<br/>`esim_tm/cli.py` | `python3 -m esim_tm check-updates` |
| **Req 3: Configuration handling** | Partial | `esim_tm/discovery.py`<br/>`esim_tm/config.py` | `python3 -m esim_tm discover` |
| **Req 4: Dependency checker** | Partial | `esim_tm/health.py`<br/>`esim_tm/smoke/` | `python3 -m esim_tm doctor` |
| **Req 5: User interface** | Implemented | `esim_tm/cli.py`<br/>`esim_tm/report.py`<br/>`esim_tm/gears.py`<br/>`docs/index.html` | `python3 -m esim_tm ui`<br/>`python3 -m esim_tm doctor --gears` |
| **Req 6: Optional cross-platform and package managers** | Partial | `esim_tm/adapters/base.py`<br/>`esim_tm/adapters/choco.py`<br/>`esim_tm/adapters/brew.py` | `python3 -m esim_tm install ngspice --dry-run` |

### Detailed Implementation Scope Notes
- **Req 1**: On Linux with APT, pinned version installation, package tracking, pre-change snapshot, post-install verification, and rollback are implemented. On Windows (Chocolatey) and macOS (Homebrew), adapter classes generate commands and execute dry-run planning only.
- **Req 2**: `check-updates` compares installed tool versions against candidate versions reported by the operating system package manager, performs pre-flight compatibility checks, sorts updates by function impact, and enforces rate-limiting (once per 24 hours unless forced). It does not query upstream project websites directly. Silent background installation is intentionally not performed; user approval is required.
- **Req 3**: Implements a prioritized 7-stage discovery chain, path validation via executable checks, configuration loading, and user overrides via `esim-tm.toml`. It does not modify system PATH or environment variables, and eSim's internal configuration files are not altered.
- **Req 4**: Checks mandatory and optional dependencies per eSim function, identifies missing tools, and reports suggested installation commands. It does not perform transitive shared-library tree analysis beyond what the system package manager handles.
- **Req 5**: Features a comprehensive terminal CLI with tabular formatting and JSON output, an SQLite audit log of past actions, an interactive precision mechanical watch web dashboard (`python3 -m esim_tm ui`), and a standalone SVG/HTML watch-face diagnostic dial (`doctor --gears`).
- **Req 6**: APT adapter executes live operations on Debian/Ubuntu Linux. Chocolatey and Homebrew adapters implement the common adapter interface for command generation and dry-run simulation.

---

## 4. Unique Contribution (USP): Fingerprint and Function-Centric Weights

### Concept
The core innovation of `esim-tm` is the combination of:
1. **Fingerprint ("Who am I?")**: A deterministic SHA-256 hash calculated over a sanitized, privacy-preserving manifest containing OS type, architecture, Python version, eSim version, and detected tool versions. Absolute paths, hostnames, and usernames are completely excluded.
2. **Function-Centric Weights ("What matters to me?")**: EDA dependencies do not have uniform importance across all workflows. A user running an analog simulation relies heavily on Ngspice and Python, while KiCad PCB routing has zero impact on that simulation. Treating all dependencies as equally critical leads to false alarms or missed regressions.

The system applies function-centric weights in four distinct operations:
- **Compatibility Matching** (`esim_tm/matching.py`): Calculates vector distance between the current environment and verified registry records, dynamically weighting tools by their relevance to active functions and ignoring differences in irrelevant tools.
- **Function Health Reporting** (`esim_tm/health.py`): Maps tool-level smoke test results (L1-L3) into functional health statuses (`WORKING`, `DEGRADED`, or `BROKEN`) using mandatory tool definitions from `config/mandatory.toml`.
- **Smart Smoke-Test Prioritization** (`esim_tm/smoke/runner.py`): Focuses execution on dependencies relevant to active functions and skips functional tests for irrelevant tools.
- **Update Prioritisation** (`esim_tm/updates.py`): Evaluates candidate package updates against active workflows, sorting updates by their functional impact and warning users when high-impact tools are modified.

### Function–Tool Weight Matrix
The baseline matrix defined in `config/functions.toml` specifies tool weights per eSim function (each row sums to 1.0):

| eSim Function | Ngspice | KiCad | GHDL | Python | Verilator |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `analog_simulation` | 0.50 | 0.30 | - | 0.20 | - |
| `digital_simulation` | 0.30 | - | 0.40 | 0.30 | - |
| `schematic_capture` | - | 0.70 | - | 0.30 | - |
| `pcb_design` | - | 0.90 | - | 0.10 | - |

> **Disclaimer**: The weights and mandatory-tool lists in `config/functions.toml` and `config/mandatory.toml` are expert-judgement placeholders that must be validated against the eSim repository.

### Functional Risk Formula
When comparing the current environment against a verified reference environment, the risk score for a tool is calculated across the selected functions $F$:

$$\text{risk}(\text{tool}) = \frac{\sum_{f \in F} \left( \text{usage}(f) \times \text{weight}(f, \text{tool}) \times \text{mismatch}(\text{tool}) \right)}{\sum_{f \in F} \left( \text{usage}(f) \times \text{weight}(f, \text{tool}) \right)}$$

Where:
- $\text{usage}(f)$ is the function frequency weight (defaults to 1.0 for all selected functions).
- $\text{weight}(f, \text{tool})$ is the tool weight from `config/functions.toml`.
- $\text{mismatch}(\text{tool})$ is 0.0 for identical versions, 0.5 for minor version changes (same major, different minor), and 1.0 for major version changes or missing tools.
- Threshold categorization: `LOW` ($\le 0.29$), `MEDIUM` ($0.30 - 0.59$), `HIGH` ($\ge 0.60$).

#### Worked Example Giving 0.50
Assume a user selects `pcb_design` and `analog_simulation`, with equal usage ($\text{usage} = 1.0$):
- KiCad weights: `pcb_design` = 0.90, `analog_simulation` = 0.30.
- KiCad version mismatch: Installed version is 8.0, reference version is 8.1 (minor version drift $\implies \text{mismatch} = 0.50$).

$$\text{risk}(\text{kicad}) = \frac{(1.0 \times 0.90 \times 0.50) + (1.0 \times 0.30 \times 0.50)}{(1.0 \times 0.90) + (1.0 \times 0.30)} = \frac{0.45 + 0.15}{0.90 + 0.30} = \frac{0.60}{1.20} = 0.50$$

The resulting score is 0.50, correctly categorized as **MEDIUM** risk.

---

## 5. Architecture Overview

`esim-tm` follows a decoupled architecture structured into core modules: CLI dispatch, configuration parsing, tool discovery, fingerprint calculation, compatibility matching, multi-level smoke testing, functional health evaluation, package manager adapters, transactional state management, and visual reporting.

![Architecture Overview](docs/architecture.png)

For a complete architectural breakdown, sequence diagrams, and mathematical specifications, refer to [docs/DESIGN.md](https://github.com/djain28006/fossee_eSim_automation5/blob/main/docs/DESIGN.md).

---

## 6. Prerequisites and Installation

### Tested Environments
The codebase has been verified under the following environments:
- **Operating System**: Ubuntu 22.04 LTS (Docker container and native Linux)
- **Python**: Python 3.10.12 (standard library only; `tomli` is used as a fallback on Python versions below 3.11 for TOML parsing)
- **Ngspice**: Ngspice 36
- **External Dependencies**: Zero runtime pip packages; standard library only. No external API keys or network connection are required for core operations.

---

### Installation Options

#### Option A: Docker on Windows (The Tested Path)
1. Install Docker Desktop on Windows.
2. Clone the repository and navigate into the project directory:
   ```bash
   git clone https://github.com/djain28006/fossee_eSim_automation5.git
   cd fossee_eSim_automation5
   ```
3. Start an interactive Ubuntu 22.04 container mounting the workspace:
   ```bash
   docker run -it --name esimtm -v "${PWD}:/work" -w /work ubuntu:22.04 bash
   ```
4. Inside the container, install system dependencies and test packages:
   ```bash
   apt update && apt install -y python3 python3-pip git ngspice
   pip3 install pytest tomli
   ```

#### Option B: Native Ubuntu / Debian Linux
1. Update apt repositories and install Python and Ngspice:
   ```bash
   apt update && apt install -y python3 python3-pip git ngspice
   pip3 install pytest tomli
   ```
2. Clone the repository and enter the directory:
   ```bash
   git clone https://github.com/djain28006/fossee_eSim_automation5.git
   cd fossee_eSim_automation5
   ```

#### Option C: Native Windows
1. Ensure Python 3.10 or higher is installed and available on `$env:Path`.
2. Clone the repository and install testing dependencies:
   ```powershell
   git clone https://github.com/djain28006/fossee_eSim_automation5.git
   cd fossee_eSim_automation5
   pip install pytest tomli
   ```
3. Tool discovery, fingerprinting, registry lookup, compatibility matching, and reporting function directly on Windows. Package installation commands operate in dry-run mode. Ngspice is optional; if Ngspice is not on the Windows `$env:Path`, the real simulation test is skipped automatically.

---

## 7. Quick Start

Run each command on its own line from the repository root:

```bash
python3 -m esim_tm discover
```
*Expected: Scans the host system for external tools across the discovery chain and prints their status, source, and paths.*

```bash
python3 -m esim_tm fingerprint
```
*Expected: Computes the sanitized environment manifest and deterministic SHA-256 fingerprint hash and readable ID.*

```bash
python3 -m esim_tm doctor --functions analog_simulation --save-verified
```
*Expected: Executes L1-L3 smoke tests for analog simulation, verifies the environment, and writes the record to `data/compat.json`.*

```bash
python3 -m esim_tm lookup
```
*Expected: Queries the local verified registry to check if the current fingerprint has been registered as verified.*

```bash
python3 -m esim_tm match
```
*Expected: Computes nearest-neighbor distance against the registry and displays version differences.*

```bash
python3 -m esim_tm doctor --functions analog_simulation pcb_design
```
*Expected: Evaluates multi-level health across multiple active functions and reports per-function operational status.*

```bash
python3 -m esim_tm install ngspice --dry-run
```
*Expected: Shows the package manager commands that would be executed without modifying the system.*

```bash
python3 -m esim_tm install ngspice --yes
```
*Expected: Executes live installation via APT, records newly installed packages, verifies health, and commits the transaction.*

```bash
python3 -m esim_tm install ngspice --yes --simulate-failure
```
*Expected: Simulates a post-install health verification failure and rolls back installed packages to restore the pre-change snapshot (for demonstration and testing only).*

```bash
python3 -m esim_tm history
```
*Expected: Displays audit log records of past environment snapshots, health evaluations, and package management actions.*

```bash
python3 -m esim_tm doctor --gears
```
*Expected: Generates a standalone, static HTML/SVG watch-face diagnostic report at `reports/esim-tm-gears.html`.*

```bash
python3 -m esim_tm ui
```
*Expected: Inspects the local machine, writes live environment diagnostics to `docs/live_env.js`, and launches the interactive precision mechanical watch dashboard in the default web browser.*

> **Notes**:
> - The `--save-verified` flag modifies `data/compat.json` by adding the verified environment entry.
> - The `--simulate-failure` flag is designed specifically for demonstration and testing of the rollback state machine.

---

## 8. Command Reference

### Subcommands

| Subcommand | Description | Primary Flags |
| :--- | :--- | :--- |
| `discover` | Scan system for external tools and report detected versions | `--json`, `--config-dir`, `--override` |
| `fingerprint` | Generate canonical manifest and SHA-256 fingerprint ID | `--json`, `--config-dir`, `--override` |
| `lookup` | Check if current fingerprint exists in verified registry | `--registry`, `--json` |
| `match` | Calculate nearest verified match and functional diff | `--registry`, `--functions`, `--json` |
| `risk` | Evaluate per-tool functional risk scores and risk tiers | `--registry`, `--functions`, `--json` |
| `doctor` | Run L1-L4 health checks and report function status | `--functions`, `--save-verified`, `--gears`, `--out`, `--json` |
| `ui` | Launch interactive precision mechanical watch dashboard in browser | `--no-browser`, `--out`, `--no-live`, `--json` |
| `check-updates` | Check OS package manager for candidate versions | `--functions`, `--force`, `--json` |
| `install` | Install or pin tool with transactional snapshot & verify | `<tool>`, `--version`, `--dry-run`, `--yes`, `--force`, `--simulate-failure` |
| `update` | Upgrade tool to candidate version with rollback on failure | `<tool>`, `--dry-run`, `--yes`, `--force`, `--simulate-failure` |
| `history` | View recorded environment history and audit logs | `--limit`, `--clear-failures`, `--yes`, `--json` |
| `rollback` | Restore environment to a specified or prior snapshot | `--to`, `--dry-run`, `--yes` |

### Common Flags
- `-h`, `--help`: Display CLI usage instructions, flag descriptions, exit code documentation, and examples.
- `--version`: Display the current version of `esim-tm`.
- `-v`, `--verbose`: Enable detailed log output and display full tracebacks on unexpected errors.
- `--json`: Output structured JSON data for programmatic parsing and pipeline integration.
- `--config-dir <PATH>`: Override the default configuration directory (`config/`).
- `--override <PATH>`: Specify an optional user override TOML file (`esim-tm.toml`).
- `--registry <PATH>`: Override the default compatibility registry path (`data/compat.json`).
- `--db <PATH>`: Override the default SQLite database path (`data/history.db`).

### Exit Codes
- `0`: Success / health checks passed / command completed cleanly.
- `1`: Problem found, function status is BROKEN, or requested action refused.
- `2`: Command-line usage error or invalid arguments.

---

## 9. How to Run the Tests

Execute the automated test suite using pytest:

```bash
python3 -m pytest -q
```

### Test Suite Characteristics
- All tests pass: 114 test items collected (113 passed, 1 skipped automatically when Ngspice is not found on PATH).
- Tests execute in isolated temporary directories (`tmp_path`) and do not read or write the real `data/compat.json` registry or `data/history.db` database.
- A session-level fixture verifies that production registry files remain unchanged throughout the entire test run.

---

## 10. Evaluation Criteria Mapping

| Evaluation Criterion | Implementation Details | Key Files |
| :--- | :--- | :--- |
| **Functionality** | Tool discovery chain, fingerprinting, function-weighted risk calculations, L1-L3 smoke tests, transactional APT install with automated rollback. | `esim_tm/discovery.py`<br/>`esim_tm/health.py`<br/>`esim_tm/transaction.py`<br/>`esim_tm/updates.py`<br/>`esim_tm/smoke/` |
| **Design** | Clean separation of concerns across 8 distinct layers; state machine architecture (`SNAPSHOT -> PREFLIGHT -> APPLY -> VERIFY -> COMMIT / ROLLBACK`); polymorphic package adapters. | `docs/DESIGN.md`<br/>`esim_tm/adapters/base.py`<br/>`esim_tm/transaction.py` |
| **Documentation** | Thorough technical design specification, step-by-step demonstration walkthrough, and structured CLI help with usage examples. | `README.md`<br/>`docs/DESIGN.md`<br/>`docs/DEMO.md` |
| **Creativity** | Function-centric weighting concept, privacy-preserving fingerprinting engine, parametric static SVG watchmaker dial (`doctor --gears`), and precision mechanical watch UI (`docs/index.html` / `python -m esim_tm ui`). | `esim_tm/gears.py`<br/>`esim_tm/functions.py`<br/>`esim_tm/fingerprint.py`<br/>`docs/index.html` |
| **Code Quality** | Standard library only; explicit type hints throughout; isolated test fixtures; zero tracebacks on expected operational errors. | `conftest.py`<br/>`esim_tm/cli.py`<br/>`tests/` |

---

## 11. Honest Limitations

To maintain technical transparency, the boundaries of the current implementation are explicitly stated:
1. **L4 eSim Integration is a Stub**: The Level 4 integration check is a placeholder hook that currently returns `SKIPPED`. It does not execute end-to-end eSim circuit simulation workflows.
2. **Local Registry Scope**: The verified registry (`data/compat.json`) contains only records generated on the author's Ubuntu 22.04 Docker test environment, and each entry is valid solely for the functions under which it was verified.
3. **Placeholder Function Weights**: Tool weights and mandatory tool lists in `config/functions.toml` and `config/mandatory.toml` are expert-judgement estimates that must be validated against the official eSim codebase.
4. **Best-Effort Rollback**: Package rollback relies on local package archives or active distribution package indices. If older package versions are pruned by package mirrors, restoration falls back to local cache or reports `ROLLBACK_INCOMPLETE`.
5. **Dry-Run Package Adapters for Windows/macOS**: Live package installation and removal are implemented for Linux APT. The Chocolatey (Windows) and Homebrew (macOS) adapters implement command construction and dry-run execution only.
6. **Windows Registry Discovery**: Windows registry inspection logic is implemented in `discovery.py` but has not been validated on a live bare-metal Windows installation.
7. **Tool Coverage Scope**: While Ngspice simulation was tested with live circuits, dependencies such as KiCad, GHDL, and Verilator were evaluated via version queries and smoke tests rather than full schematic or synthesis workloads.
8. **No LLM Integration**: The project uses deterministic logic, mathematical formulas, and standard library code. No large language models or generative AI services are utilized.

---

## 12. Future Scope

1. **Community Compatibility Registry**: A federated, opt-in mechanism for users to submit anonymized environment fingerprints with maintainer verification.
2. **Multi-OS CI/CD Compatibility Matrix**: Automated GitHub Actions pipelines testing tool combinations across Linux distributions, macOS, and Windows.
3. **Central Registry API**: A lightweight read-only API serving known-compatible tool fingerprints to eSim clients.
4. **Real L4 eSim Workflow Verification**: Automated execution of reference eSim schematic conversion and mixed-signal simulation projects.
5. **eSim Desktop GUI Integration**: Embedding diagnostic status dialogs and update prompts directly into eSim's PyQt desktop interface.
6. **Live Package Management for Windows and macOS**: Completing live installation and rollback routines for Chocolatey, Scoop, and Homebrew.
7. **Optional Advisory Layer**: An opt-in advisory layer to explain diagnostic failures in plain language without executing system commands.

---

## 13. Project Structure

```text
fossee_eSim_automation5/
├── .gitignore
├── conftest.py
├── esim-tm.toml.example
├── pytest.ini
├── README.md
├── config/
│   ├── functions.toml
│   ├── gears.toml
│   ├── mandatory.toml
│   ├── matching.toml
│   ├── settings.toml
│   └── tools.toml
├── data/
│   └── compat.json
├── docs/
│   ├── DEMO.md
│   ├── DESIGN.md
│   └── architecture.png
├── esim_tm/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── config.py
│   ├── db.py
│   ├── discovery.py
│   ├── fingerprint.py
│   ├── functions.py
│   ├── gears.py
│   ├── health.py
│   ├── manifest.py
│   ├── matching.py
│   ├── registry.py
│   ├── report.py
│   ├── risk.py
│   ├── trace.py
│   ├── transaction.py
│   ├── updates.py
│   ├── versions.py
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── apt.py
│   │   ├── base.py
│   │   ├── brew.py
│   │   └── choco.py
│   └── smoke/
│       ├── __init__.py
│       ├── base.py
│       ├── generic.py
│       ├── ngspice.py
│       └── runner.py
└── tests/
    ├── test_adapters.py
    ├── test_bug_fixes.py
    ├── test_cli.py
    ├── test_config.py
    ├── test_db.py
    ├── test_discovery.py
    ├── test_fingerprint.py
    ├── test_gears.py
    ├── test_health.py
    ├── test_manifest.py
    ├── test_matching.py
    ├── test_registry.py
    ├── test_report.py
    ├── test_risk.py
    ├── test_smoke.py
    ├── test_task6.py
    ├── test_trace.py
    ├── test_transaction.py
    ├── test_updates.py
    └── test_versions.py
```

---

## 14. Related Documentation

- Live Web Dashboard (Vercel): [https://esimfosseedjain.vercel.app](https://esimfosseedjain.vercel.app)
- Video Demonstration Walkthrough: [YouTube Video](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s)
- Technical Architecture & Design Document: [docs/DESIGN.md](docs/DESIGN.md)
- Step-by-Step 5-Minute Demonstration Guide: [docs/DEMO.md](docs/DEMO.md)

---

## 15. Acknowledgements

- **FOSSEE, IIT Bombay** for developing and maintaining the [eSim](https://esim.fossee.in/) platform.
- The open-source communities behind **Ngspice**, **KiCad**, **GHDL**, **Verilator**, and **Python**.
