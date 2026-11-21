#!/usr/bin/env python3
"""Execute genuine eSim Application GUI workflow, run simulation, and capture waveform."""

import os
import sys
import shutil
import tempfile
import time
from pathlib import Path

# Add eSim paths
esim_root = Path("/opt/eSim-master/eSim-master")
sys.path.insert(0, str(esim_root / "src" / "frontEnd"))
sys.path.insert(0, str(esim_root / "src"))

from PyQt6 import QtCore, QtGui, QtWidgets
from frontEnd.Application import Application
from frontEnd.dialogs import NGSPICE_FLAG_KEY, NGSPICE_REMEMBER_KEY
from projManagement.openProject import OpenProjectInfo


def run_gui_simulation():
    print("=" * 70)
    print("Starting genuine eSim Application GUI workflow on DISPLAY=" + os.environ.get("DISPLAY", ":99"))
    print("=" * 70)

    # 1. Setup QApplication
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv)

    # Pre-configure user settings so eSim runs silently without blocking on modal dialogs
    esim_conf_dir = Path.home() / ".esim"
    esim_conf_dir.mkdir(parents=True, exist_ok=True)
    workspace_dir = Path.home() / "eSim-Workspace"
    workspace_dir.mkdir(parents=True, exist_ok=True)
    (esim_conf_dir / "workspace.txt").write_text(f"2 {workspace_dir}\n", encoding="utf-8")

    # Configure eSim QSettings to use Python plotting dock without asking popup
    settings = QtCore.QSettings("eSim", "eSim")
    settings.setValue(NGSPICE_REMEMBER_KEY, True)
    settings.setValue(NGSPICE_FLAG_KEY, False)

    # 2. Prepare isolated project directory from Examples/RC
    tmp_dir = tempfile.mkdtemp(prefix="esim_gui_rc_")
    src_rc = esim_root / "Examples" / "RC"
    target_rc = Path(tmp_dir) / "RC"
    shutil.copytree(src_rc, target_rc)
    print(f"Isolated eSim RC project copied to: {target_rc}")

    raw_file = target_rc / "RC.raw"
    plot_file = target_rc / "plot_data_v.txt"
    if raw_file.exists():
        raw_file.unlink()
    if plot_file.exists():
        plot_file.unlink()

    # 3. Instantiate eSim Application
    print("Instantiating eSim main Application window...")
    app_view = Application()
    app_view.resize(1600, 950)
    app_view.show()
    app.processEvents()

    # Ensure workspace is applied
    app_view.obj_workspace.defaultWorkspace()
    app.processEvents()

    # 4. Open RC Project via eSim project management classes
    print("Opening RC project in eSim ProjectExplorer...")
    open_proj = OpenProjectInfo()
    directory, filelist = open_proj.body(str(target_rc))
    if directory:
        app_view.obj_Mainview.obj_projectExplorer.addTreeNode(directory, filelist)
    app_view.obj_appconfig.set_current_project(str(target_rc), stem="RC")
    app.processEvents()
    time.sleep(0.5)

    # 5. Setup simulation monitoring on the Qt simulationEndSignal
    sim_completed = {"done": False, "status": None, "code": None}

    def on_simulation_end(exit_status, exit_code):
        print(f"[Qt Signal] simulationEndSignal received: status={exit_status}, code={exit_code}")
        sim_completed["done"] = True
        sim_completed["status"] = exit_status
        sim_completed["code"] = exit_code

    app_view.simulationEndSignal.connect(on_simulation_end)

    # 6. Trigger Simulation through the GUI's exact Simulate action
    print("Triggering GUI Simulate action (app_view.ngspice.trigger())...")
    app_view.ngspice.trigger()

    # 7. Wait for simulation to finish via Qt event loop
    start_wait = time.time()
    while not sim_completed["done"] and (time.time() - start_wait) < 30.0:
        app.processEvents()
        time.sleep(0.05)

    if not sim_completed["done"]:
        raise TimeoutError("eSim GUI simulation timed out after 30 seconds")

    print(f"Simulation completed in {time.time() - start_wait:.2f}s with code {sim_completed['code']}")

    # Let Qt process slots (which constructs plottingEditor) and paint the waveform
    print("Processing Qt events to render plottingEditor and waveform canvas...")
    for _ in range(50):
        app.processEvents()
        time.sleep(0.05)

    # 8. Verify GUI Output and Artifacts
    assert raw_file.exists(), f"Raw file {raw_file} not generated!"
    raw_size = raw_file.stat().st_size
    assert raw_size > 0, "Raw file is empty!"

    assert plot_file.exists(), f"Plot file {plot_file} not generated!"
    plot_content = plot_file.read_text(encoding="utf-8")
    plot_lines = [l for l in plot_content.splitlines() if l.strip()]
    assert len(plot_lines) > 5, "Plot data table is missing or too short!"

    print(f"Artifact verification: RC.raw = {raw_size} bytes, plot_data_v.txt = {len(plot_lines)} lines")

    # 9. Find plotting dock in eSim DockArea
    dock_area = app_view.obj_Mainview.obj_dockarea
    plotting_docks = [k for k in dock_area._docks.keys() if "Plotting" in k]
    print(f"eSim DockArea active docks: {list(dock_area._docks.keys())}")
    print(f"Identified plotting dock: {plotting_docks}")
    assert len(plotting_docks) > 0, "Plotting dock widget not found in eSim DockArea!"

    # 10. Capture Screenshots
    docs_dir = Path("/work/docs")
    docs_dir.mkdir(parents=True, exist_ok=True)

    # Full desktop screenshot (1920x1080)
    screen = app.primaryScreen()
    if screen:
        desktop_pixmap = screen.grabWindow(0)
        desktop_img_path = docs_dir / "esim_gui_desktop.png"
        desktop_pixmap.save(str(desktop_img_path), "png")
        print(f"Saved full desktop screenshot: {desktop_img_path} ({desktop_img_path.stat().st_size} bytes)")

    # Main application window screenshot
    win_pixmap = app_view.grab()
    win_img_path = docs_dir / "esim_gui_window.png"
    win_pixmap.save(str(win_img_path), "png")
    print(f"Saved application window screenshot: {win_img_path} ({win_img_path.stat().st_size} bytes)")

    # Plotting dock widget screenshot
    plot_dock = dock_area._docks[plotting_docks[0]]
    plot_dock.show()
    dock_pixmap = plot_dock.grab()
    dock_img_path = docs_dir / "esim_gui_waveform.png"
    dock_pixmap.save(str(dock_img_path), "png")
    print(f"Saved waveform dock screenshot: {dock_img_path} ({dock_img_path.stat().st_size} bytes)")

    print("=" * 70)
    print("REAL INTERACTIVE eSim GUI SIMULATION WORKFLOW: SUCCESS")
    print("=" * 70)

    # Leave app open briefly to allow inspection, then clean up temp dir
    try:
        shutil.rmtree(tmp_dir)
    except Exception:
        pass


if __name__ == "__main__":
    run_gui_simulation()
