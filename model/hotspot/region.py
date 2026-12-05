"""Regional adapter for Yang Xiang's two-stage hotspot model."""
import csv
import io
import json
import zipfile
import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import rankdata
from threadpoolctl import threadpool_limits
from core import alternative_pool, signals, order
from run_backtest import forecast

QUADS = ("nw", "ne", "sw", "se")
OPTICAL = ("ndvi", "ndbi", "mndwi", "bare_frac", "water_frac")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def calculate(payload):
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        required = ("region.json", "grid.geojson", "annual.csv")
        require(all(z.namelist().count(k)==1 for k in required), "ZIP 根目录需要 region.json、grid.geojson 和 annual.csv")
        require(sum(z.getinfo(k).file_size for k in required)<100_000_000,"解压后数据超过 100 MB")
        meta=json.loads(z.read(required[0]).decode("utf-8-sig"))
        geo=json.loads(z.read(required[1]).decode("utf-8-sig"))
        table=csv.DictReader(io.StringIO(z.read(required[2]).decode("utf-8-sig")))
        require(set(("grid_id","year",*QUADS,*OPTICAL)).issubset(table.fieldnames or []),"annual.csv 缺少必需字段")
        start, end, evaluated=meta["start_year"],meta["cutoff_year"],meta["has_observations"]
        require(type(evaluated) is bool and type(start) is int and type(end) is int and 10<=end-start<=50,"年份范围或 has_observations 无效")
        require(isinstance(meta["name"],str) and 0<len(meta["name"].strip())<=80,"地区名称无效")
        features=geo["features"]
        require(geo["type"]=="FeatureCollection" and 120<=len(features)<=5000,"支持 120–5,000 个公里网格")
        # Integer kilometre grid coordinates identify the neighbourhood in the equal-area mesh.
        ids=sorted(f["properties"]["grid_id"] for f in features)
        require(len(set(ids))==len(ids),"grid_id 重复")
        xy=np.asarray([tuple(map(int,key.split("_"))) for key in ids])
        require(xy.shape==(len(ids),2) and len(np.unique(xy,axis=0))==len(ids),"网格编号须为唯一的等面积公里网格 列号_行号")
        for f in features:
            g=f["geometry"]
            rings=g["coordinates"] if g["type"]=="Polygon" else [r for part in g["coordinates"] for r in part] if g["type"]=="MultiPolygon" else []
            require(len(rings)>0,"网格需要 Polygon 或 MultiPolygon")
            for ring in rings:
                pts=np.asarray(ring,dtype=float)
                require(pts.ndim==2 and pts.shape[0]>=4 and pts.shape[1]==2 and np.isfinite(pts).all() and (np.abs(pts)<= [180,85.05]).all() and np.array_equal(pts[0],pts[-1]),"网格坐标须为 WGS84 经纬度闭合环")
        n=len(ids)
        index={key:i for i,key in enumerate(ids)}
        years=end-start+1+(5 if evaluated else 0)
        quads=np.zeros((years,n,4),dtype=int)
        seen=np.zeros((years,n),dtype=bool)
        optics=np.full((end-start+1,n,5),np.nan)
        for r in table:
            k=int(r["year"])-start
            require(r["grid_id"] in index and 0<=k<years,"年度记录编号或年份超界")
            i=index[r["grid_id"]]
            require(not seen[k,i],"同格同年存在重复记录")
            counts=[int(r[c]) for c in QUADS]
            require(min(counts)>=0 and max(counts)<=400,"象限新增像元数应为 0–400")
            quads[k,i]=counts
            if k<=end-start and any(r[c].strip() for c in OPTICAL):
                v=np.array([float(r[c]) for c in OPTICAL])
                require(np.isfinite(v).all() and (abs(v[:3])<=1).all() and ((v[3:]>=0)&(v[3:]<=1)).all(),"光谱指标无效")
                optics[k,i]=v
            seen[k,i]=True
        require(seen.all(),"存在缺失的网格年份记录")
        require((quads.sum(axis=0)<=400).all(),"同一象限累计首次出现像元超过 400")
    tree=cKDTree(xy)
    require((tree.query(xy,k=2)[0][:,1]<=3).all(),"存在三公里内无邻格的孤立网格")
    windows=[tree.query(xy,k=k)[1] for k in (5,13,25)]
    cumulative=np.vstack((np.zeros(n,dtype=int),quads.sum(axis=2).cumsum(axis=0))).T
    epochs={}
    with threadpool_limits(limits=2):
        for k in range(5,end-start+1):
            if k>end-start-5 and k!=end-start: continue
            # signals uses 1985 as its positional origin. No calendar information is shifted in the inputs.
            proposals,x=signals(cumulative,windows,1985+k)
            priority=0.5*(rankdata(proposals["synchronized_13"])/n + rankdata(proposals["breakout_5"])/n)
            proposal_features=rankdata(np.column_stack(list(proposals.values())),axis=0)/n
            quad_features=[]
            for span in (1,3,5):
                increment=quads[k-span+1:k+1].sum(axis=0)/400
                quad_features.extend((increment.max(axis=1),increment.std(axis=1),np.count_nonzero(increment>=.01,axis=1)))
            valid=np.isfinite(optics[k]).all(axis=1)
            spectrum=np.full((n,5),.5)
            if valid.any(): spectrum[valid]=rankdata(optics[k,valid],axis=0)/valid.sum()
            x=np.column_stack((x,proposal_features,rankdata(np.column_stack(quad_features),axis=0)/n,spectrum,valid))
            obs=quads[k+1:k+6].sum(axis=(0,2))*.000625
            epochs[start+k]=(x,priority,order(obs,ids).argsort(),obs)
        require(any(y+5<=end and e[3].max()>0 for y,e in epochs.items()),"训练时期没有可用的新增面积")
        epochs=alternative_pool(epochs,xy,ids)
        scores,pool=forecast(end,ids,epochs)
    sequence=order(scores,ids)
    obs=epochs[end][3]
    actual=order(obs,ids).argsort()+1
    proposal=order(epochs[end][1],ids).argsort()+1
    rows=[dict(id=ids[i],pred=j,actual=int(actual[i]) if evaluated else None,obs=float(obs[i]) if evaluated else None,candidate=int(proposal[i])) for j,i in enumerate(sequence,1)]
    return dict(name=meta["name"],cutoff=end,grid=geo,rows=rows)


