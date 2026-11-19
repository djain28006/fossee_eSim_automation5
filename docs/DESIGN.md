# Architecture & Technical Design Document

**Project**: `esim-tm` — Automated Tool Manager for eSim  
**Author / Maintainer**: FOSSEE Internship Candidate (Task 5)  
**Specification Version**: 1.0.0  
**Language & Runtime**: Python 3.10+ (Standard Library Only, Zero External Dependencies)

---

## 1. Overview & Problem Statement

eSim is an open-source Electronic Design Automation (EDA) suite developed at FOSSEE, IIT Bombay. Rather than operating as a monolithic software artifact, eSim functions as an orchestrator across a complex constellation of independent, multi-decade open-source engineering packages:
- **Ngspice**: Analog circuit simulation engine (SPICE syntax)
- **KiCad**: Schematic capture (`eeschema`) and printed circuit board layout (`pcbnew`)
- **GHDL**: VHDL language digital hardware simulation and synthesis
- **Verilator**: High-performance Verilog/SystemVerilog simulator and linter
- **Python Standard Library & Bindings**: Glue logic, circuit parameter passing, and plotting

### The 6 Foundational Engineering Gaps in eSim Toolchain Management

Historically, eSim installations have suffered from silent regressions, broken student labs, and untraceable simulation errors caused by six foundational gaps:

```
+---------------------------------------------------------------------------------------------------+
|                                  THE 6 TOOLCHAIN FRAGILITY GAPS                                   |
+------------------------------------+--------------------------------------------------------------+
| Gap 1: No Single Source of Truth   | Tools are installed via varied system packages, PPAs, or     |
|                                    | manual binaries without centralized version manifests.      |
+------------------------------------+--------------------------------------------------------------+
| Gap 2: "Works on My Machine"       | Distro version drift causes netlist syntax mismatches between |
|                                    | instructor and student workstations.                        |
+------------------------------------+--------------------------------------------------------------+
| Gap 3: Pre-Flight Blindness        | System `apt upgrade` silently mutates EDA tools without      |
|                                    | safety snapshots, rollbacks, or compatibility checks.        |
+------------------------------------+--------------------------------------------------------------+
| Gap 4: Presence != Functional      | An executable located on `$PATH` is not necessarily healthy; |
|        Integrity                   | missing shared libraries or broken forks silently fail.     |
+------------------------------------+--------------------------------------------------------------+
| Gap 5: Interdependent Tool Drift   | Updating one tool (e.g. KiCad) breaks another tool (Python   |
|                                    | netlist parsers or Ngspice subcircuit models).               |
+------------------------------------+--------------------------------------------------------------+
| Gap 6: Fragile Multi-Platform      | Hardcoded shell scripts break across Linux distributions,    |
|        Management                  | macOS Homebrew, and Windows Chocolatey setups.              |
+------------------------------------+--------------------------------------------------------------+
```

`esim-tm` was engineered to systematically resolve these 6 gaps through standard library automation.

---

## 2. Design Principles & Goals

1. **Standard Library Only**: Operates strictly on Python 3.10+ built-ins (`argparse`, `dataclasses`, `sqlite3`, `subprocess`, `hashlib`, `json`, `concurrent.futures`, `tomllib` / `tomli`). Zero external pip packages are allowed in production.
2. **Absolute Privacy Preservation**: Under no circumstances may user identifiers, hostnames, IP addresses, or local filesystem path hierarchies leak into manifests, fingerprints, registry entries, or exported visual dials.
3. **Deterministic Mathematics**: Environment hashing, nearest-neighbor vector distance calculations, and risk equations are mathematically deterministic across platforms.
4. **Non-Destructive Defaults & Safe Transactions**: Package modifications require explicit user confirmation (unless `--yes` is passed), execute dry-run command planning first, take pre-change snapshots, and automatically roll back if post-apply health checks fail.
5. **Honest Safety Reporting**: If a rollback cannot restore the exact initial snapshot, the system explicitly returns `ROLLBACK_INCOMPLETE`. Unverified tests are explicitly reported as `SKIPPED`, never spoofed as `PASS`.
6. **Zero LLM / GenAI Dependency**: All decisions rely exclusively on deterministic algorithms, explicit rule tables, and verifiable smoke test assertions.

---

## 3. System Architecture & Component Diagram

`esim-tm` is organized as an eight-layer modular architecture:

```mermaid
flowchart TD
    subgraph CLI ["1. Command Line Interface (cli.py)"]
        CMD["Subcommands: discover | fingerprint | lookup | match | risk | doctor | check-updates | install | update | history | rollback"]
    end

    subgraph Config ["2. Configuration Subsystem (config.py)"]
        CFG_TOOLS["tools.toml"]
        CFG_FUNC["functions.toml"]
        CFG_MAND["mandatory.toml"]
        CFG_MATCH["matching.toml"]
        CFG_SETT["settings.toml"]
        CFG_GEAR["gears.toml"]
        CFG_OVR["esim-tm.toml (User Overrides)"]
    end

    subgraph Engines ["3. Diagnostic & Assessment Engines"]
        DISC["Discovery Engine (discovery.py)<br/>7-Stage Fallback Chain"]
        FP["Fingerprint Engine (manifest.py, fingerprint.py)<br/>Canonical SHA-256"]
        REG["Compatibility Registry (registry.py)<br/>data/compat.json"]
        MATCH["Nearest-Match Engine (matching.py, functions.py)<br/>Dynamic Weight Normalization"]
        RISK["Risk Engine (risk.py)<br/>Functional Drift & Block Detection"]
        SMOKE["Smoke Testing Framework (smoke/)<br/>Parallel L1-L4 Harness"]
        HEALTH["Health Evaluator (health.py)<br/>WORKING | DEGRADED | BROKEN"]
    end

    subgraph Operations ["4. Transaction & Lifecycle Subsystem"]
        UPD["Update Engine (updates.py)<br/>Pre-Flight Risk & Throttle"]
        TRANS["Transaction Manager (transaction.py)<br/>State Machine: SNAPSHOT -> APPLY -> VERIFY -> COMMIT/ROLLBACK"]
    end

    subgraph Presentation ["5. Presentation & Visual Reporting"]
        REP["Terminal & JSON Reporter (report.py)"]
        TRACE["Trace Logger (trace.py)"]
        GEARS["Watchmaker's Dial Engine (gears.py)<br/>Static Parametric SVG/HTML Dial"]
    end

    subgraph Adapters ["6. Package Manager Abstraction (adapters/)"]
        APT["APT Adapter (apt.py)<br/>Debian / Ubuntu Linux"]
        CHOCO["Chocolatey Adapter (choco.py)<br/>Windows (Dry-Run / Prototype)"]
        BREW["Homebrew Adapter (brew.py)<br/>macOS (Dry-Run / Prototype)"]
    end

    subgraph Storage ["7. Relational Persistence & State"]
        DB["SQLite History & Audit DB (db.py)<br/>data/history.db"]
        CACHE["Snapshot Package Cache<br/>data/cache/"]
    end

    CMD --> Engines
    CMD --> Operations
    CMD --> Presentation
    Config --> Engines
    Config --> Operations
    Engines --> Presentation
    Operations --> Adapters
    Operations --> Storage
    Engines --> Storage
```

---

## 4. Discovery Engine & 7-Stage Chain

The discovery engine (`esim_tm/discovery.py`) discovers installed tools without relying on brittle assumptions. For every external EDA tool, it executes a prioritized 7-stage fallback search:

```
[Stage 1: User Override File] -> Checks paths defined in esim-tm.toml
             │ (if not found)
[Stage 2: PATH Lookup]         -> Uses shutil.which(tool_binary)
             │ (if not found)
[Stage 3: Default OS Paths]    -> Probes platform-specific paths (/usr/bin, Program Files, etc.)
             │ (if not found)
[Stage 4: Package Manager]     -> Queries dpkg-query -W / pacman / brew / choco
             │ (if not found)
[Stage 5: Windows Registry]    -> Probes HKLM\SOFTWARE and HKCU (Windows only)
             │ (if not found)
[Stage 6: Bounded Search]      -> Scans candidate directories up to configured max_depth
             │ (if not found)
[Stage 7: Mark NOT_INSTALLED]  -> Gracefully records NOT_INSTALLED without throwing exceptions
```

### Version Extraction and Normalization
Once a binary is located, discovery executes the configured `version_command` (e.g. `ngspice -v`, `kicad --version`) with a strictly enforced timeout (default: 5.0 seconds). The raw stdout/stderr output is parsed against a curated regular expression and passed to `normalise_version()`, which extracts semantic segments (`major.minor.patch`) while discarding platform suffixes.

---

## 5. Canonical Manifest & Fingerprinting Specification

The manifest (`esim_tm/manifest.py`) compiles the state of the machine into an anonymized dictionary:

```json
{
  "schema_version": "1.0",
  "os": "linux",
  "os_version": "22.04",
  "arch": "x86_64",
  "python": "3.10.12",
  "esim": "2.4",
  "tools": {
    "ghdl": "2.0.0",
    "kicad": "7.0.10",
    "ngspice": "38",
    "python": "3.10.12",
    "verilator": "4.228"
  }
}
```

### Strict Privacy Guarantee
Prior to hash computation or storage, `validate_manifest_privacy()` scans all keys and values against regex patterns:
- Posix home directories: `/home/...`, `/Users/...`
- Windows drive roots and user profiles: `C:\Users\...`, `D:\...`
- System paths: `/etc`, `/var`, `/tmp`, `/opt`, `/usr`
- Hostname and username patterns

If any path or identity marker is detected, validation immediately raises a `ValueError`.

### Deterministic Fingerprint Generation (`fingerprint.py`)
1. **Canonical Serialization**: Manifest keys and nested dictionaries are sorted alphabetically; JSON is serialized with `separators=(',', ':')` and no whitespace.
2. **Full SHA-256 Hash**: The canonical JSON string is hashed using `hashlib.sha256()`.
3. **Short ID**: The first 12 hexadecimal characters of the full hash (e.g., `a7c8e9d102b4`).
4. **Readable ID**: A human-friendly slug combining OS, architecture, eSim version, Python version, and primary simulation tool:  
   `linux-x86_64-esim2.4-py3.10.12-ngspice38`

---

## 6. Function-Aware Weighted Nearest Matching

When an environment is not an exact match to a verified entry in `data/compat.json`, `esim-tm` performs function-aware weighted nearest-neighbor matching (`matching.py`).

### Dynamic Weight Normalization
eSim workflows are divided into four distinct engineering functions (`config/functions.toml`):
- `analog_simulation`: Ngspice (0.50), Python (0.30), KiCad (0.20)
- `digital_simulation`: GHDL (0.40), Verilator (0.40), Python (0.20)
- `schematic_capture`: KiCad (0.70), Python (0.30)
- `pcb_design`: KiCad (0.90), Python (0.10)

The relevance of tool $t$ across selected functions $F_{sel}$ is defined as:
$$\text{Rel}(t, F_{sel}) = \sum_{f \in F_{sel}} \text{weight}(f, t)$$

The normalized matching weight $W_{norm}(t)$ within the overall environment comparison is:
$$W_{norm}(t) = W_{base}(tools) \times \frac{\text{Rel}(t, F_{sel})}{\sum_{t' \in T} \text{Rel}(t', F_{sel})}$$

### Worked Calculation Example: PCB Design + Analog Simulation

Consider a student workstation evaluating **PCB Design** and **Analog Simulation**:
- Selected Functions: $F_{sel} = \{\text{pcb\_design}, \text{analog\_simulation}\}$
- Base Weights (`config/matching.toml`):  
  $W(os)=0.10$, $W(arch)=0.10$, $W(python)=0.10$, $W(esim)=0.15$, $W(tools)=0.55$. Total base sum = $1.00$.

#### 1. Tool Relevances
$$\text{Rel}(\text{kicad}) = 0.90 (\text{pcb}) + 0.20 (\text{analog}) = 1.10$$
$$\text{Rel}(\text{ngspice}) = 0.00 (\text{pcb}) + 0.50 (\text{analog}) = 0.50$$
$$\text{Rel}(\text{python}) = 0.10 (\text{pcb}) + 0.30 (\text{analog}) = 0.40$$
$$\text{Rel}(\text{ghdl}) = 0.00, \quad \text{Rel}(\text{verilator}) = 0.00$$
$$\sum \text{Rel} = 1.10 + 0.50 + 0.40 = 2.00$$

#### 2. Normalized Tool Weights (allocating the 0.55 tools budget)
$$W_{norm}(\text{kicad}) = 0.55 \times \frac{1.10}{2.00} = 0.3025$$
$$W_{norm}(\text{ngspice}) = 0.55 \times \frac{0.50}{2.00} = 0.1375$$
$$W_{norm}(\text{python}) = 0.55 \times \frac{0.40}{2.00} = 0.1100$$
$$W_{norm}(\text{ghdl}) = 0.0000, \quad W_{norm}(\text{verilator}) = 0.0000$$

#### 3. Distance Calculation on Drift
Suppose the candidate machine matches OS, Arch, Python, and eSim, but:
- `kicad` has a **major version mismatch** (`7.0.10` vs `6.0.0`, penalty = $1.0$).
- `ngspice` has an **exact match** (`38` vs `38`, penalty = $0.0$).
- `python` has an **exact match** (`3.10.12` vs `3.10.12`, penalty = $0.0$).
- `ghdl` is missing (penalty = $1.0$), but its normalized weight is $0.0000$ (ignored!).

$$\text{Distance} = (1.0 \times 0.3025) + (0.0 \times 0.1375) + (0.0 \times 0.1100) + (1.0 \times 0.0000) = \mathbf{0.3025}$$

Because $0.3025 \le 0.40$ (the unknown distance threshold in `settings.toml`), the system classifies this environment as **`CLOSE`** rather than `UNKNOWN`, allowing surgical risk analysis without rejecting the system outright.

---

## 7. Risk Assessment Engine

The risk engine (`esim_tm/risk.py`) computes a functional risk score for every tool relevant to the active workflows:
$$\text{Risk}(t) = \text{MismatchScore}(t, t_{ref}) \times \frac{\text{Rel}(t, F_{sel})}{|F_{sel}|}$$

```
+------------------------------------+--------------------------------------------------------------+
| Risk Level                         | Criteria & System Action                                     |
+------------------------------------+--------------------------------------------------------------+
| LOW (score < 0.20)                 | Minor build revision drift. Safe for production circuits.    |
| MEDIUM (0.20 <= score < 0.50)      | Minor version mismatch. Caution advised; run doctor.         |
| HIGH (score >= 0.50)               | Major version break or L3 failure. Action recommended.       |
| BLOCKED                            | Tool is mandatory for selected function but NOT_INSTALLED.   |
| NO_REFERENCE                       | Compatibility registry has no reference environment.         |
| NOT_APPLICABLE                     | Tool has 0.0 relevance to user-selected functions.           |
+------------------------------------+--------------------------------------------------------------+
```

---

## 8. Multi-Level Smoke Testing Framework

The smoke testing subsystem (`esim_tm/smoke/`) executes parallel functional verification across four levels:

```
[L1 Presence]  --> Discovery status is FOUND (zero subprocess overhead)
       │
[L2 Launch]    --> Binary executes --version without crash (exit code 0)
       │
[L3 Minimal]   --> Real execution of minimal functional work (circuit / synthesis)
       │
[L4 Sweep]     --> [STUB] Full eSim integration netlist sweep (marked SKIPPED)
```

### L3 Minimal Functional Workloads:
- **Ngspice** (`smoke/ngspice.py`): Generates a temporary voltage divider circuit:
  ```spice
  * eSim-TM L3 Smoke Test - Voltage Divider
  V1 in 0 DC 10
  R1 in out 1k
  R2 out 0 1k
  .control
  op
  print v(out)
  .endc
  .end
  ```
  Executes `ngspice -b` in batch mode and parses stdout. The test passes if and only if $v(out)$ evaluates to $5.0000 \pm 0.1\,\text{V}$.
- **GHDL** (`smoke/generic.py`): Compiles a minimal VHDL entity (`entity Smoke is end;`) via `ghdl -a`.
- **Verilator** (`smoke/generic.py`): Performs syntax and lint check on a minimal Verilog module via `verilator --lint-only`.
- **KiCad** (`smoke/generic.py`): Executes `kicad-cli --version` or checks KiCad Python module availability.
- **Python** (`smoke/generic.py`): Runs Python subprocess asserting standard library modules (`math`, `sys`, `json`).

### Concurrency and Thread Safety
Smoke tests execute concurrently using `concurrent.futures.ThreadPoolExecutor` configured via `settings.toml` (`smoke_parallel_workers = 4`). Individual level executions are wrapped in thread-safe trace logging (`trace.py`).

---

## 9. Per-Function Health Evaluation

The health engine (`esim_tm/health.py`) synthesizes smoke results against `config/mandatory.toml` to evaluate health per workflow:
- **`WORKING`**: All mandatory tools pass L1–L3 checks; optional tools pass or are not installed.
- **`DEGRADED`**: All mandatory tools pass L1–L3, but one or more optional tools fail.
- **`BROKEN`**: One or more mandatory tools fail L1, L2, or L3, or are missing.

### Verifiable Criteria for Registry Saving
An environment is eligible for `--save-verified` storage in `data/compat.json` if and only if **all mandatory tools for all selected functions pass L1–L3**. If any mandatory tool fails or is missing, verification is refused with exit code 1.

---

## 10. Execution Tracing & Diagnostic Reporting

- **Trace Logger** (`trace.py`): Records monotonic timestamps, tool names, execution levels, duration in milliseconds, outcomes (`PASS`, `FAIL`, `SKIPPED`, `INFO`), and diagnostic reason strings.
- **Diagnostic Report** (`report.py`): Generates dynamic ASCII tables with column widths automatically sized to fit longest labels, preventing layout overflow.
- **Actionable Advice**: If a tool fails, the report provides concrete CLI remedies (e.g. `esim-tm install ngspice --version 38`).

---

## 11. State Persistence & Relational Schema

Historical environments and actions are persisted in SQLite (`data/history.db` via `esim_tm/db.py`):

```sql
-- Historical environment snapshots
CREATE TABLE IF NOT EXISTS environments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT UNIQUE NOT NULL,
    short_id TEXT NOT NULL,
    readable_id TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);

-- Multi-level smoke test results
CREATE TABLE IF NOT EXISTS test_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    env_id INTEGER NOT NULL REFERENCES environments(id),
    tool TEXT NOT NULL,
    level TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    duration_ms REAL,
    recorded_at TEXT NOT NULL
);

-- Operational audit log
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    env_id INTEGER REFERENCES environments(id),
    action TEXT NOT NULL,       -- install, update, commit, rollback, clear_failures
    tool TEXT,
    target_version TEXT,
    outcome TEXT NOT NULL,      -- SUCCESS, FAILED, ABORTED
    message TEXT,
    recorded_at TEXT NOT NULL
);

-- Blocked failed fingerprints
CREATE TABLE IF NOT EXISTS failed_fingerprints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT UNIQUE NOT NULL,
    tool TEXT,
    failed_at TEXT NOT NULL,
    failure_reason TEXT NOT NULL
);
```

---

## 12. Package Manager Adapter Abstraction

The adapter subsystem (`esim_tm/adapters/base.py`) defines a polymorphic interface `PackageAdapter`:
- `is_available() -> bool`
- `installed_version(package: str) -> Optional[str]`
- `candidate_version(package: str) -> Optional[str]`
- `available_versions(package: str) -> list[str]`
- `install(package: str, version: Optional[str], dry_run: bool) -> CommandResult`
- `remove(package: str, dry_run: bool) -> CommandResult`
- `hold(package: str, dry_run: bool) -> CommandResult`
- `download(package: str, version: Optional[str], dest_dir: Path) -> Optional[str]`
- `install_from_file(path: Path, dry_run: bool) -> CommandResult`
- `build_command(...) -> list[str]`

### Concrete Adapters
1. **AptAdapter** (`adapters/apt.py`): Fully implemented Debian/Ubuntu adapter. Downloads packages without root using `apt-get download`, inspects versions via `dpkg-query -W`, manages version pins with `apt-mark hold`, and tracks newly introduced package dependencies during installs to cleanly remove them on rollback.
2. **ChocoAdapter** (`adapters/choco.py`): Windows Chocolatey adapter. Implements command builders and dry-run execution.
3. **BrewAdapter** (`adapters/brew.py`): macOS Homebrew adapter. Implements command builders and dry-run execution.

---

## 13. Transaction State Machine & Safe Lifecycle

Modifying external packages requires strict state-machine controls (`esim_tm/transaction.py`):

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> SNAPSHOT: Begin install/update
    SNAPSHOT --> PREFLIGHT: Cache current .deb & record DB env
    PREFLIGHT --> ABORTED: User rejects prompt or failed fingerprint
    PREFLIGHT --> APPLY: User confirms (--yes or prompt)
    APPLY --> VERIFY: Execute package manager command
    VERIFY --> COMMIT: L1-L3 pass & no function regressed
    VERIFY --> ROLLBACK: Changed tool fails or function regressed
    ROLLBACK --> RESTORED: Initial snapshot restored successfully
    ROLLBACK --> ROLLBACK_INCOMPLETE: Fingerprint mismatch or tool still found
    COMMIT --> [*]
    RESTORED --> [*]
    ROLLBACK_INCOMPLETE --> [*]
    ABORTED --> [*]
```

### Rollback Restoration Strategy
If verification fails, `TransactionManager` executes a 3-tier rollback:
1. **Tier 1 (Cached File)**: Installs the downloaded backup package (`.deb`) saved during SNAPSHOT.
2. **Tier 2 (Repository)**: Re-installs original version from the package repository.
3. **Tier 3 (Fresh Install Removal)**: If the action was a fresh installation, removes the package and any newly pulled dependency packages.

After rollback, the machine is re-discovered. If the resulting fingerprint matches the snapshot, `RESTORED` is recorded. If any discrepancy remains, `ROLLBACK_INCOMPLETE` is reported.

---

## 14. Watch-Face SVG/HTML Diagnostic Dial

The `--gears` visual reporter (`esim_tm/gears.py`) implements a metaphor: **The Watchmaker's Bench**.

```
                           [FUNCTION PLAQUES]
                (analog_simulation)   (pcb_design)
                     WORKING               BROKEN
                       ●                     ●

                       .---.           .---.
                      / ng- \         / ki- \
                     | spice |=======|  cad  |  (JAMMED - RUBY JEWEL)
                      \     /         \ / / /
                       '---'           '---'
                         \\             //
                           \\         //
                         .-------------.
                        /     eSim      \
                       |   Mainspring    |
                        \  (Core Hub)   /
                         '-------------'
```

### Visual Specifications
- **Parchment Dial**: Ivory background (`#F3EAD7`) with engraved sepia ink lines (`#5B4A33`).
- **Brushed Brass Gears**: Center hub and gear bodies (`#B08D57`) with beveled brass highlight borders (`#D4B483`).
- **Watch Jewels**: Small ringed jewel at the center of each gear:
  - Patina Green (`#5E8C6A`): `PASS` / `HEALTHY`
  - Amber (`#C98A2B`): `MINOR DRIFT` / `DEGRADED` / `NOT_YET_VERIFIED`
  - Ruby Red (`#A3262A`): `FAIL` / `BLOCKED` / `JAMMED`
  - Steel Grey (`#8A8F94`): `SKIPPED` / `NOT_INSTALLED` / `NOT_TESTED`
- **Pure Python Tooth Generator**: Calculates trigonometric involute-style gear teeth (`M ... L ... Z` path) directly in Python with pitch angle. Gear radius expands proportionally with functional relevance.
- **Jammed Gear Mechanics**: A failed tool renders with an engraved diagonal hatch pattern (`url(#jammed-hatch)`), stopped animation (`gear-static`), and propagates a `(may be affected)` advisory note to its adjacent gears.
- **CSS Animation**: Smooth continuous rotation (`@keyframes rotateGear`) is applied only to healthy gears, strictly wrapped inside `@media (prefers-reduced-motion: no-preference)`.
- **Self-Contained & Private**: 100% self-contained HTML/SVG without JavaScript, external fonts, or remote URLs. Strips all filesystem paths and hostnames.

---

## 15. Component Maturity & Implementation Status

| Component | Status | Implementation Details |
| :--- | :--- | :--- |
| **Tool Discovery Chain** | **Implemented** | 7-stage fallback search, timeouts, semantic version normalization |
| **Manifest & Privacy Engine** | **Implemented** | Strict regex path/host/user stripping, anonymized dictionary |
| **Deterministic Fingerprinting**| **Implemented** | Canonical JSON, full SHA-256, short ID, readable ID |
| **Verified Compatibility Registry** | **Implemented** | Atomic persistence (`compat.json`), refusal of unverified entries |
| **Function-Aware Nearest Match** | **Implemented** | Dynamic relevance weights, mismatch distance, field diffs |
| **Risk Assessment Engine** | **Implemented** | Score calculation, thresholds, blocked tool classification |
| **Smoke Tests L1–L3** | **Implemented** | Parallel execution, real Ngspice DC simulation, CLI probes |
| **Smoke Test L4** | **Planned / Stub** | Integration netlist sweep; currently returns `SKIPPED` |
| **Per-Function Health Engine** | **Implemented** | `WORKING`, `DEGRADED`, `BROKEN` ratings, mandatory tool validation |
| **Diagnostic Reporter & Trace** | **Implemented** | Thread-safe trace logger, dynamic width tables, JSON export |
| **Watch-Face SVG/HTML Dial** | **Implemented** | Pure Python tooth generator, watch jewels, jammed gear hatch |
| **Relational History Database** | **Implemented** | SQLite database (`data/history.db`), audit actions, failed queries |
| **APT Package Adapter** | **Implemented** | Full Debian/Ubuntu adapter, rootless download, hold, install |
| **Choco & Brew Adapters** | **Partial** | Command builders and dry-run execution only |
| **Update Engine & Pre-Flight** | **Implemented** | Pre-flight classification, update check throttling |
| **Transaction State Machine** | **Implemented** | Snapshot -> Apply -> Verify -> Commit / Multi-tier Rollback |
| **Community Registry Network** | **Planned** | Decentralized verification exchange |
| **LLM / Generative AI Logic** | **Excluded** | Strictly zero generative AI; 100% deterministic code |
