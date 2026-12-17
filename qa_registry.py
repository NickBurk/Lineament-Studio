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
report=dict(dem=src,platform=platform.platform(),scope="Synthetic labels on real terrain for data integrity only. No accuracy inference.")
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
    source,count=review_source(p,UUID(rid))
    record(count=count,result=rid)
    when=datetime.now(timezone.utc)
    decisions=tuple(ReviewDecision(i,ReviewStatus.ACCEPTED if i%2 else ReviewStatus.REJECTED,i,0,when,notes="Synthetic QA label") for i in range(1,count+1))
    review=ReviewSet(uuid4(),uuid4(),"QA pipeline",source,when,decisions)
    snapshot=Path("эксперт.json").resolve()
    export_review_snapshot(p,review,snapshot)
    register_review_history(p,snapshot)
    record(registered=len(catalog_entries(p,"review")))
with closing(Project.open(root)) as p:
    historic,_=select_review_revision(p,str(review.id),1)
    latest,digest=select_review_revision(p,str(review.id),count)
    assert historic.decisions==decisions[:1] and latest==review
    import rasterio
    other=Path('second.tif').resolve()
    with rasterio.open(path) as src:
        with rasterio.open(other,'w',driver='GTiff',width=64,height=64,dtype='float32',count=1,crs=src.crs,transform=src.transform) as dst:
            dst.write(src.read(1,window=((0,64),(0,64))),1)
    p.add_dem(other,'copy')
from PySide6.QtWidgets import QApplication,QFileDialog,QDialog,QDialogButtonBox,QSpinBox,QLabel
from PySide6.QtCore import QEventLoop,QTimer
from lineament_desktop import controller as mod
from lineament_desktop.workspace import ProjectWindow
from collections import Counter
import time
app=QApplication([])
view=ProjectWindow('ru')
ctrl=mod.ProjectController(view)
def wait():
    deadline=time.monotonic()+300
    while view._busy and time.monotonic()<deadline:
        app.processEvents()
        time.sleep(0.01)
    assert not view._busy,view.statusBar().currentMessage()
def configure(dialog):
    size,stride=dialog.findChildren(QSpinBox)
    size.setValue(16)
    stride.setValue(16)
    preview=dialog.findChild(QLabel,'chipPlan').text()
    assert preview==view.text['chip_plan'].format(width=256,height=256,train=160,validation=16,test=16),preview
    assert dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).isEnabled()
    record(preview=preview)
    return QDialog.DialogCode.Accepted
output=Path('эксперт-версия-2.zip').resolve()
QDialog.exec=configure
QFileDialog.getSaveFileName=lambda *args,**kwargs:(str(output),'')
try:
    ctrl.open_project(root)
    wait()
    view.dem.setCurrentIndex(view.dem.findData(next(row['asset_id'] for row in ctrl.snapshot['assets'] if row['metadata']['width']==64)))
    ctrl._inspect_dataset_source((str(review.id),2))
    wait()
    assert output.exists(),view.statusBar().currentMessage()
    with zipfile.ZipFile(output) as z:
        doc=json.loads(z.read('manifest.json'))
        assert doc['annotation_set_revision']==2 and doc['annotation_set_id']==str(review.id)
        assert doc['source_asset_id']==aid and doc['territory_ratios']==[70,15,15]
        stats=Counter(n.split('/')[0] for n in z.namelist() if n.endswith('/mask.tif'))
        assert stats==dict(train=160,validation=16,test=16),stats
        assert z.testzip() is None
        record(actual=stats,selected_revision=2)
finally:
    ctrl.shutdown()
    view.close()
