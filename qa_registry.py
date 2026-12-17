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
    dataset=Path("обучение.zip").resolve()
    export_dataset(p,snapshot,dataset,size=32,stride=32,ratios=(60,20,20))
    with zipfile.ZipFile(dataset) as archive:
        manifest=json.loads(archive.read("manifest.json"))
        assert manifest["annotation_set_revision"]==count
        assert archive.testzip() is None
        masks=sum(n.endswith("/mask.tif") for n in archive.namelist())
        assert masks==sum(n.endswith("/chip.tif") for n in archive.namelist()) and masks>0
        record(masks=masks,excluded=len(manifest["excluded_candidate_ids"]),sha256=hashlib.sha256(dataset.read_bytes()).hexdigest())
    models={}
    for method in (None,EXTRA_TREES,GRADIENT_BOOST):
        archive=Path("модель-"+str(method)+".zip").resolve()
        export_trained_forest(p,dataset,snapshot,archive,seed=23,method=method)
        register_model(p,archive,dataset)
        models[method or "opencv-random-forest"]=hashlib.sha256(archive.read_bytes()).hexdigest()
        record(models=models)
with closing(Project.open(root)) as p:
    rows=catalog_entries(p,"model")
    assert len(rows)==3
    for mid,version,result,_ in rows:
        meta=model_provenance(p,mid)
        assert version==1 and result==rid and meta["annotation_snapshot_checksum"]==digest
        assert meta["annotation_set_revision"]==count
        assert hashlib.sha256((root/"experiments"/(str(mid)+".zip")).read_bytes()).hexdigest()==models[meta["method"]]
    record(reopened_models=len(rows))
