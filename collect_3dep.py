"""USGS 3DEP 1 arc-second, mid-tile technical fixtures. No labels."""
import hashlib
import json
import urllib.request
from pathlib import Path
import numpy as np
import rasterio
from rasterio.warp import reproject, transform, Resampling
from rasterio.transform import from_origin

out = Path("fixtures")
out.mkdir()
for name, zone in [("n40w106", 13), ("n42w097", 14), ("n36w084", 17)]:
    url = f"https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1/TIFF/current/{name}/USGS_1_{name}.tif"
    source = Path(name + ".tif")
    h = hashlib.sha256()
    with urllib.request.urlopen(url,timeout=80) as r, source.open("xb") as f:
        assert r.status==200 and r.geturl()==url
        modified = r.headers.get("Last-Modified")
        while chunk := r.read(1<<20):
            h.update(chunk)
            f.write(chunk)
            assert f.tell()<150_000_000
    with rasterio.open(source,driver="GTiff") as src:
        assert src.crs.to_epsg()==4269 and src.count==1 and src.scales==(1.,) and src.offsets==(0.,)
        assert src.units[0] in ("m","metre","meter","meters",None)
        assert src.nodata is not None
        dst = f"EPSG:{26900+zone}"
        x, y = src.transform*(src.width/2,src.height/2)
        assert int((x+180)//6)+1 == zone
        east,north=transform(src.crs,dst,[x],[y])
        grid=from_origin(round(east[0])-3840,round(north[0])+3840,30,30)
        z=np.full((256,256),-9999,dtype="float32")
        reproject(rasterio.band(src,1),z,dst_transform=grid,dst_crs=dst,dst_nodata=-9999,resampling=Resampling.bilinear,warp_mem_limit=64)
        valid=z[z!=-9999]
        assert valid.size>60000 and np.isfinite(valid).all() and np.ptp(valid)>0
        path=out/(name+".tif")
        with rasterio.open(path,"w",driver="GTiff",height=256,width=256,count=1,dtype="float32",transform=grid,crs=dst,nodata=-9999) as target:
            target.write(z,1)
            target.set_band_unit(1,"m")
        data=dict(url=url, product="USGS 3DEP 1 arc-second, USGS public domain, vertical metres per product specification, no datum correction",date=modified,sha256=h.hexdigest(),original_crs=str(src.crs),units=src.units,shape=src.shape,affine=list(src.transform),nodata=src.nodata,center=[x,y],output=dst,grid=list(grid),method="bilinear",valid=int(valid.size),reference_labels=None,range=[float(valid.min()),float(valid.max())],fixture_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        (out/(name+".json")).write_text(json.dumps(data,indent=2,allow_nan=False))
        print("fixture",name,dst,data["range"],data["sha256"])
