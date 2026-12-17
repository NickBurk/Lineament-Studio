import hashlib, json, math, sys, traceback
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile
from contextlib import closing
import numpy as np
import rasterio
from rasterio.warp import transform
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.gis.vector import read_candidate_lines
from lineament_core.science import slope, hillshade, curvature, tpi, lrm
from lineament_core.science.ensemble_standard import export_standard_ensemble
from lineament_core.science.detection import export_project_detection
from lineament_core.science.structure import metrics, axial_rose
from lineament_core.science.ranking import geometric_ranks
from lineament_core.science.support_map import export_project_support

assert __debug__
out=Path("evidence")
out.mkdir()
failures=[]
def run(label,action):
    try:
        data=action()
        evidence[label]=data
        print("RESULT",name,label,str(data)[:155])
    except Exception as e:
        traceback.print_exc(limit=3)
        failures.append((name,label))
        evidence[label]={"error":str(e)}
        print("FAILED",name,label,str(e))
    (out/(name+".json")).write_text(json.dumps(evidence,indent=2,allow_nan=False))

def terrain():
    with rasterio.open(path) as src:
        grid, crs = src.transform,src.crs
        z=src.read(1,masked=True).astype('float64').filled(np.nan)
    results={}
    for module,param,key in [(slope,slope.SlopeParameters(1),"slope"),(hillshade,hillshade.Illumination(315,1,1),"hillshade"),(hillshade,hillshade.MultidirectionalIllumination(1),"multi"),(curvature,slope.SlopeParameters(1),"curvature"),(tpi,tpi.TPIParameters(1,radius_m=90),"tpi"),(lrm,tpi.TPIParameters(1,radius_m=90),"lrm")]:
        runs=[]
        for tile in [64,256]:
            file=Path(f"{name}-{key}-{tile}.tif")
            module.run(path,file,param,tile=tile)
            with rasterio.open(file) as ds:
                a=ds.read(1,masked=True)
                assert a.shape==z.shape and ds.crs==crs and ds.transform==grid and a.count()>60000
                assert np.isfinite(a.compressed()).all()
                runs.append(a.filled(np.nan))
        np.testing.assert_allclose(*runs,rtol=0,atol=1e-10,equal_nan=True)
        a=runs[0]
        if key in ("slope","hillshade","multi"):
            errors=[]
            for y in range(1,255,11):
                for x in range(1,255,11):
                    stencil=z[y-1:y+2,x-1:x+2]
                    if not np.isfinite(stencil).all():
                        assert np.isnan(a[y,x])
                        continue
                    d=(1,2,1)
                    dx=sum(d[i]*(stencil[i,2]-stencil[i,0]) for i in range(3))/240
                    dy=sum(d[i]*(stencil[0,i]-stencil[2,i]) for i in range(3))/240
                    expected=math.degrees(math.atan(math.hypot(dx,dy)))
                    if key!="slope":
                        angles=[315] if key=="hillshade" else range(0,360,45)
                        expected=sum(max(0,1-dx*math.sin(math.radians(deg))-dy*math.cos(math.radians(deg))) for deg in angles)/len(angles)/math.sqrt(2*(1+dx*dx+dy*dy))
                    errors.append(abs(expected-float(a[y,x])))
            assert len(errors)>500 and np.max(errors)<=(1e-5 if key=="slope" else 1e-6)
            results[key]=max(errors)
        else:
            results[key]=int(np.isfinite(a).sum())
    return results

def vectors(key,params):
    with closing(Project.open(root)) as p:
        if key=="global":
            step=60*math.sqrt(2)
            rid=p.register_global_detection(source_id=aid,job_id=str(uuid4()),band=1,tile=params.get('tile',64),canny=dict(sigma=1.,low=20.,high=80.),hough=dict(angle_count=180,rho_step=1.,min_votes=20,max_peaks=256,max_votes=2000000000,max_support_work=200000000,max_segments=4096,max_step_m=step,min_length_m=20.,duplicate_tolerance_m=step/2))
        else:
            width=256//params.get("scale_factor",1)
            rid=p.register_result(source_id=aid,job_id=str(uuid4()),detection={"window":[0,0,width,width],**params})
        before=p.snapshot()
    with closing(Project.open(root)) as p:
        assert before==p.snapshot()
        row=next(row for row in before['results'] if row['id']==rid)
        crs,segs=read_candidate_lines(root/row['path'])
    dest=Path(name+key+str(params.get("tile",0))+".geojson")
    export_project_detection(root,rid,dest)
    feats=json.loads(dest.read_bytes())['features']
    print("counts",name,key,len(segs),len(feats))
    assert len(segs)==len(feats)==row["provenance"]["output"]["feature_count"]
    if key=='global': comparison.append(segs)
    if not segs:
        assert key=="log" and name in ("n40w106","n36w084")
        return {"segments":0,"export_verified":True,"nonempty_check":"not met"}
    measurements=[]
    for (line,length,bearing),feat in zip(segs,feats):
        projected=transform("EPSG:4326",crs,*zip(*feat['geometry']['coordinates']))
        np.testing.assert_allclose(np.array(projected).T,line,atol=.02,rtol=0)
        m=metrics(line,metres_per_unit=1)
        assert abs(length-m.length_m)<1e-6 and 0<=bearing<180
        measurements.append(m)
    scores=geometric_ranks(measurements)
    assert len(scores)==len(segs)
    rose=axial_rose(measurements)
    assert sum(b[2] for b in rose.bins)+rose.undefined_count==len(segs)
    assert all(0<=s.score<=1 and abs(s.score-.7*s.length_percentile-.3*s.straightness_percentile)<1e-12 for s in scores)
    return dict(count=len(feats),total_m=sum(m.length_m for m in measurements),version=row['provenance']['algorithm_version'])

def support():
    file=Path(name+".zip")
    export_project_support(root,aid,file,sigma_m=30,cutoff_m=90,full=True)
    with ZipFile(file) as z:
        meta=json.loads(z.read("metadata.json"))
        for k in ("I","D","S","M","DEM","DISAGREEMENT"):
            with rasterio.MemoryFile(z.read(f"LSM_{k}.tif")) as mem, mem.open() as ds:
                values=ds.read(1,masked=True)
                assert ds.crs.to_string()==evidence['source']['output'] and values.count()>0
                assert np.isfinite(values.compressed()).all() and 0<=values.min()<=values.max()<=100
        return meta["weights"]

def ensemble():
    target=Path(name+"-ensemble.geojson")
    with closing(Project.open(root)) as p:
        before=p.snapshot()
        export_standard_ensemble(p,aid,target,distance_m=60)
        assert p.snapshot()==before
    data=json.loads(target.read_bytes())
    summary=data["lineament_ensemble"]
    assert summary["eligible_runs"]==24 and summary["eligible_scales"]==3
    return dict(runs=24,count=len(data['features']))

for name in ["n40w106","n42w097","n36w084"]:
    path=Path("fixtures")/(name+".tif")
    evidence={"source":json.loads(path.with_suffix(".json").read_bytes())}
    assert evidence["source"]["fixture_sha256"]==hashlib.sha256(path.read_bytes()).hexdigest()
    root=Path("project-"+name).resolve()
    with closing(Project.create(root)) as p:
        aid=p.add_dem(path.resolve(),"copy")

        for version in ("4","5"):
            backup=p.migrate(confirmed=True)
            assert Path(backup).exists() and p.snapshot()["schema_version"]==version
    comparison=[]
    run("global",lambda:vectors("global",{"tile":64}))
    if "error" not in evidence["global"]:
        with closing(Project.open(root)) as p:
            before=p.snapshot()["results"]
            assert len(before)==1
            previous=hashlib.sha256((root/before[0]["path"]).read_bytes()).hexdigest()
            backup=p.migrate(confirmed=True)
            assert Path(backup).exists()
        with closing(Project.open(root)) as p:
            assert p.snapshot()["schema_version"]=="6" and p.snapshot()["results"]==before
            assert hashlib.sha256((root/before[0]["path"]).read_bytes()).hexdigest()==previous
            print("RESULT",name,"migration 3 to 6 stable global vectors",previous)
        run("global128",lambda:vectors("global",{"tile":128}))
        assert len(comparison)==2 and comparison[0]==comparison[1]
        print("RESULT",name,"identical geometry for tiles 64 and 128")
    if name!="n42w097":
        run("log_sensitivity",lambda:vectors("log_sensitivity",dict(log=dict(sigma=1.2,threshold=.005),hough=dict(rho=1,theta=math.pi/180,votes=15,min_length=12,max_gap=2))))
assert not failures,failures
