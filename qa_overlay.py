import math, json, hashlib, zipfile, platform
from pathlib import Path
from uuid import UUID,uuid4
from contextlib import closing
from datetime import datetime,timezone
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.data.artifact_catalog import (register_review_history,register_model,model_provenance,select_review_revision,catalog_entries)
from lineament_core.infrastructure.data.review_snapshot import export_review_snapshot,review_source
from lineament_core.infrastructure.data.dataset_export import export_dataset
from lineament_core.infrastructure.data.ml_dataset import export_trained_forest
from lineament_core.review import ReviewDecision, ReviewSet, ReviewStatus
from lineament_core.science.classical_ensembles import EXTRA_TREES,GRADIENT_BOOST

name="n42w097"
path=Path("fixtures")/(name+".tif")
src=json.loads(path.with_suffix(".json").read_bytes())
assert src["fixture_sha256"]==hashlib.sha256(path.read_bytes()).hexdigest()
dest=Path("evidence")
dest.mkdir()
report=dict(dem=src,platform=platform.platform(),scope="USGS terrain. Candidate traces used only for overlay registration checks, no geological labels.")
def record(**fields):
    report.update(fields)
    print("CHECK",fields,flush=True)
    (dest/"integrity.json").write_text(json.dumps(report,indent=2))
root=Path("Проект с пробелами").resolve()
with closing(Project.create(root)) as p:
    aid=p.add_dem(path.resolve(),"copy")
    for ver in ("4","5","6"):
        assert Path(p.migrate(confirmed=True)).exists() and p.snapshot()["schema_version"]==ver
    step=60*math.sqrt(2)
    rid=p.register_global_detection(source_id=aid,job_id=str(uuid4()),band=1,tile=128,canny=dict(sigma=1.,low=20.,high=80.,percentile=True),hough=dict(angle_count=180,rho_step=1.,min_votes=80,max_peaks=256,max_votes=2000000000,max_support_work=200000000,max_segments=4096,max_step_m=step,min_length_m=20.,duplicate_tolerance_m=step/2))
    before=p.snapshot()
    row=next(row for row in before['results'] if row['id']==rid)
import numpy as np, rasterio, shutil, struct
from lineament_core.science.detection import export_project_detection
from lineament_core.infrastructure.gis.vector import read_candidate_lines
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog
from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow
from pyogrio.raw import write as write_vector
from unittest.mock import patch

with rasterio.open(path) as ds:
    transform=ds.transform
    crs=ds.crs
gpkg=Path("Проверка линий.gpkg").resolve()
shutil.copyfile(root/row['path'],gpkg)
geojson=gpkg.with_suffix(".geojson")
export_project_detection(root,rid,geojson)
src_crs,lines=read_candidate_lines(gpkg)
assert crs==rasterio.crs.CRS.from_user_input(src_crs)
shp=gpkg.with_suffix(".shp")
wkb=[]
expected=[]
for (a,b),length,bearing in lines:
    wkb.append(struct.pack("<BII4d",1,2,2,*a,*b))
    expected.extend([(~transform)@a,(~transform)@b])
assert len(wkb)>0
write_vector(shp,np.array(wkb,dtype=object),[],[],driver="ESRI Shapefile",geometry_type="LineString",crs=crs.to_string())
record(count=len(wkb),crs=crs.to_string(),transform=list(transform),parameters=row['provenance']['parameters'])
def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
original={f:digest(f) for f in [root/'project.lspx',root/row['path'],*gpkg.parent.glob(gpkg.stem+".*")]}
app=QApplication([])
view=ProjectWindow('ru')
controller=ProjectController(view)
def wait(condition):
    for _ in range(1500):
        if condition(): return
        QTest.qWait(20)
    raise AssertionError(view.statusBar().currentMessage())
try:
    view.show()
    controller.open_project(root)
    wait(lambda:not view._busy)
    assert view.actions['geology_raster'].isEnabled(),view.statusBar().currentMessage()
    for f in (geojson,gpkg,shp):
        n=view.layers.topLevelItemCount()
        with patch.object(QFileDialog,"getOpenFileName",return_value=(str(f),"")):
            view.actions['geology_raster'].trigger()
            wait(lambda:not view._busy)
        assert view.layers.topLevelItemCount()==n+1,(f,view.statusBar().currentMessage())
        assert controller.map._layers[n].kind=="geology_faults"
        item=controller.map._items[n]
        wait(lambda:not item.path().isEmpty())
        pts=item.path()
        actual=[(pts.elementAt(k).x,pts.elementAt(k).y) for k in range(pts.elementCount())]
        assert len(actual)==len(expected)
        errors=np.linalg.norm(np.array(actual)-np.array(expected),axis=1)
        metres=float(errors.max())*abs(transform.a)
        record(**{f.suffix[1:]:dict(points=len(actual),max_error_m=metres)})
        assert metres<=.02
        entry=view.layers.topLevelItem(n)
        entry.setCheckState(0,Qt.CheckState.Unchecked)
        assert not item.isVisible()
        entry.setCheckState(0,Qt.CheckState.Checked)
        assert item.isVisible()
finally:
    controller.shutdown()
    view.close()
    view.deleteLater()
    QCoreApplication.sendPostedEvents(view,QEvent.Type.DeferredDelete)
assert all(digest(f)==sha for f,sha in original.items())
with closing(Project.open(root)) as p:
    assert p.snapshot()==before
record(reopened=True,unchanged=len(original))
