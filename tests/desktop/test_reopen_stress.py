"""Desktop controller exercises real storage and a subprocess Worker."""

import faulthandler
import time

import numpy as np
import pytest
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication
from rasterio.transform import Affine

from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow
from lineament_core.infrastructure.data.project import Project


def _until(predicate, timeout=30, diagnostic=None):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            faulthandler.dump_traceback()
            detail = diagnostic() if diagnostic is not None else ""
            raise AssertionError(f"Timed out waiting for Qt operation: {detail}")
        QApplication.processEvents()
        # Release the GIL between Qt event pumps so storage tasks can finish.
        time.sleep(0.01)


def _close(window, controller):
    assert window.close()
    controller.shutdown()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_map_stress(tmp_path):
    import gc, threading
    from PySide6.QtCore import Qt
    from PySide6.QtCore import QEventLoop,QTimer
    app=QApplication.instance()
    app.setQuitOnLastWindowClosed(False)
    algorithm="canny_scale"
    source = tmp_path / "step.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=64,
        height=48,
        count=1,
        dtype="uint8",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        values = np.zeros((48, 64), dtype="uint8")
        values[:, 32:] = 200
        dataset.write(values, 1)
        dataset.set_band_unit(1, "m")
    root = tmp_path / "project"
    window = ProjectWindow("en")
    controller = ProjectController(window)
    controller.new_project(root)
    _until(lambda: not window._busy)
    controller.import_dem(source, "copy")
    _until(lambda: not window._busy)
    refine = algorithm == "canny_refined"
    scaled = algorithm == "canny_scale"
    if refine or scaled:
        algorithm = "canny_hough"
    window.algorithm.setCurrentIndex(window.algorithm.findData(algorithm))
    if refine:
        assert window.refine_lines.isEnabled()
        window.refine_lines.setChecked(True)
    if scaled:
        assert window.scale_factor.isEnabled()
        window.scale_factor.setValue(2)
    elif algorithm == "canny_hough":
        assert window.hough_length.isEnabled()
        window.hough_length.setValue(40)
    controller.run_selected()
    _until(lambda: not window._busy)
    (result,) = controller.snapshot["results"]

    _close(window,controller)
    def one(i):
        w=ProjectWindow('ru' if i%2 else 'en')
        c=ProjectController(w)
        w.show()
        c.open_project(root)
        loop=QEventLoop()
        timer=QTimer()
        limit=QTimer()
        limit.setSingleShot(True)
        limit.timeout.connect(loop.quit)
        def done():
            if not w._busy and len(c.map._items)==2 and not c.map._items[0].pixmap().isNull() and not c.map._items[1].path().isEmpty():
                loop.quit()
        timer.timeout.connect(done)
        timer.start(10)
        limit.start(30000)
        loop.exec()
        assert limit.isActive(), w.statusBar().currentMessage()
        timer.stop()
        limit.stop()
        assert c.snapshot["results"]==[result]
        w.layers.topLevelItem(1).setCheckState(0,Qt.CheckState.Unchecked)
        c.map.refresh()
        _close(w,c)
    for i in range(40):
        one(i)
        if i%4==3:
            gc.collect()
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
            print("REOPEN",i+1,threading.active_count(),flush=True)
    assert not [t for t in threading.enumerate() if t.name.startswith("ThreadPoolExecutor")]
