# 5-Minute Demonstration Script: `esim-tm`

This script provides an exact, step-by-step 5-minute evaluation walkthrough for `esim-tm` (Automated Tool Manager for eSim).

---

## Prerequisites & Environment Setup

Run this demonstration from the repository root (`C:\eSim` or your Linux / Docker environment). Ensure Python 3.10+ is available:

```bash
# Verify Python version (3.10+ required)
python3 --version

# Verify standard library entrypoint
python3 -m esim_tm --version
```
*Expected Output:*
```text
esim-tm 1.0.0
```

---

## Step 1: Tool Discovery & Toolchain Inspection (30s)

Inspect all external EDA tools across the prioritized 7-stage discovery chain:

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

Inspect machine-readable JSON output (used by automated CI/CD pipelines):
```bash
python3 -m esim_tm discover --json
```

---

## Step 2: Environment Fingerprinting (30s)

Construct the anonymized environment manifest and calculate the deterministic SHA-256 fingerprint:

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

## Step 3: Verified Registry Lookup & Function-Aware Matching (45s)

Check if the current workstation matches a verified known-good environment in the registry:

```bash
python3 -m esim_tm lookup
```
*Expected Output (if registry is empty or not yet verified):*
```text
Registry is empty. No verified environments yet.
```

Find the closest verified environment, dynamically weighting tools according to specific eSim workflows:

```bash
# Compare against all workflows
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

## Step 4: Per-Tool Risk Assessment (30s)

Assess functional risks for active workflows before launching simulation batches:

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
Risk prioritises attention, it does NOT decide health. Health (L1-L4) arrives in doctor.
```

---

## Step 5: Comprehensive Doctor Diagnostics & L1-L3 Smoke Tests (60s)

Execute full diagnostic health checks: parallel multi-level smoke tests, real voltage-divider DC OP simulation for Ngspice, and per-function health assessment:

```bash
python3 -m esim_tm doctor --functions analog_simulation
```
*Expected Output:*
```text
================================================================================
eSim Diagnostic Health Report (doctor)
================================================================================
Environment: linux-x86_64-esim2.4-py3.10.12-ngspice38 (a7c8e9d102b4)
Registry:    Match CLOSE (Distance: 0.1375)

Functional Health:
  analog_simulation   : WORKING [ngspice: PASS, python: PASS]

Multi-Level Smoke Verification:
  TOOL        OVERALL      L1_PRESENCE   L2_LAUNCH   L3_FUNCTIONAL   L4_INTEG
  -----------------------------------------------------------------------------
  ngspice     HEALTHY      PASS          PASS        PASS            SKIPPED
  python      HEALTHY      PASS          PASS        PASS            SKIPPED
  kicad       NOT_TESTED   PASS          SKIPPED     SKIPPED         SKIPPED
  ghdl        NOT_TESTED   PASS          SKIPPED     SKIPPED         SKIPPED
  verilator   NOT_TESTED   PASS          SKIPPED     SKIPPED         SKIPPED

Overall System Status: HEALTHY (Verifiable)
================================================================================
```

---

## Step 6: Watch-Face HTML Diagnostic Dial Generation (30s)

Generate the self-contained static HTML watch-face visualization:

```bash
python3 -m esim_tm doctor --functions analog_simulation,pcb_design --gears --out reports/demo-dial.html
```
*Expected Output:*
```text
[+] Watch-face diagnostic dial rendered to: reports/demo-dial.html
```

*Open `reports/demo-dial.html` in any web browser to view the ivory parchment dial, brushed-brass gears with involute teeth, watch jewel bearings (green/amber/ruby), and function plaques.*

---

## Step 7: Update Checking & Pre-Flight Risk Analysis (30s)

Check upstream package repositories for updates without altering system packages:

```bash
python3 -m esim_tm check-updates --force
```
*Expected Output:*
```text
================================================================================
Available External Tool Updates
================================================================================
Tool: ngspice
  Installed Version: 38
  Candidate Version: 42
  Compatibility:     NOT_YET_VERIFIED
  Impacted Workflows: analog_simulation (Weight: 0.50)
  Pre-flight Advice: Run 'esim-tm install ngspice --version 42 --dry-run' first
================================================================================
```

---

## Step 8: Transactional Dry-Run Planning (30s)

Simulate installing or pinning a package with zero modifications to the underlying OS:

```bash
python3 -m esim_tm install ngspice --version 38 --dry-run
```
*Expected Output:*
```text
[dry-run] Planned action: install ngspice (ngspice)
Command: apt-get install -y ngspice=38
Hold command: apt-mark hold ngspice
Snapshot will backup: /usr/bin/ngspice (version 38)
Verification plan: L1 presence -> L2 version probe -> L3 DC op simulation
```

---

## Step 9: Automatic Rollback on Simulated Verification Failure (45s)

Demonstrate `esim-tm`'s transaction state machine safety by simulating a verification failure:

```bash
python3 -m esim_tm install ngspice --simulate-failure --yes
```
*Expected Output:*
```text
[SNAPSHOT] Cached backup of ngspice (v38)
[APPLY] Executing package installation...
[VERIFY] Executing smoke tests on new package...
[!] Simulation verification failed: L3 Functional Test failed
[ROLLBACK] Restoring original package from snapshot cache...
[RESTORED] ngspice successfully restored to v38. Environment verified.
```

---

## Step 10: Operational Audit History & Failure Clearing (30s)

Inspect the historical audit log in SQLite:

```bash
python3 -m esim_tm history
```
*Expected Output:*
```text
================================================================================
Operational Audit Actions Log
================================================================================
TIME                 ACTION     TOOL       OUTCOME    DETAILS
--------------------------------------------------------------------------------
2026-11-19 18:02:11  rollback   ngspice    RESTORED   Verification failed (simulated)
2026-11-19 18:00:45  install    ngspice    FAILED     Simulated failure triggered
================================================================================
```

# Clear failed fingerprint blocks if re-testing:
python3 -m esim_tm history --clear-failures --yes
```
*Expected Output:*
```text
[+] Cleared 1 failed fingerprint records from local database.
```

---

## Step 11: Configuration Validation & User-Level PATH Management (30s)

Inspect user PATH environment entries, validate `esim-tm.toml` overrides, and generate portable export snippets:

```bash
# 1. Inspect PATH entries with detection of EDA tool binaries
python3 -m esim_tm path list

# 2. Validate user override configuration without mutating system
python3 -m esim_tm config validate

# 3. Safely preview adding tool directory to PATH (duplicate-safe, non-destructive)
python3 -m esim_tm path add /usr/local/bin --dry-run

# 4. Generate portable shell export snippet
python3 -m esim_tm path export
```

---

## Reset & Cleanup Procedure

To return the repository and local environment to a pristine state:

```bash
# Remove demo generated visual reports
rm -rf reports/demo-dial.html

# Remove temporary execution logs
rm -rf logs/esim-tm.log

# Verify all unit tests continue to pass with 100% integrity
pytest -v
```
*Expected Result: All 133 unit tests pass.*

---

## Live Package Installation Verification

For documented proof of genuine operating system package installation (APT) on Ubuntu 22.04 with before-and-after package status, executable verification, and SQLite audit records, see:
- [docs/07_REAL_INSTALLATION_TEST.md](07_REAL_INSTALLATION_TEST.md)
