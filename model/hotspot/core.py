"""The data preparation and ranking logic used in the Wuhan hotspot backtest."""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from scipy.special import xlogy
from scipy.stats import rankdata
from sklearn.ensemble import HistGradientBoostingRegressor

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "derived"



def read_inputs(data):
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    for name in ("year.tif", "grid.geojson", "features.csv"):
        if hashlib.sha256((data / name).read_bytes()).hexdigest() != manifest["outputs"][name]["sha256"]:
            raise ValueError(f"Checksum differs: {name}")
    features = json.loads((data / "grid.geojson").read_text(encoding="utf-8"))["features"]
    ids = sorted(f["properties"]["grid_id"] for f in features)
    cells = np.asarray([tuple(map(int, key.split("_"))) for key in ids])
    with Image.open(data / "year.tif") as image:
        if image.tag_v2[33550][:2] != (25, 25):
            raise ValueError("Expected a 25 m raster")
        x0, y0 = image.tag_v2[33922][3:5]
        raster = np.array(image)
    x, y = (cells * 1000).T
    cols, rem_x = np.divmod(x - x0, 25)
    rows, rem_y = np.divmod(y0 - y - 1000, 25)
    cols, rows = cols.astype(int), rows.astype(int)
    if (np.any(rem_x) or np.any(rem_y) or min(cols) < 0 or min(rows) < 0
            or max(cols) + 40 > raster.shape[1] or max(rows) + 40 > raster.shape[0]):
        raise ValueError("Grid and raster alignment differs")
    windows = np.asarray([raster[i:i + 40, j:j + 40] for i, j in zip(rows, cols)])
    histogram = np.column_stack([(windows == year).sum(axis=(1, 2)) for year in range(1985, 2016)])
    cumulative = np.column_stack((np.zeros(len(ids), dtype=int), histogram.cumsum(axis=1)))
    centers = np.column_stack((x + 500, y + 500))
    return ids, cells, raster, (x0, y0), centers, cumulative


def write(path, records):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def order(scores, ids):
    return np.lexsort((ids, -scores))


def signals(hist, geometry, t):
    idx=t-1984
    annual=hist[:,idx]-hist[:,idx-1]
    normal=(hist[:,idx-1]-hist[:,idx-5])/4
    cap=1-hist[:,idx]/1600
    # One-sided Poisson evidence for an increase over recent history, with a two-pixel floor.
    expect=normal+2
    llr=np.where(annual>expect,xlogy(annual,annual/expect)-annual+expect,0)
    departure=(annual-normal)*np.sqrt(cap)
    candidates={"annual_jump":departure}
    features=[annual,normal,cap,llr,departure]
    for window in geometry:
        count=len(window[0])
        new_sum=annual[window].sum(axis=1)
        expected=expect[window].sum(axis=1)
        region=np.where(new_sum>expected,xlogy(new_sum,new_sum/expected)-new_sum+expected,0)/count
        independent=(np.maximum(0,departure[window])>10).mean(axis=1)
        features.extend((region,independent,new_sum/count,departure[window].max(axis=1)))
        candidates[f"synchronized_{count}"]=np.log1p(np.maximum(0,departure))*np.log1p(region)
        candidates[f"breakout_{count}"]=np.sqrt(llr)*np.sqrt(region)*np.square(cap)*independent
    matrix=rankdata(np.column_stack(features),axis=0)/len(annual)
    return candidates,matrix


def inputs():
    ids,xy,raster,(x0,y0),_,hist=read_inputs(DATA)
    tree=cKDTree(xy)
    geometry=[tree.query(xy,k=k)[1] for k in (5,13,25)]
    col=((xy[:,0]*1000-x0)/25).astype(int)
    row=((y0-(xy[:,1]+1)*1000)/25).astype(int)
    axis=np.arange(40)
    blocks=raster[row[:,None,None]+axis[None,:,None],col[:,None,None]+axis[None,None,:]]
    groups=blocks.reshape(-1,2,20,2,20)
    epochs={}
    for t in range(1990,2011):
        proposals,x=signals(hist,geometry,t)
        n=len(ids)
        a=rankdata(proposals["synchronized_13"])/n
        b=rankdata(proposals["breakout_5"])/n
        proposal=.5*(a+b)
        array=rankdata(np.column_stack([v for v in proposals.values()]),axis=0)/n
        subgrid_growth=[]
        for span in (1,3,5):
            new=((groups>t-span)&(groups<=t)).mean(axis=(2,4)).reshape(n,4)
            subgrid_growth.extend((new.max(axis=1),new.std(axis=1),np.count_nonzero(new>=.01,axis=1)))
        with np.load(HERE / "landsat_grid" / f"{t}.npz", allow_pickle=False) as f:
            np.testing.assert_array_equal(ids,f["ids"])
            if any(scene.split("_")[3][:4] != str(t) for scene in f["scenes"]):
                raise ValueError(f"Landsat observations do not match cutoff year {t}")
            optical=f["values"]
        valid=np.isfinite(optical).all(axis=1)
        spectrum=np.full_like(optical,.5)
        spectrum[valid]=rankdata(optical[valid],axis=0)/valid.sum()
        features=np.column_stack((x,array,rankdata(np.column_stack(subgrid_growth),axis=0)/n,
                                 spectrum,valid))
        target=(hist[:,t-1984+5]-hist[:,t-1984])*.000625
        epochs[t]=features,proposal,order(target,ids).argsort(),target
    return ids,epochs


def alternative_pool(epochs, xy, ids):
    distance = cdist(xy, xy)
    weights = np.where((distance > 0) & (distance <= 3), np.exp(-.5 * distance**2), 0)
    weights /= weights.sum(axis=1, keepdims=True)
    n = len(ids)
    result = {}
    for t, (x, priority, ranks, obs) in epochs.items():
        primary = rankdata(priority) / n
        nearby = rankdata(weights @ np.exp(-30 * (1 - primary))) / n
        diffusion = .65 * primary + .35 * nearby
        # A high score from either source qualifies a grid for consideration.
        either = -np.minimum(order(primary, ids).argsort(), order(diffusion, ids).argsort())
        result[t] = x, rankdata(either) / n, ranks, obs
    return result
