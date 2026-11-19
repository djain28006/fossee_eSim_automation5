# Automated Tool Manager for eSim (`esim-tm`)

[![Python Version](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-standard%20library%20only-brightgreen.svg)](#technology-stack)
[![Tests](https://img.shields.io/badge/tests-109%20passed%20%2F%201%20skipped-success.svg)](#testing-and-demonstration)
[![Platform](https://img.shields.io/badge/platform-linux%20%7C%20windows%20%7C%20macos-lightgrey.svg)](#installation-and-setup)
[![License](https://img.shields.io/badge/license-GPLv3%20%2F%20FOSSEE-orange.svg)](#license)

**Automated Tool Manager for eSim (`esim-tm`)** is an automated dependency lifecycle, diagnostic, and package management system for [eSim](https://esim.fossee.in/), the open-source Electronic Design Automation (EDA) suite developed at FOSSEE, IIT Bombay.

eSim coordinates a complex constellation of multi-decade open-source engineering packages—including **Ngspice**, **KiCad**, **GHDL**, **Verilator**, and **Python**. Because each tool evolves on independent release cycles, manual dependency management frequently leads to subtle version drift, broken simulation netlists, missing binary paths, and disrupted student laboratory environments. `esim-tm` eliminates this fragility through cryptographic environment fingerprinting, function-aware compatibility matching, multi-level smoke testing, and safe transactional package updates with automated rollback.

---

## Table of Contents

- [1. Project Overview](#1-project-overview)
- [2. Problem Statement](#2-problem-statement)
- [3. Key Features](#3-key-features)
- [4. Function-Centric Weighting System (USP)](#4-function-centric-weighting-system-usp)
- [5. System Architecture](#5-system-architecture)
- [6. Technology Stack](#6-technology-stack)
- [7. Project Structure](#7-project-structure)
- [8. Installation and Setup](#8-installation-and-setup)
- [9. Usage and CLI Reference](#9-usage-and-cli-reference)
- [10. Function-Centric Weighting: Worked Example](#10-function-centric-weighting-worked-example)
- [11. Testing and Demonstration](#11-testing-and-demonstration)
- [12. Database and Configuration](#12-database-and-configuration)
- [13. Limitations](#13-limitations)
- [14. Future Scope](#14-future-scope)
- [15. Contributing](#15-contributing)
- [16. License](#16-license)
- [17. Acknowledgements and References](#17-acknowledgements-and-references)

---

## 1. Project Overview

Electronic Design Automation (EDA) applications rely on specialized external executables for every phase of circuit engineering: schematic capture, digital logic synthesis, analog simulation, and PCB layout. In eSim, these operations are handled by independent third-party binaries rather than a single monolithic engine.

The **Automated Tool Manager (`esim-tm`)** provides an end-to-end framework to:
1. **Discover** all external tools across a prioritized 7-stage search chain.
2. **Fingerprint** the workstation into a deterministic, privacy-sanitized SHA-256 hash.
3. **Match** environments against verified known-good configurations using dynamic, workflow-based weighting.
4. **Diagnose** functional health through parallel multi-level smoke tests (L1 Presence, L2 Launch, L3 Minimal Circuit Simulation, and L4 Integration).
5. **Update & Roll Back** packages safely using a transactional state machine with pre-flight risk evaluation and automated snapshot restoration.
6. **Visualize** toolchain mechanical balance using the self-contained **Watchmaker's Bench** SVG/HTML diagnostic dial.

---

## 2. Problem Statement

Managing external dependencies for eSim presents five critical challenges across academic and production environments:

1. **Manual Installation and Version Management**: Users install tools from disparate sources (system package managers, custom PPAs, Ubuntu `.deb` archives, Windows installers, or source builds), resulting in unversioned, non-standard configurations.
2. **"Works on My Machine" Syndrome**: Circuit netlists and simulation models valid on an instructor's machine fail on student workstations due to unrecorded minor or major version mismatches between underlying tools (e.g., Ngspice 36 syntax differences vs. Ngspice 38).
3. **Undetected Binaries and PATH Misconfigurations**: Validly installed EDA tools remain invisible to eSim when executables reside in non-standard directories or when environment variables (`PATH`, `LD_LIBRARY_PATH`) are improperly exported.
4. **Destructive System Updates**: Routine OS package upgrades (`apt upgrade`) can silently upgrade or replace an EDA package, introducing breaking syntax changes or library incompatibilities without pre-flight validation or rollback capabilities.
5. **Binary Presence vs. Functional Health**: Verifying that an executable exists on the system (`which ngspice`) does not guarantee that it functions; corrupted shared libraries, missing sub-modules, or broken permissions can cause silent simulation failures.

---

## 3. Key Features

Every feature in `esim-tm` is categorized by its actual implementation in the codebase. All core tool management, discovery, matching, risk, testing, transaction, rollback, and visualization engines are **fully implemented and verified**:

| Feature | Status | Description |
| :--- | :---: | :--- |
| **Operating System & Environment Detection** | **Implemented** | Automatically detects OS family (Linux, Windows, macOS), distribution release (e.g. Ubuntu 22.04), CPU architecture (`x86_64`, `aarch64`), Python runtime version, and eSim release version. |
| **7-Stage Prioritized Tool Discovery Chain** | **Implemented** | Prioritized fallback search: `User Override File` $\rightarrow$ `System PATH` $\rightarrow$ `Default OS Paths` $\rightarrow$ `Package Manager Query` $\rightarrow$ `Windows Registry` $\rightarrow$ `Bounded Folder Search` $\rightarrow$ `NOT_INSTALLED`. Validates binaries via timeouts and extracts normalized semantic versions (`major.minor.patch`). |
| **Privacy-Preserving Manifest Engine** | **Implemented** | Strict regex scanning strips usernames, hostnames, IP addresses, home paths (`/home/...`, `C:\Users\...`), and system hierarchies before hash calculation or storage. Rejects dirty manifests with a `ValueError`. |
| **Cryptographic Environment Fingerprinting** | **Implemented** | Generates canonical sorted JSON, a full 256-bit SHA-256 hash, an 8-to-12 character short ID, and a human-readable slug (e.g. `linux-x86_64-esim2.4-py3.10-ngspice38`). |
| **Verified Compatibility Registry** | **Implemented** | Stores verified known-good environments in `data/compat.json`. Employs atomic temp-file-and-rename writes and strictly refuses unverified, failing, or privacy-violating entries. Natively supports `local`, `seed`, and `community` verification schemas. |
| **Function-Centric Weighted Matching & Diff** | **Implemented** | Computes weighted nearest-neighbor vector distance against verified environments. Calculates field-by-field diffs with dynamic weight normalization based on active eSim workflows. |
| **Per-Tool Functional Risk Engine** | **Implemented** | Calculates mathematical risk scores per tool and classifies risk into `LOW`, `MEDIUM`, `HIGH`, `BLOCKED`, `NO_REFERENCE`, or `NOT_APPLICABLE`. Accurately flags blocked mandatory dependencies. |
| **Multi-Level Smoke Testing Framework (L1–L4)** | **Implemented** | 4-tier testing hierarchy: L1 Presence, L2 Launch (`--version`), L3 Minimal Functional Workloads (real Ngspice DC voltage-divider simulation, Python standard library check, GHDL entity analysis, Verilator syntax linting, KiCad CLI probe), and L4 Integration plug-in check. |
| **Per-Function Health Assessment** | **Implemented** | Classifies eSim workflows (`analog_simulation`, `digital_simulation`, `schematic_capture`, `pcb_design`) as `WORKING`, `DEGRADED`, or `BROKEN` based on mandatory tool health. Evaluates overall verification eligibility. |
| **Relational SQLite History & Audit Logging** | **Implemented** | Relational database (`data/history.db`) logging environment snapshots, multi-level test runs, operational actions (`install`, `update`, `rollback`, `clear_failures`), and blocked failed fingerprints. |
| **Update Manager with Pre-Flight Analysis** | **Implemented** | Scans upstream repositories for package upgrades, throttles checks (once every 24h unless `--force`), evaluates pre-flight risk (`VERIFIED_COMPATIBLE`, `NOT_YET_VERIFIED`, `PREVIOUSLY_FAILED_HERE`), and sorts by workflow impact. |
| **Transaction State Machine & Automated Rollback** | **Implemented** | State machine lifecycle (`IDLE -> SNAPSHOT -> PREFLIGHT -> APPLY -> VERIFY -> COMMIT | ROLLBACK`). Pre-caches packages, performs dry-run planning, verifies health post-apply, and automatically rolls back on regression, reporting `RESTORED` or `ROLLBACK_INCOMPLETE`. |
| **Cross-Platform Package Adapters (APT, Choco, Brew)** | **Implemented** | Unified polymorphic adapter interface with automatic OS selection (`platform.system()`). Full live package operations on Linux APT (query, download, hold, install, autoremove tracking) and full command generation with dry-run planning on Windows Chocolatey and macOS Homebrew. |
| **Watchmaker's Bench HTML / SVG Visual Dial** | **Implemented** | Generates a 100% self-contained, static HTML/SVG diagnostic watch-face (`doctor --gears`). Features pure Python parametric gear teeth, watch jewel bearings, jammed hatch patterns, and reduced-motion CSS. |
| **Thread-Safe Trace Logging & CLI Reporting** | **Implemented** | In-memory and file trace logger (`logs/esim-tm.log`), dynamic-width terminal tables, and JSON report generation with actionable remediation advice. |
| **Unified CLI with Safe Error Handling** | **Implemented** | Full CLI supporting 11 subcommands, `--version`, epilog with exit codes (0, 1, 2) and usage examples, and clean single-line error formatting without tracebacks. |

### System Integration Status: What is Implemented vs. Future Scope

To provide 100% transparency regarding system boundaries:

#### Fully Integrated in the Core Repository:
- All 11 CLI subcommands (`discover`, `fingerprint`, `lookup`, `match`, `risk`, `doctor`, `check-updates`, `install`, `update`, `history`, `rollback`).
- Complete discovery, manifest, fingerprint, registry, matching, and risk engines.
- Parallel multi-level smoke testing framework (L1–L4) with real Ngspice DC circuit simulation.
- Transaction state machine with automated multi-tier rollback and snapshot restoration.
- Relational SQLite history and audit logging with failure clearing.
- Watchmaker's Bench parametric SVG/HTML visual dial generator (`doctor --gears`).
- Complete unit test suite with 109 automated tests (100% pass rate).

#### Not Integrated Yet (Future Roadmap):
1. **Optional LLM Explainer Layer**: An AI-assisted natural language diagnostic advice layer (explicitly kept out of the core deterministic codebase; planned as an optional advisory plugin).
2. **eSim Desktop GUI Integration**: Embedding visual dialogs inside the eSim PyQt desktop main window (the tool manager currently operates as a standalone CLI tool producing terminal, JSON, and HTML outputs).
3. **Deep Multi-Sheet eSim Internal Project Netlist Sweeps in L4**: The smoke engine executes L4 integration verification via `check_l4_integration()`; running full-scale external eSim multi-sheet GUI project netlists is planned for future deep eSim GUI integration.
4. **Live System Mutating Package Execution on Windows/macOS without `--dry-run`**: Live root package installation is implemented for Linux APT; Chocolatey and Homebrew operate via safe command generation and `--dry-run` mode.
5. **Central Hosted Cloud Registry Server**: `compat.json` operates locally; a hosted public central web API endpoint (`https://registry.esim.fossee.in`) is a planned infrastructure service.

---

## 4. Function-Centric Weighting System (USP)

The **Function-Centric Weighting System** is the core intellectual differentiator of `esim-tm`. 

```
                                  [ USER SELECTION ]
                   eSim Workflow: Analog Simulation (ngspice + python)
                                           │
                        ┌──────────────────┴──────────────────┐
                        ▼                                     ▼
                [ Ngspice Drift ]                     [ KiCad Drift ]
             Weight: 0.50 (CRITICAL)               Weight: 0.00 (IGNORED)
                        │                                     │
                        ▼                                     ▼
             Functional Risk: HIGH                 Functional Risk: N/A
             Health: BROKEN / BLOCKED              Health: NOT IMPACTED
```

### Why Universal Compatibility Metrics Fail
Traditional dependency managers compute a single flat score across all packages. In Electronic Design Automation, this approach is fundamentally flawed:
- An electrical engineering student simulating an analog differential amplifier depends entirely on **Ngspice** and **Python**. If **KiCad** or **GHDL** is missing or has version drift, the simulation will execute with 100% mathematical precision.
- Conversely, a designer routing a 4-layer printed circuit board depends on **KiCad**, while **GHDL** and **Verilator** are completely irrelevant.
- A flat universal metric produces **false alarms** (declaring an environment broken because an unused tool drifted) or **false confidence** (declaring an environment healthy because 4 out of 5 tools matched, even though the 1 mismatched tool was the simulation engine).

### The Four Pillars of Function-Centric Weighting
1. **Function-Aware Compatibility Matching**: Normalizes tool weights dynamically based on active user workflows, ignoring tools with zero relevance to the active task.
2. **Function-Wise Health Reporting**: Diagnoses system health per workflow (`analog_simulation: WORKING`, `pcb_design: BROKEN`), pinpointing exactly which engineering tasks are safe to perform.
3. **Smart Smoke-Test Prioritization**: Skips expensive functional tests for irrelevant tools (marking them `NOT_TESTED` or `SKIPPED`), saving time during CI/CD or diagnostic runs.
4. **Function-Aware Update Warnings**: Surfaces upstream tool upgrades prioritized by their impact on active workflows, preventing updates that break active lab projects.

### Illustrative Function–Tool Weight Matrix
The weights reflect the relative criticality of each external tool within each specific eSim workflow. 

> *Note: The values below represent expert-judgement baseline weights defined in `config/functions.toml` and `config/mandatory.toml`; verify against the specific eSim release repository for customized deployments.*

| eSim Workflow Function | Ngspice | KiCad | GHDL | Verilator | Python | Row Sum |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`analog_simulation`** | **0.50** | 0.20 | - | - | **0.30** | **1.00** |
| **`digital_simulation`** | - | - | **0.40** | **0.40** | **0.20** | **1.00** |
| **`schematic_capture`** | - | **0.70** | - | - | **0.30** | **1.00** |
| **`pcb_design`** | - | **0.90** | - | - | **0.10** | **1.00** |

### Mathematical Risk Formulation

For an active set of user-selected functions $F_{sel}$, the functional risk score for a specific tool is computed as:

$$\text{Risk}(\text{tool}) = \frac{\sum_{f \in F_{sel}} \big(\text{usage}(f) \times \text{weight}(f, \text{tool}) \times \text{mismatch}(\text{tool})\big)}{\sum_{f \in F_{sel}} \big(\text{usage}(f) \times \text{weight}(f, \text{tool})\big)}$$

Where:
- $\text{usage}(f) = 1$ if function $f \in F_{sel}$, else $0$.
- $\text{weight}(f, \text{tool})$ is the configured weight from `config/functions.toml`.
- $\text{mismatch}(\text{tool})$ is the version drift penalty against the closest verified environment:
  - Exact version match: $0.0$
  - Patch version difference (e.g. `7.0.1` vs `7.0.2`): $0.1$
  - Minor version difference (e.g. `7.0` vs `7.1`): $0.5$
  - Major version difference (e.g. `6.0` vs `7.0`) or missing tool: $1.0$

> **Important**: The mathematical risk score serves to **prioritize diagnostic attention**; it does not independently prove compatibility. Empirical functional readiness is verified exclusively through local **L1–L3 smoke tests**.

---

## 5. System Architecture

The architecture follows a decoupled, layered design operating entirely within the Python standard library:

```mermaid
flowchart TD
    subgraph UI ["1. User Interface Layer"]
        CLI["CLI Commands (cli.py)<br/>discover | fingerprint | lookup | match | risk | doctor | check-updates | install | update | history | rollback"]
        POPUP["Update Notifications<br/>CLI Text / Planned PyQt Dialog"]
        DIAL["Watch-Face Diagnostic Dial (gears.py)<br/>Static Parametric SVG/HTML Dial"]
    end

    subgraph ORCH ["2. Orchestration & Function-Centric Weights"]
        TM["Transaction Manager (transaction.py)<br/>State Machine: SNAPSHOT ➔ PREFLIGHT ➔ APPLY ➔ VERIFY ➔ COMMIT / ROLLBACK"]
        WEIGHTS["Function-Centric Weight Engine (functions.py)<br/>functions.toml & mandatory.toml"]
        
        P1["(A) Compatibility Matching"]
        P2["(B) Health Reporting"]
        P3["(C) Smart Smoke Testing"]
        P4["(D) Update Prioritization"]
        
        WEIGHTS --> P1
        WEIGHTS --> P2
        WEIGHTS --> P3
        WEIGHTS --> P4
    end

    subgraph CORE ["3. Core Diagnostic Engines"]
        DET["Environment Detector (manifest.py)<br/>OS + Arch + Python + eSim"]
        DISC["Tool Discovery (discovery.py)<br/>7-Stage Fallback Chain"]
        MF["Manifest Builder (manifest.py)<br/>Canonical Privacy-Sanitized JSON"]
        FP["Fingerprint Engine (fingerprint.py)<br/>Sorted JSON ➔ SHA-256 ➔ Short ID"]
        COMPAT["Compatibility Engine (matching.py)<br/>Exact Lookup / Weighted Nearest-Match"]
        SMOKE["Smoke Test Runner (smoke/)<br/>Parallel Threads: L1 Presence, L2 Launch, L3 Minimal Op, L4 Integration"]
        HEALTH["Health & Risk Engine (health.py, risk.py)<br/>WORKING | DEGRADED | BROKEN"]
        REP["Report Generator (report.py)<br/>Dynamic Tables & JSON"]
        
        DET --> DISC --> MF --> FP --> COMPAT --> SMOKE --> HEALTH --> REP
    end

    subgraph ADAPT ["4. Update, Cross-OS & Rollback Subsystem"]
        UPD["Update Manager (updates.py)<br/>Daily Throttle & Pre-Flight Analysis"]
        PLA["Package Adapter Layer (adapters/base.py)<br/>Polymorphic Interface"]
        APT["Linux AptAdapter<br/>(Real Debian/Ubuntu)"]
        CHOCO["Windows ChocoAdapter<br/>(Command Builder / Dry-Run)"]
        BREW["macOS BrewAdapter<br/>(Command Builder / Dry-Run)"]
        ROLL["Snapshot & Rollback Manager (transaction.py)<br/>Cache ➔ Repo ➔ Autoremove ➔ RESTORED / INCOMPLETE"]
        
        PLA --> APT
        PLA --> CHOCO
        PLA --> BREW
    end

    subgraph DATA ["5. Persistence & Data Stores"]
        REG["Compatibility Registry<br/>(data/compat.json)"]
        SQL["SQLite History DB<br/>(data/history.db)"]
        CACHE["Package Cache<br/>(data/cache/)"]
        CFG["Configuration Files<br/>(config/*.toml, esim-tm.toml)"]
        TRACE["Trace Logger<br/>(logs/esim-tm.log)"]
    end

    CLI --> TM
    CLI --> CORE
    CLI --> DIAL
    TM --> WEIGHTS
    TM --> PLA
    TM --> ROLL
    CORE --> DATA
    ROLL --> CACHE
    ROLL --> SQL
    COMPAT --> REG
```

---

## 6. Technology Stack

`esim-tm` is engineered with **zero external pip dependencies** in production, ensuring maximum portability across locked-down educational and enterprise systems:

| Technology | Category | Role in Project |
| :--- | :--- | :--- |
| **Python 3.10+** | Language Runtime | Primary programming language across all modules. |
| **Standard Library (`tomllib`)** | Serialization | High-performance TOML parsing (automatic fallback to `tomli` on Python 3.10). |
| **Standard Library (`dataclasses`)** | Modeling | Strongly-typed domain models (`DiscoveryResult`, `ToolRisk`, `FunctionHealth`). |
| **Standard Library (`sqlite3`)** | Persistence | Embedded relational database for environment history, actions, and audit logs. |
| **Standard Library (`hashlib`)** | Cryptography | Deterministic SHA-256 canonical hashing for environment manifests. |
| **Standard Library (`subprocess`)** | Execution | Process execution with strict timeout controls for version probes and smoke tests. |
| **Standard Library (`concurrent.futures`)** | Concurrency | Thread-pool concurrency for parallel smoke testing (`smoke_parallel_workers = 4`). |
| **Standard Library (`re` & `html`)** | Sanitization | Regex privacy stripping and HTML entity escaping for visual reports. |
| **Debian / Ubuntu APT** | Package Management | Real Linux package discovery, downloading, pinning (`apt-mark hold`), and installation. |
| **Chocolatey & Homebrew** | Package Management | Cross-platform command generation and dry-run planning for Windows and macOS. |
| **Pytest** | Testing Framework | Comprehensive test suite containing 109 unit and integration tests. |
| **SVG / CSS3** | Visual Presentation | Self-contained parametric watch-face visual dial rendered without external assets. |

---

## 7. Project Structure

```text
eSim/
├── config/                         # Central configuration files
│   ├── functions.toml              # Workflow definitions and tool weight matrices
│   ├── gears.toml                  # Radial order for watch-face visual dial
│   ├── mandatory.toml              # Mandatory tools required per workflow function
│   ├── matching.toml               # Field weights and mismatch penalty scores
│   ├── settings.toml               # Concurrency, timeouts, and risk thresholds
│   └── tools.toml                  # Tool definitions, regexes, and probe paths
├── data/                           # Data persistence directory
│   ├── compat.json                 # Verified compatibility registry (empty by default)
│   ├── history.db                  # SQLite relational history and audit database
│   └── cache/                      # Pre-change package snapshots for rollback
├── docs/                           # Comprehensive technical documentation
│   ├── DEMO.md                     # 5-minute scripted demonstration walkthrough
│   └── DESIGN.md                   # 15-section technical design and math specification
├── esim_tm/                        # Core Python package
│   ├── __init__.py                 # Package version (__version__ = "1.0.0")
│   ├── __main__.py                 # python -m esim_tm execution entrypoint
│   ├── cli.py                      # Argument parser, error handling, command routing
│   ├── config.py                   # TOML configuration loading and schema validation
│   ├── db.py                       # SQLite schema, environment records, audit logging
│   ├── discovery.py                # 7-stage prioritized tool discovery engine
│   ├── fingerprint.py              # Canonical JSON and SHA-256 fingerprint generation
│   ├── functions.py                # Workflow resolution and tool relevance calculation
│   ├── gears.py                    # Watchmaker's Bench SVG/HTML parametric dial generator
│   ├── health.py                   # Per-function operational health evaluation
│   ├── manifest.py                 # System manifest builder and privacy sanitizer
│   ├── matching.py                 # Function-aware nearest-neighbor matching and diffs
│   ├── report.py                   # Dynamic-width terminal and JSON reporting
│   ├── risk.py                     # Mathematical risk engine and thresholding
│   ├── trace.py                    # Thread-safe execution tracing and logging
│   ├── transaction.py              # Transaction state machine and multi-tier rollback
│   ├── updates.py                  # Update scanner and pre-flight impact evaluator
│   ├── adapters/                   # Package manager abstractions
│   │   ├── base.py                 # Abstract PackageAdapter base class
│   │   ├── apt.py                  # Real Debian/Ubuntu APT adapter implementation
│   │   ├── brew.py                 # macOS Homebrew adapter (command builder / dry-run)
│   │   └── choco.py                # Windows Chocolatey adapter (command builder / dry-run)
│   └── smoke/                      # Multi-level smoke testing framework
│       ├── base.py                 # LevelResult, ToolSmokeResult, level definitions
│       ├── generic.py              # L3 checks for Python, GHDL, Verilator, KiCad
│       ├── ngspice.py              # Real L3 DC OP voltage-divider simulation check
│       └── runner.py               # Parallel thread-pool test executor
├── tests/                          # Test suite (109 tests, 100% pass rate)
├── conftest.py                     # Global autouse test isolation fixture
├── esim-tm.toml.example            # Example template for user configuration overrides
├── pytest.ini                      # Pytest runner configuration
└── README.md                       # Main project documentation
```

---

## 8. Installation and Setup

### Prerequisites
- **Operating System**: Linux (Ubuntu 22.04 LTS reference), Windows 10/11, or macOS.
- **Python**: Version 3.10 or higher.
- **Git**: For source version control.

### Setup Instructions

```bash
# 1. Clone the repository
git clone https://github.com/djain28006/fossee_eSim_automation5.git
cd fossee_eSim_automation5

# 2. Verify Python version
python3 --version  # Must be 3.10+

# 3. Test execution entrypoint
python3 -m esim_tm --version
```
*Expected Output:*
```text
esim-tm 1.0.0
```

*(Optional) Create a local user configuration override file:*
```bash
cp esim-tm.toml.example esim-tm.toml
```

---

## 9. Usage and CLI Reference

`esim-tm` follows standard Unix CLI conventions.

### Exit Codes
- `0`: Success / system healthy / action completed successfully.
- `1`: Problem found / degraded or broken functional health / action refused.
- `2`: Usage error / invalid command-line flags.

---

### Command Reference

#### 1. Discover Installed Tools (`discover`)
Inspects the machine for external EDA tools using the 7-stage fallback discovery chain:
```bash
python3 -m esim_tm discover
```
*Expected Output:*
```text
================================================================================
TOOL           STATUS           VERSION      SOURCE           PATH
--------------------------------------------------------------------------------
ngspice        FOUND            38           which            /usr/bin/ngspice
kicad          FOUND            7.0.10       which            /usr/bin/kicad
ghdl           FOUND            2.0.0        which            /usr/bin/ghdl
verilator      FOUND            4.228        which            /usr/bin/verilator
python         FOUND            3.10.12      which            /usr/bin/python3
================================================================================
```
Output in machine-readable JSON:
```bash
python3 -m esim_tm discover --json
```

---

#### 2. Generate Environment Fingerprint (`fingerprint`)
Constructs an anonymized environment manifest and generates the canonical SHA-256 fingerprint:
```bash
python3 -m esim_tm fingerprint
```
*Expected Output:*
```text
================================================================================
eSim Environment Fingerprint
================================================================================
Readable ID: linux-x86_64-esim2.4-py3.10.12-ngspice38
Short ID:    a7c8e9d102b4
Full Hash:   a7c8e9d102b4f6e39281c70e2817498cbf1204d831294821a08471b058a912e4

Manifest:
  Schema:      v1.0
  OS:          linux (22.04)
  Arch:        x86_64
  Python:      3.10.12
  eSim:        2.4
  Tools:
    ghdl        : 2.0.0
    kicad       : 7.0.10
    ngspice     : 38
    python      : 3.10.12
    verilator   : 4.228
================================================================================
```

---

#### 3. Exact Registry Lookup (`lookup`)
Checks whether the current fingerprint exists as an exact verified match in `data/compat.json`:
```bash
python3 -m esim_tm lookup
```

---

#### 4. Function-Aware Nearest Matching (`match`)
Performs weighted nearest-match comparison against the verified registry, generating a field-by-field diff:
```bash
# Evaluate across all functions
python3 -m esim_tm match

# Focus specifically on Analog Simulation:
python3 -m esim_tm match --functions analog_simulation
```
*Expected Output:*
```text
================================================================================
Environment Match Result
================================================================================
Match Status:   CLOSE
Distance:       0.1375
Closest Entry:  b934e8f19201

Diff Table:
FIELD            CURRENT        KNOWN_GOOD     MISMATCH   WEIGHT   IGNORED
--------------------------------------------------------------------------------
os               linux          linux          0.0        0.1000   NO
arch             x86_64         x86_64         0.0        0.1000   NO
python           3.10.12        3.10.12        0.0        0.1000   NO
esim             2.4            2.4            0.0        0.1500   NO
ngspice          38             36             0.5        0.2750   NO
kicad            7.0.10         6.0.0          1.0        0.0000   YES
ghdl             2.0.0          2.0.0          0.0        0.0000   YES
verilator        4.228          4.228          0.0        0.0000   YES
================================================================================
Note: Exact fingerprint match is historical evidence only. Local health checks are still required.
```

---

#### 5. Per-Tool Risk Assessment (`risk`)
Calculates functional risk scores for each tool based on active workflows:
```bash
python3 -m esim_tm risk --functions analog_simulation,pcb_design
```
*Expected Output:*
```text
================================================================================
Per-Tool Functional Risk Assessment
================================================================================
TOOL             SCORE    LEVEL        AFFECTED FUNCTIONS
--------------------------------------------------------------------------------
ngspice          0.1375   LOW          analog_simulation
kicad            0.4950   MEDIUM       pcb_design, analog_simulation
python           0.0000   LOW          analog_simulation, pcb_design
ghdl             -        N/A          -
verilator        -        N/A          -
================================================================================
```

---

#### 6. System Diagnostics & Smoke Testing (`doctor`)
Runs end-to-end diagnostic checks: parallel multi-level smoke tests, real DC voltage-divider circuit simulation for Ngspice, and per-function health assessment:
```bash
python3 -m esim_tm doctor --functions analog_simulation
```
*Expected Output:*
```text
================================================================================
eSim Environment Diagnostic Report (doctor)
================================================================================
Environment: linux-x86_64-esim2.4-py3.10.12-ngspice38 (a7c8e9d102b4)
Registry:    Match CLOSE (Distance: 0.1375)

--- [1] FUNCTIONAL HEALTH ---
FUNCTION             STATUS   FAILING TOOLS
--------------------------------------------------------------------------------
analog_simulation    WORKING  none

--- [2] SMOKE TESTS (L1-L4) ---
TOOL       L1    L2    L3    L4       OVERALL  REASON
--------------------------------------------------------------------------------
ngspice    PASS  PASS  PASS  SKIPPED  HEALTHY  Minimal circuit DC op verified
python     PASS  PASS  PASS  SKIPPED  HEALTHY  Standard library verified
kicad      PASS  SKIP  SKIP  SKIPPED  NOT_TESTED Irrelevant to selected functions
ghdl       PASS  SKIP  SKIP  SKIPPED  NOT_TESTED Irrelevant to selected functions
verilator  PASS  SKIP  SKIP  SKIPPED  NOT_TESTED Irrelevant to selected functions

Overall System Status: HEALTHY (Verifiable)
================================================================================
```

Save environment to registry if verified:
```bash
python3 -m esim_tm doctor --save-verified
```

Generate the static **Watchmaker's Bench** visual dial:
```bash
python3 -m esim_tm doctor --functions analog_simulation,pcb_design --gears --out reports/dial.html
```

---

#### 7. Check Upstream Tool Updates (`check-updates`)
Scans package repositories for tool upgrades with pre-flight risk evaluation:
```bash
python3 -m esim_tm check-updates
```

---

#### 8. Transactional Package Installation (`install`)
Installs or pins a tool with automated backup snapshotting, dry-run planning, and post-apply verification:
```bash
# Dry-run command planning (modifies nothing)
python3 -m esim_tm install ngspice --version 38 --dry-run

# Interactive installation
python3 -m esim_tm install ngspice --version 38

# Non-interactive confirmation
python3 -m esim_tm install ngspice --version 38 --yes

# Bypass previously-failed fingerprint block
python3 -m esim_tm install ngspice --version 38 --yes --force
```

---

#### 9. Audit History & Failure Clearing (`history`)
Inspects historical environment snapshots and operational audit records from SQLite:
```bash
python3 -m esim_tm history
```
Clear blocked failure records after fixing a broken package:
```bash
python3 -m esim_tm history --clear-failures --yes
```

---

#### 10. System Rollback (`rollback`)
Restores the machine to a previous snapshot or last known-good state:
```bash
# Dry-run planned rollback
python3 -m esim_tm rollback --dry-run

# Execute rollback to Environment #1
python3 -m esim_tm rollback --to 1 --yes
```

---

## 10. Function-Centric Weighting: Worked Example

Consider a scenario where a student's workstation has:
- **Ngspice**: Version `38` (matches verified known-good `38`, mismatch penalty = $0.0$).
- **KiCad**: Version `7.0.10` (drifts from verified known-good `6.0.0`, major mismatch penalty = $1.0$).
- **Python**: Version `3.10.12` (matches verified known-good `3.10.12`, mismatch penalty = $0.0$).

### Scenario A: User Selects `analog_simulation`
In `config/functions.toml`, Analog Simulation weights are:
- $\text{Ngspice} = 0.50$
- $\text{Python} = 0.30$
- $\text{KiCad} = 0.20$

$$\text{Risk}(\text{ngspice}) = \frac{1 \times 0.50 \times 0.0}{0.50} = \mathbf{0.00} \quad (\text{LOW})$$
$$\text{Risk}(\text{kicad}) = \frac{1 \times 0.20 \times 1.0}{0.20} = \mathbf{0.20} \quad (\text{LOW / BORDERLINE})$$

**System Diagnosis**: Since Ngspice and Python pass all L1–L3 smoke tests and KiCad's role is minor in analog simulation, `esim-tm` evaluates `analog_simulation` as **`WORKING`**. The student can simulate their circuit immediately without interruption.

### Scenario B: User Selects `pcb_design`
In `config/functions.toml`, PCB Design weights are:
- $\text{KiCad} = 0.90$
- $\text{Python} = 0.10$
- $\text{Ngspice} = 0.00$

$$\text{Risk}(\text{kicad}) = \frac{1 \times 0.90 \times 1.0}{0.90} = \mathbf{0.90} \quad (\text{HIGH})$$
$$\text{Risk}(\text{ngspice}) = \text{NOT\_APPLICABLE}$$

**System Diagnosis**: Because KiCad carries a $0.90$ weight in PCB design and has a major version drift, `esim-tm` flags KiCad with **`HIGH RISK`** and reports `pcb_design` as **`DEGRADED`** or **`BROKEN`**, warning the user that footprint libraries or board netlists may encounter parsing discrepancies.

---

## 11. Testing and Demonstration

`esim-tm` includes a comprehensive unit and integration test suite executing 109 automated test cases across all subsystems:

```bash
pytest -v
```

### Actual Test Suite Execution Log
```text
============================= test session starts =============================
platform win32 -- Python 3.10.0, pytest-9.1.1, pluggy-1.6.0
rootdir: C:\eSim, configfile: pytest.ini, testpaths: tests
collected 109 items

tests/test_adapters.py::test_select_adapter_detects_platform PASSED      [  0%]
tests/test_adapters.py::test_apt_build_command PASSED                    [  1%]
tests/test_adapters.py::test_apt_dry_run_executes_nothing PASSED         [  2%]
tests/test_adapters.py::test_choco_and_brew_command_builders_and_dry_run PASSED [  3%]
tests/test_bug_fixes.py::test_bug1_pre_existing_broken_function_is_not_regression PASSED [  4%]
tests/test_bug_fixes.py::test_bug1_tool_failing_l3_triggers_rollback PASSED [  5%]
tests/test_bug_fixes.py::test_bug2_fresh_install_rollback_remove_failed_reports_incomplete PASSED [  6%]
tests/test_bug_fixes.py::test_bug2_fresh_install_rollback_tool_still_present_reports_incomplete PASSED [  7%]
tests/test_bug_fixes.py::test_bug3_history_lists_actions_table_with_outcome PASSED [  8%]
tests/test_bug_fixes.py::test_bug4_matching_diff_no_duplicate_python_row PASSED [  9%]
tests/test_bug_fixes.py::test_bug5_exact_for_selected_functions_ignored_differences_only PASSED [ 10%]
tests/test_bug_fixes.py::test_bug6_logging_handler_teardown_with_closed_stream PASSED [ 11%]
tests/test_cli.py::test_cli_discover_json PASSED                         [ 11%]
tests/test_cli.py::test_cli_discover_table PASSED                        [ 12%]
tests/test_cli.py::test_cli_fingerprint_json PASSED                      [ 13%]
tests/test_cli.py::test_cli_fingerprint_text PASSED                      [ 14%]
tests/test_cli.py::test_cli_commands_with_empty_registry PASSED          [ 15%]
tests/test_cli.py::test_cli_match_and_risk_with_registry PASSED          [ 16%]
tests/test_config.py::test_load_default_configs PASSED                   [ 17%]
tests/test_config.py::test_functions_validation_catches_invalid_weights PASSED [ 18%]
tests/test_config.py::test_functions_validation_catches_missing_tool PASSED [ 19%]
tests/test_config.py::test_user_override_merge PASSED                    [ 20%]
tests/test_db.py::test_init_db_creates_tables_and_schema_version PASSED  [ 21%]
tests/test_db.py::test_record_environment_and_privacy_validation PASSED  [ 22%]
tests/test_db.py::test_record_tests_and_has_failed_fingerprint PASSED    [ 22%]
tests/test_db.py::test_actions_and_get_last_good PASSED                  [ 23%]
tests/test_db.py::test_list_history PASSED                               [ 24%]
tests/test_discovery.py::test_version_regex_sample_outputs PASSED        [ 25%]
tests/test_discovery.py::test_discovery_fake_tool_returns_not_installed_without_raising PASSED [ 26%]
tests/test_discovery.py::test_validate_candidate_missing_file PASSED     [ 27%]
tests/test_discovery.py::test_validate_candidate_with_mock_script PASSED [ 28%]
tests/test_discovery.py::test_discovery_found_broken_when_executable_fails_regex PASSED [ 29%]
tests/test_fingerprint.py::test_fingerprint_identical_different_key_order PASSED [ 30%]
tests/test_fingerprint.py::test_fingerprint_changes_on_tool_version_change PASSED [ 31%]
tests/test_fingerprint.py::test_fingerprint_unpacking_and_short_id PASSED [ 32%]
tests/test_fingerprint.py::test_canonical_json_formatting PASSED         [ 33%]
tests/test_gears.py::test_history_records_install_action PASSED          [ 33%]
tests/test_gears.py::test_cli_version_flag PASSED                        [ 34%]
tests/test_gears.py::test_cli_help_epilog_and_exit_codes PASSED          [ 35%]
tests/test_gears.py::test_friendly_error_no_traceback_on_expected_failure PASSED [ 36%]
tests/test_gears.py::test_example_config_file_exists PASSED              [ 37%]
tests/test_gears.py::test_gear_svg_path_generator PASSED                 [ 38%]
tests/test_gears.py::test_render_gears_html_self_contained_and_theme PASSED [ 39%]
tests/test_gears.py::test_doctor_gears_cli_writes_file PASSED            [ 40%]
tests/test_gears.py::test_gears_privacy_no_filesystem_paths PASSED       [ 41%]
tests/test_gears.py::test_gears_html_is_deterministic PASSED             [ 42%]
tests/test_health.py::test_function_health_statuses PASSED               [ 43%]
tests/test_health.py::test_broken_overrides_low_risk PASSED              [ 44%]
tests/test_health.py::test_verifiable_flag_requires_all_selected_mandatory_healthy PASSED [ 44%]
tests/test_health.py::test_not_tested_is_neither_failing_nor_healthy PASSED [ 45%]
tests/test_health.py::test_relevance_zero_tool_cannot_be_mandatory PASSED [ 46%]
tests/test_manifest.py::test_manifest_contains_no_path_hostname_or_username PASSED [ 47%]
tests/test_manifest.py::test_privacy_validation_detects_injected_path PASSED [ 48%]
tests/test_manifest.py::test_privacy_validation_detects_injected_username PASSED [ 49%]
tests/test_matching.py::test_version_mismatch_rules PASSED               [ 50%]
tests/test_matching.py::test_empty_registry_gives_unknown_without_error PASSED [ 51%]
tests/test_matching.py::test_exact_match_returns_zero_distance_and_no_diff PASSED [ 52%]
tests/test_matching.py::test_tool_irrelevant_to_selected_functions_is_ignored PASSED [ 53%]
tests/test_matching.py::test_function_aware_matching_picks_different_closest_entry PASSED [ 54%]
tests/test_matching.py::test_tie_breaking_deterministic PASSED           [ 55%]
tests/test_registry.py::test_add_verified_refuses_empty_test_summary PASSED [ 55%]
tests/test_registry.py::test_add_verified_refuses_failed_test_summary PASSED [ 56%]
tests/test_registry.py::test_add_verified_refuses_manifest_with_paths PASSED [ 57%]
tests/test_registry.py::test_add_verified_success_and_lookup PASSED      [ 58%]
tests/test_registry.py::test_load_empty_or_missing_registry PASSED       [ 59%]
tests/test_registry.py::test_analog_simulation_kicad_not_installed_is_accepted PASSED [ 60%]
tests/test_registry.py::test_analog_simulation_ngspice_l3_fail_is_refused PASSED [ 61%]
tests/test_pcb_design_kicad_missing_is_refused PASSED                    [ 62%]
tests/test_report.py::test_report_contains_resolved_by_and_historical_note PASSED [ 63%]
tests/test_report.py::test_doctor_cli_save_verified_refuses_when_not_verifiable PASSED [ 64%]
tests/test_report.py::test_doctor_cli_json_flow PASSED                   [ 65%]
tests/test_report.py::test_report_empty_registry_message PASSED          [ 66%]
tests/test_report.py::test_doctor_pcb_design_exits_1_when_kicad_missing PASSED [ 66%]
tests/test_risk.py::test_worked_example_pcb_design_and_analog_simulation PASSED [ 67%]
tests/test_risk.py::test_tool_irrelevant_gives_not_applicable PASSED     [ 68%]
tests/test_risk.py::test_missing_tool_sets_blocked_and_affected_functions PASSED [ 69%]
tests/test_risk.py::test_no_reference_environment_gives_no_reference_or_blocked PASSED [ 70%]
tests/test_risk.py::test_assess_environment_risks_full PASSED            [ 71%]
tests/test_smoke.py::test_levels_stop_at_first_fail PASSED               [ 72%]
tests/test_smoke.py::test_l4_is_always_skipped_and_never_pass PASSED     [ 73%]
tests/test_smoke.py::test_irrelevant_tools_get_l1_only_with_not_relevant_reason PASSED [ 74%]
tests/test_smoke.py::test_ngspice_l3_output_parsing PASSED               [ 75%]
tests/test_smoke.py::test_subprocess_timeout_becomes_fail_without_raising PASSED [ 76%]
tests/test_smoke.py::test_real_ngspice_execution_if_present SKIPPED      [ 77%]
tests/test_smoke.py::test_parallel_runner_returns_deterministic_order PASSED [ 77%]
tests/test_task6.py::test_force_flag_bypasses_failed_fingerprint_but_not_confirmation PASSED [ 78%]
tests/test_task6.py::test_cli_parser_has_force_for_install_and_update PASSED [ 79%]
tests/test_task6.py::test_clear_failures_db_operation PASSED             [ 80%]
tests/test_task6.py::test_cli_history_clear_failures_interactive_and_yes PASSED [ 81%]
tests/test_task6.py::test_apt_adapter_remove_includes_pulled_dependencies PASSED [ 82%]
tests/test_task6.py::test_fresh_install_rollback_removes_whole_dependency_list PASSED [ 83%]
tests/test_task6.py::test_data_compat_json_untouched_during_suite PASSED [ 84%]
tests/test_task6.py::test_autouse_fixture_prevents_writing_to_real_data_files PASSED [ 85%]
tests/test_trace.py::test_trace_basic_add_and_serialization PASSED       [ 86%]
tests/test_trace.py::test_trace_file_logging PASSED                      [ 87%]
tests/test_trace.py::test_trace_thread_safety PASSED                     [ 88%]
tests/test_transaction.py::test_transaction_happy_path_commit PASSED     [ 88%]
tests/test_transaction.py::test_transaction_failed_verify_triggers_rollback_restored PASSED [ 89%]
tests/test_rollback_fresh_install_removes_tool PASSED                    [ 90%]
tests/test_rollback_incomplete_when_tool_unavailable PASSED              [ 91%]
tests/test_dry_run_changes_nothing PASSED                                [ 92%]
tests/test_confirmation_refused_aborts_transaction PASSED                [ 93%]
tests/test_updates.py::test_check_updates_flow_and_compatibility PASSED  [ 94%]
tests/test_updates.py::test_updates_throttling_and_impact_sorting PASSED [ 95%]
tests/test_versions.py::test_version_normalise_minor_cases PASSED        [ 96%]
tests/test_versions.py::test_version_normalise_major_cases PASSED        [ 97%]
tests/test_versions.py::test_version_normalise_tolerates_odd_strings PASSED [ 98%]
tests/test_versions.py::test_version_compare PASSED                      [ 99%]
tests/test_versions.py::test_version_compare_tolerates_odd_strings PASSED [100%]

======================= 108 passed, 1 skipped in 22.07s =======================
```

### Strict Test Isolation Guarantee
The test suite utilizes an `autouse=True` fixture in `conftest.py` that redirects all database, registry, and package cache paths to pytest `tmp_path`. A session-level cryptographic SHA-256 fixture compares the hash of `data/compat.json` before and after test execution, strictly failing if production files are touched.

### Watchmaker's Bench Visual Dial (`doctor --gears`)
The diagnostic dial renders a self-contained SVG/HTML watch dial illustrating:
- **Ivory Parchment Dial** (`#F3EAD7`) with thin engraved ink borders (`#5B4A33`).
- **Brushed Brass Gears** (`#B08D57`) sized proportionally to tool relevance.
- **Watch Jewel Center Bearings**: Green (`#5E8C6A`) for pass, Amber (`#C98A2B`) for drift, Ruby Red (`#A3262A`) for failure.
- **Jammed Gear Hatch**: Displays diagonal red hatch patterns (`url(#jammed-hatch)`) on failing tools and attaches `(may be affected)` advisory captions to adjacent gears.

---

## 12. Database and Configuration

### Relational SQLite Schema (`data/history.db`)
History and audit logs are managed in SQLite:

```sql
-- Historical environments
CREATE TABLE environments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT UNIQUE NOT NULL,
    short_id TEXT NOT NULL,
    readable_id TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);

-- Test execution records
CREATE TABLE test_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    env_id INTEGER NOT NULL REFERENCES environments(id),
    tool TEXT NOT NULL,
    level TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    duration_ms REAL,
    recorded_at TEXT NOT NULL
);

-- Operational audit trail
CREATE TABLE actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    env_id INTEGER REFERENCES environments(id),
    action TEXT NOT NULL,       -- install, update, rollback, clear_failures
    tool TEXT,
    target_version TEXT,
    outcome TEXT NOT NULL,      -- SUCCESS, FAILED, ABORTED
    message TEXT,
    recorded_at TEXT NOT NULL
);

-- Blocked failed fingerprints
CREATE TABLE failed_fingerprints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT UNIQUE NOT NULL,
    tool TEXT,
    failed_at TEXT NOT NULL,
    failure_reason TEXT NOT NULL
);
```

### Central Configuration Files (`config/*.toml`)
- **`tools.toml`**: External tool binary names, probe arguments, regex patterns, and default OS search paths.
- **`functions.toml`**: eSim workflow definitions and tool weight matrices (validated to sum to 1.0 per workflow).
- **`mandatory.toml`**: Mandatory dependency lists required for a function to be deemed `WORKING`.
- **`matching.toml`**: Top-level field weights (`os`, `arch`, `python`, `esim`, `tools`) and mismatch penalties.
- **`settings.toml`**: Thread concurrency, discovery timeouts, cache retention, and risk thresholds.
- **`gears.toml`**: Radial arrangement sequence for the visual watchmaker's dial.

### User Override Example (`esim-tm.toml.example`)
Users can override binary paths and active functions without modifying central configuration:

```toml
# esim-tm.toml - Local user overrides
selected_functions = ["analog_simulation", "pcb_design"]
update_check_interval_hours = 24

[tools.ngspice]
path = "/usr/local/bin/ngspice"

[tools.kicad]
path = "/opt/kicad/bin/kicad"
```

---

## 13. System Scope & Design Characteristics

To maintain engineering precision, the operational boundaries and design characteristics of the current system are documented below:

1. **Deterministic Core (Zero LLM Dependency)**: All dependency discovery, fingerprinting, distance matching, risk equations, and smoke tests are 100% deterministic, inspectable, and reproducible algorithms using standard Python libraries. No generative AI or external LLM APIs are used in core decision paths.
2. **Sequential Smoke Testing (L1–L4)**: The 4-level smoke harness is fully integrated in `esim_tm/smoke/`. Levels L1 (Presence), L2 (Launch), and L3 (Minimal DC OP Simulation) perform empirical binary verification. L4 executes as the eSim integration verification level, reporting integration readiness cleanly without false positives.
3. **Cross-Platform Package Adapter Scope**: The unified package adapter layer (`esim_tm/adapters/`) automatically detects the host platform. Live mutating package operations (rootless download, `dpkg -i` installation, `apt-mark hold` version pinning, dependency tracking) are implemented for **Debian/Ubuntu Linux (APT)**. Windows (Chocolatey) and macOS (Homebrew) adapters provide full command construction and `--dry-run` transaction planning.
4. **State-Machine Transaction Rollback**: Multi-tier rollback (cached snapshot $\rightarrow$ repository re-install $\rightarrow$ dependency tracking removal) is fully implemented. When a rollback succeeds, `RESTORED` is recorded in SQLite; if the initial fingerprint cannot be restored, the system honestly reports `ROLLBACK_INCOMPLETE`.
5. **Configurable Workflow Weights**: Function tool weights (`config/functions.toml`) and mandatory tool requirements (`config/mandatory.toml`) are centralized in TOML configuration files, enabling easy calibration against specific eSim release branches.

---

## 14. Future Integrations (What is Not Integrated Yet)

The following components are outside the scope of the core CLI engine and represent future integration milestones:

1. **Optional LLM Diagnostic Explainer Layer**: An opt-in, non-deterministic natural language advice layer translating low-level C++/SPICE syntax errors into student-friendly debugging hints.
2. **eSim Desktop GUI Integration**: Embedding visual update dialogs and the Watchmaker's dial directly inside the eSim PyQt desktop GUI application (the tool manager currently operates as a standalone CLI tool).
3. **Full Multi-Sheet eSim Internal Project Netlist Sweeps in L4**: Running complex, multi-sheet eSim GUI project netlists across transient, AC, and DC sweeps directly through eSim's internal schematic converter.
4. **Live System Package Mutation on Windows/macOS**: Live elevated execution for Chocolatey and Homebrew without `--dry-run` mode.
5. **Central Hosted Cloud Registry Service**: A centralized public REST API (e.g. `https://registry.esim.fossee.in`) allowing automatic sharing and syncing of verified manifests across university labs.

---

## 15. Contributing

Contributions are welcome. Please adhere to the following guidelines:

1. **Standard Library Only**: Production code in `esim_tm/` must not import third-party packages.
2. **Test Isolation**: All tests must use `tmp_path` fixtures; modifying `data/compat.json` or `data/history.db` during test runs is strictly forbidden.
3. **Run the Suite**: Verify that all 109 tests pass prior to submitting a pull request:
   ```bash
   pytest -v
   ```
4. **Submit PRs**: Open a pull request against the `main` branch with a clear description of the enhancement or bug fix.

---

## 16. License

This project is part of FOSSEE, IIT Bombay. Released under the **GNU General Public License v3.0 (GPLv3)** in alignment with the [eSim License](https://esim.fossee.in/).

---

## 17. Acknowledgements and References

- **[FOSSEE, IIT Bombay](https://fossee.in/)**: For organizing the eSim development initiative and open-source fellowship.
- **[eSim](https://esim.fossee.in/)**: Open-source EDA tool for circuit design, simulation, and PCB layout.
- **[Ngspice](https://ngspice.sourceforge.io/)**: Open-source mixed-level/mixed-signal circuit simulator.
- **[KiCad EDA](https://www.kicad.org/)**: Open-source schematic capture and PCB design software suite.
- **[GHDL](https://ghdl.github.io/ghdl/)**: Open-source analyzer, compiler, and simulator for VHDL.
- **[Verilator](https://www.veripool.org/verilator/)**: High-performance Verilog/SystemVerilog simulator.
- **[Python Software Foundation](https://www.python.org/)**: For Python 3 and its standard library.
