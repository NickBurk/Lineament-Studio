"""Desktop controller exercises real storage and a subprocess Worker."""

import faulthandler
import time

import numpy as np
import pytest
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from rasterio.transform import Affine

from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow
from lineament_core.infrastructure.data.project import Project


def _until(predicate, timeout=30, diagnostic=None):
    from PySide6.QtCore import QEventLoop,QTimer
    loop=QEventLoop()
    monitor=QTimer()
    limit=QTimer()
    limit.setSingleShot(True)
    limit.timeout.connect(loop.quit)
    monitor.timeout.connect(lambda:loop.quit() if predicate() else None)
    if not predicate():
        monitor.start(30)
        limit.start(timeout*1000)
        loop.exec()
        monitor.stop()
        limit.stop()
    assert predicate(),diagnostic() if diagnostic else "timeout"


def _close(window, controller):
    assert window.close()
    controller.shutdown()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


import json, math, os, platform
from pathlib import Path
import psutil
from PySide6.QtCore import QTimer
from rasterio.windows import Window

@pytest.mark.parametrize("size",[20000])
def test_slope_perf(tmp_path,size,monkeypatch):
    from lineament_desktop import controller, map_canvas
    import functools
    timing={}
    def timed(module,name):
        old=getattr(module,name)
        @functools.wraps(old)
        def wrapper(*args,**kw):
            started=time.monotonic()
            try: return old(*args,**kw)
            finally: timing.setdefault(str(args[0]) if name=="_project_operation" else name,[]).append(time.monotonic()-started)
        monkeypatch.setattr(module,name,wrapper)
    timed(controller,"_project_operation")
    timed(map_canvas,"_render")
    timed(Project,"add_dem")
    app=QApplication.instance() or QApplication([])
    me=psutil.Process()
    source=tmp_path / "высота.tif"
    root=tmp_path / "проект"
    with rasterio.open(source,"w",driver="GTiff",width=size,height=size,count=1,
            crs="EPSG:32633",transform=Affine(30,0,300000,0,-30,5500000),
            dtype="int16",nodata=-32768,tiled=True,blockxsize=512,blockysize=512,compress="deflate",
            predictor=2) as ds:
        ds.set_band_unit(1,"m")
        for _,w in ds.block_windows(1):
            block=np.broadcast_to(np.arange(w.col_off,w.col_off+w.width,dtype="int16"),
                (w.height,w.width)).copy()
            if w.row_off==0 and w.col_off==0: block[128:384,128:384]=-32768
            ds.write(block,1,window=w)
    errors=[]
    info=dict(events=timing,size=size,ram=psutil.virtual_memory().total,cpu=os.cpu_count(),os=platform.platform(),
              input_bytes=source.stat().st_size,worker_peak=0,worker_cpu=0,peak_project_bytes=0)
    def create():
        w=ProjectWindow("ru")
        c=ProjectController(w)
        c.map.preview_error.connect(errors.append)
        w.show()
        return w,c
    def rendered(n):
        return len(c.map._items)==n and all(not item.pixmap().isNull() for item in c.map._items)
    def wait_for(predicate):
        _until(lambda: errors or predicate(),timeout=1000,diagnostic=lambda: w.statusBar().currentMessage())
        assert not errors,errors
    w,c=create()
    def sample():
        pid=c._process.processId() if c._process else 0
        if pid:
            try:
                worker=psutil.Process(pid)
                tree=[worker,*worker.children(recursive=True)]
                rss=cpu=0
                for proc in tree:
                    memory=proc.memory_info()
                    ct=proc.cpu_times()
                    rss+=memory.rss
                    cpu+=ct.user+ct.system
                    info["largest_child_peak"]=max(info.get("largest_child_peak",0),memory.peak_wset)
                info["worker_processes"]=max(len(tree),info.get("worker_processes",0))
                info["worker_peak"]=max(info["worker_peak"],rss)
                info["worker_cpu"]=max(info["worker_cpu"],cpu)
            except (psutil.NoSuchProcess,psutil.AccessDenied):
                pass
        try:
            info["peak_project_bytes"]=max(info["peak_project_bytes"],sum(p.stat().st_size for p in root.rglob("*") if p.is_file()))
        except OSError:
            pass
    timer=QTimer()
    beats=[]
    timer.timeout.connect(lambda:beats.append(time.monotonic()))
    probe=QTimer()
    probe.timeout.connect(sample)
    try:
        w.show()
        c.new_project(root)
        wait_for(lambda:not w._busy)
        t=time.monotonic()
        c.import_dem(source,"reference")
        wait_for(lambda:not w._busy and rendered(1))
        info["import_to_view_s"]=time.monotonic()-t
        w.algorithm.setCurrentIndex(w.algorithm.findData("slope"))
        w.tile.setValue(1024)
        assert w.tile.value()==1024
        timer.start(50)
        probe.start(150)
        beats.append(time.monotonic())
        c.run_selected()
        wait_for(lambda:not w._busy and len(c.snapshot["results"])==1 and rendered(2))
        beats.append(time.monotonic())
        timer.stop()
        probe.stop()
        info.update(worker_to_view_s=beats[-1]-beats[0],max_heartbeat_gap_s=max(np.diff(beats)),
                    beats=len(beats)-2,desktop_peak=me.memory_info().peak_wset)
        item=c.snapshot["results"][0]
        assert item["provenance"]["algorithm"]=="slope"
        path=root/item["path"]
        info["output_bytes"]=path.stat().st_size
        with rasterio.open(path) as ds:
            assert ds.crs.to_epsg()==32633 and ds.width==ds.height==size
            assert ds.nodata==-1
            assert ds.read_masks(1,window=Window(127,127,258,258)).max()==0
            assert np.all(ds.read(1,window=Window(127,127,258,258))==-1)
            for x in (size//2,*range(1024,size-2,1024)):
                data=ds.read(1,window=Window(x-1,x-1,3,3),masked=True)
                assert data.count()==9
                np.testing.assert_allclose(data,math.degrees(math.atan(1/30)),rtol=0,atol=1e-5)
        _close(w,c)
        w,c=create()
        t=time.monotonic()
        c.open_project(root)
        wait_for(lambda:not w._busy and rendered(2))
        info["reopen_s"]=time.monotonic()-t
        assert c.snapshot["results"]==[item]
        if size>=5000:
            assert 16*1024**2 < info["worker_peak"] <= 6*1024**3
            assert info["worker_cpu"]>0 and info["beats"]>0
    finally:
        probe.stop()
        timer.stop()
        print("METRICS",json.dumps(info),flush=True)
        Path(f"metrics-{size}.json").write_text(json.dumps(info))
        if not w._busy: _close(w,c)
