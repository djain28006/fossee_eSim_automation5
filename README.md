# Automated Tool Manager for eSim (esim-tm)

A tool management system for discovering, verifying, configuring, and managing external dependencies for eSim.

## 1. Submission Information

| Item | Details |
| :--- | :--- |
| **Task** | eSim Semester Long Internship - Autumn 2026, Task 5: Automated Tool Manager |
| **Candidate** | Danish Sanjay Jain |
| **Email** | danishsjain@gmail.com |
| **College** | SVKM's Dwarkadas J. Sanghvi College of Engineering |
| **Date** | 22/11/2026 |
| **Live Web Interface** | https://esimfosseedjain.vercel.app |
| **Video Demonstration** | [YouTube Video Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s) |
| **Presentation Slides** | [Google Slides Presentation](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing) |
| **Repository Access** | Private repository; access invitation sent to GitHub user Eyantra698Sumanto and OfficialVarad’s|

## 2. What It Does

- Discovers external EDA tools (Ngspice, KiCad, GHDL, Verilator, Python) across PATH, standard paths, and package managers.
- Generates canonical SHA-256 environment fingerprints and evaluates compatibility against known verified configurations.
- Executes multi-level smoke tests (L1 presence, L2 launch, L3 minimal functionality) and evaluates function-wise health.
- Manages transactional installations and candidate updates on Linux/APT with pre-change snapshot and rollback on test failure.

## 3. Requirements Coverage

Primary submitted requirements are **Req 1** and **Req 5**.

| Requirement | Status | Evidence Command |
| :--- | :--- | :--- |
| **Req 1: Tool installation and version management** | Implemented (Linux/APT; Windows and macOS dry-run) | `python3 -m esim_tm install ngspice --dry-run` |
| **Req 2: Update and upgrade** | Implemented (Linux/APT via OS package manager) | `python3 -m esim_tm check-updates` |
| **Req 3: Configuration handling** | Partial (discovery, validation, override file; no PATH or env-var changes) | `python3 -m esim_tm discover` |
| **Req 4: Dependency checker** | Implemented (tool level) | `python3 -m esim_tm doctor` |
| **Req 5: User interface** | Implemented | `python3 -m esim_tm doctor --gears` |
| **Req 6: Cross-platform and package managers** | Partial (APT live; Chocolatey and Homebrew dry-run) | `python3 -m esim_tm install ngspice --dry-run` |

## 4. Unique Contribution (USP)

- Deterministic Environment Fingerprinting: Generates a canonical SHA-256 digest over sanitized environment metadata.
- Function-Centric Weighting: Weights tools according to their relevance to specific eSim workflows.
- Multi-Level Smoke Testing: Runs hierarchical L1-L3 checks stopping at the first failing level.
- Transactional Package Safety: Snapshots package state before changes and triggers rollback on verification failure.
- Static Watch-Face Visualization: Renders a self-contained SVG diagnostic dial showing tool and workflow status.

| eSim Function | Ngspice | KiCad | GHDL | Verilator | Python |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `analog_simulation` | 0.50 | 0.30 | - | - | 0.20 |
| `digital_simulation` | 0.30 | - | 0.40 | - | 0.30 |
| `schematic_capture` | - | 0.70 | - | - | 0.30 |
| `pcb_design` | - | 0.90 | - | - | 0.10 |

Weights defined in `config/functions.toml` are expert-judgement placeholders.

$$\text{risk}(\text{tool}) = \frac{\sum_{f \in F} (\text{usage}(f) \times \text{weight}(f, \text{tool}) \times \text{mismatch}(\text{tool}))}{\sum_{f \in F} (\text{usage}(f) \times \text{weight}(f, \text{tool}))}$$

## 5. Installation

Tested on Ubuntu 22.04 LTS (Docker container and native Linux) with Python 3.10+.
```bash
docker run -it --name esimtm -v "${PWD}:/work" -w /work ubuntu:22.04 bash
apt-get update && apt-get install -y python3 python3-pip ngspice
pip install pytest tomli
```

## 6. Quick Start

Run `python3 -m esim_tm --help` for full command options.
```bash
python3 -m esim_tm discover
python3 -m esim_tm fingerprint
python3 -m esim_tm match --functions analog_simulation,pcb_design
python3 -m esim_tm risk --functions analog_simulation,pcb_design
python3 -m esim_tm doctor --functions analog_simulation,pcb_design
python3 -m esim_tm doctor --gears
python3 -m esim_tm check-updates
python3 -m esim_tm install ngspice --version 38 --yes
python3 -m esim_tm rollback --yes
```

## 7. Tests

Run the test suite in isolated temporary directories:
```bash
python3 -m pytest -q
```

## 8. Limitations

- Level 4 eSim integration check is a stub that returns `SKIPPED`.
- Compatibility registry (`data/compat.json`) reflects only environments verified on the author's machine.
- Function weights and mandatory tool lists in configuration files are expert-judgement placeholders.
- Package rollback relies on package cache/indices and reports `ROLLBACK_INCOMPLETE` if packages are unavailable.
- Windows (Chocolatey) and macOS (Homebrew) adapters execute command construction and dry-run only.
- Windows registry discovery logic is validated on bare-metal Windows with deduplication and unit tests.

## 9. Documentation and Links

- Technical Design Specification: [docs/DESIGN.md](docs/DESIGN.md)
- Step-by-Step Demonstration Guide: [docs/DEMO.md](docs/DEMO.md)
- Presentation Slides: [Google Slides](https://docs.google.com/presentation/d/1yz8xGxSr3PHc1vScEnNGRwxCN_9jwufEpc8bFM8GLMg/edit?usp=sharing)
- Video Demonstration: [YouTube Walkthrough](https://www.youtube.com/watch?v=ctShBDFEvfY&t=120s)
- Live Web Interface: [Vercel Deployment](https://esimfosseedjain.vercel.app)
