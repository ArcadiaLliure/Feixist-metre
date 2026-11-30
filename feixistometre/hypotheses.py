"""Municipal ecological analysis. No inference about individual voters."""
import numpy as np
import pandas as pd
from scipy import stats
from scipy.spatial import cKDTree
import statsmodels.api as sm
from shapely.geometry import shape

PREDICTORS = {
    "pct_born_rest_spain": "Nascuts a la resta d'Espanya",
    "pct_born_abroad": "Nascuts a l'estranger",
}

def analysis_frame(election, population, denominator="valid"):
    """Use one common complete-case sample for the two comparisons."""
    e = election[["ine","municipality","county","county_code","score","group_votes",
                  denominator,"turnout","census"] if denominator not in ("turnout","census")
                  else ["ine","municipality","county","county_code","score","group_votes","turnout","census"]].copy()
    e = e.rename(columns={"score":"vote_pct"})
    e["weight"] = e[denominator]
    p = population[["ine","population",*PREDICTORS]].copy()
    d = e.merge(p,on="ine",validate="one_to_one")
    needed = ["vote_pct","weight","group_votes","population",*PREDICTORS]
    d = d.loc[np.isfinite(d[needed]).all(axis=1) & d["weight"].gt(0) &
              d["population"].gt(0)].copy()
    d["turnout_pct"] = 100*d.turnout/d.census.where(d.census.gt(0))
    return d.reset_index(drop=True)

def pearson(x,y,w=None):
    """Weighted or ordinary Pearson r, undefined for zero variance."""
    x,y = np.asarray(x,float),np.asarray(y,float)
    if len(x)<3:
        return np.nan
    w = np.ones(len(x)) if w is None else np.asarray(w,float)
    if np.any(~np.isfinite(w)) or np.any(w<=0):
        raise ValueError("Pesos invàlids")
    dx=x-np.average(x,weights=w)
    dy=y-np.average(y,weights=w)
    den=np.sqrt(np.dot(w,dx*dx)*np.dot(w,dy*dy))
    return float(np.clip(np.dot(w,dx*dy)/den,-1,1)) if den>0 else np.nan

def global_correlations(d, weighted=False):
    rows=[]
    for col,label in PREDICTORS.items():
        x,y=d[col],d.vote_pct
        r=pearson(x,y,d.weight if weighted else None)
        sp=stats.spearmanr(x,y).statistic if len(d)>=3 and x.nunique()>1 and y.nunique()>1 else np.nan
        rows.append({"Variable":label,"Pearson r":r,"Spearman rho (no ponderat)":sp,"N":len(d)})
    return pd.DataFrame(rows)

def regression(d, weighted=False, controls=False, county_effects=False):
    """OLS/WLS with HC3 covariance; percentage points, Catalonia reference."""
    x=d[list(PREDICTORS)].copy()
    if controls:
        x["log_poblacio"]=np.log(d.population)
        x["participacio_pct"]=d.turnout_pct
    if county_effects:
        x=pd.concat([x,pd.get_dummies(d.county_code,prefix="comarca",drop_first=True,dtype=float)],axis=1)
    x=sm.add_constant(x,has_constant="add").astype(float)
    if not np.isfinite(x).all().all() or len(d)<=x.shape[1]+1 or np.linalg.matrix_rank(x)<x.shape[1]:
        raise ValueError("Mostra insuficient o col·linearitat al model")
    model=sm.WLS(d.vote_pct,x,weights=d.weight) if weighted else sm.OLS(d.vote_pct,x)
    result=model.fit(cov_type="HC3")
    contrast=np.zeros(x.shape[1])
    contrast[x.columns.get_loc("pct_born_rest_spain")]=1
    contrast[x.columns.get_loc("pct_born_abroad")]=-1
    diff=result.t_test(contrast)
    ci=result.conf_int()
    table=pd.DataFrame({"coeficient":result.params,"IC95 inferior":ci[0],
                        "IC95 superior":ci[1],"p nominal":result.pvalues})
    difference={"estimate":float(np.asarray(diff.effect).item()),
                "lower":float(diff.conf_int()[0,0]),"upper":float(diff.conf_int()[0,1]),
                "p":float(np.asarray(diff.pvalue).item())}
    return table, difference, float(result.rsquared)

def centers(geo):
    """Spherical coordinates of polygon centroids; chord distance orders great-circle distance."""
    result={}
    for feature in geo["features"]:
        point=shape(feature["geometry"]).centroid
        lat,lon=np.radians([point.y,point.x])
        result[feature["properties"]["ine"]]=[np.cos(lat)*np.cos(lon),np.cos(lat)*np.sin(lon),np.sin(lat)]
    return result

def local_correlations(d,geo,k=30,weighted=False):
    """Same k nearest complete-case municipalities (including self) for both predictors.
    Missing target municipalities remain uncoloured. No local significance test.
    """
    if k<5:
        raise ValueError("Calen almenys cinc municipis per finestra local")
    coords=centers(geo)
    d=d.loc[d.ine.isin(coords)].reset_index(drop=True)
    if len(d)<k:
        raise ValueError("No hi ha prou municipis amb dades per a aquesta finestra")
    xyz=np.array([coords[i] for i in d.ine])
    dist,indices=cKDTree(xyz).query(xyz,k=k)
    records=[]
    for i,neighbors in enumerate(indices):
        sub=d.iloc[neighbors]
        w=sub.weight if weighted else None
        row={"ine":d.ine.iloc[i],"n":k,
             "radius_km":float(6371*2*np.arcsin(np.clip(dist[i,-1]/2,0,1)))}
        for col in PREDICTORS:
            row[col]=pearson(sub[col],sub.vote_pct,w)
        records.append(row)
    return pd.DataFrame(records)

def correlation_color(r):
    """Fixed diverging scale: blue negative, off-white zero, red positive."""
    if pd.isna(r):
        return "#a8b9c8"
    start=np.array([247,247,247])
    end=np.array([178,24,43] if r>=0 else [33,102,172])
    rgb=np.round(start+min(1,abs(float(r)))*(end-start)).astype(int)
    return "#"+"".join(f"{v:02x}" for v in rgb)

def correlation_geojson(geo,local,column):
    lookup=local.set_index("ine").to_dict("index")
    features=[]
    for f in geo["features"]:
        p=f["properties"]
        row=lookup.get(p["ine"],{})
        r=row.get(column,np.nan)
        features.append({"type":"Feature","geometry":f["geometry"],"properties":{
            "ine":p["ine"],"municipality":p["municipality"],"county":p["county"],
            "r":f"{r:+.3f}" if pd.notna(r) else "Sense dades / variància nul·la",
            "n":str(row["n"]) if "n" in row else "—",
            "radius":f"{row['radius_km']:.1f} km" if "radius_km" in row else "—",
            "fill":correlation_color(r)}})
    return {"type":"FeatureCollection","features":features}
