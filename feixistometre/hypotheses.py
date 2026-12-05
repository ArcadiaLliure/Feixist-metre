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
    p = population[["ine","population",*PREDICTORS]+(["pct_born_catalonia"] if "pct_born_catalonia" in population else [])].copy()
    d = e.merge(p,on="ine",validate="one_to_one")
    needed = ["vote_pct","weight","group_votes","population",*PREDICTORS]
    d = d.loc[np.isfinite(d[needed]).all(axis=1) & d["weight"].gt(0) &
              d["population"].gt(0)].copy()
    d["turnout_pct"] = 100*d.turnout/d.census.where(d.census.gt(0))
    if "pct_born_catalonia" not in d:
        d["pct_born_catalonia"]=100-d.pct_born_rest_spain-d.pct_born_abroad
    d=d.loc[np.isfinite(d["pct_born_catalonia"])]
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

def regression(d, weighted=False, controls=False, county_effects=False, extra_controls=()):
    """OLS/WLS with HC3 covariance; percentage points, Catalonia reference."""
    x=d[list(PREDICTORS)].copy()
    if controls:
        x["log_poblacio"]=np.log(d.population)
        x["participacio_pct"]=d.turnout_pct
    for column in extra_controls:
        x[column]=d[column]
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

def correlation_color(r, limit=1):
    """Fixed diverging scale: blue negative, off-white zero, red positive."""
    if pd.isna(r):
        return "#a8b9c8"
    start=np.array([247,247,247])
    end=np.array([178,24,43] if r>=0 else [33,102,172])
    rgb=np.round(start+min(1,abs(float(r))/limit)*(end-start)).astype(int)
    return "#"+"".join(f"{v:02x}" for v in rgb)

def correlation_geojson(geo,local,column):
    lookup=local.set_index("ine").to_dict("index")
    features=[]
    for f in geo["features"]:
        p=f["properties"]
        row=lookup.get(p["ine"],{})
        r=row.get(column,np.nan)
        fmt=lambda v: f"{v:+.3f}" if pd.notna(v) else "Sense dades / variància nul·la"
        features.append({"type":"Feature","geometry":f["geometry"],"properties":{
            "ine":p["ine"],"municipality":p["municipality"],"county":p["county"],
            "r":fmt(r),
            "r_spain":fmt(row.get("pct_born_rest_spain",np.nan)),
            "r_abroad":fmt(row.get("pct_born_abroad",np.nan)),
            "n":str(row["n"]) if "n" in row else "—",
            "radius":f"{row['radius_km']:.1f} km" if "radius_km" in row else "—",
            "fill":correlation_color(r,2 if column=="delta_r" else 1)}})
    return {"type":"FeatureCollection","features":features}

def with_difference(local):
    return local.assign(delta_r=local["pct_born_rest_spain"]-local["pct_born_abroad"])

def model_sample(frame, extra_controls=(), basic_controls=False):
    """Match baseline and adjusted model samples exactly."""
    needed=list(extra_controls)+(["turnout_pct"] if basic_controls else [])
    if not needed:
        return frame.copy()
    return frame.loc[np.isfinite(frame[needed]).all(axis=1)].reset_index(drop=True)

def add_density(frame, geo):
    """Approximate spherical polygon area (km²), not official cadastral area."""
    from math import radians, sin
    def ring_area(ring):
        return abs(sum(radians(b[0]-a[0])*(sin(radians(a[1]))+sin(radians(b[1])))
                       for a,b in zip(ring,ring[1:])))*6371**2/2
    areas={}
    for feature in geo["features"]:
        g=feature["geometry"]
        polys=[g["coordinates"]] if g["type"]=="Polygon" else g["coordinates"]
        areas[feature["properties"]["ine"]]=sum(max(0,ring_area(p[0])-sum(ring_area(r) for r in p[1:])) for p in polys)
    frame=frame.copy()
    area=frame.ine.map(areas)
    frame["log_density"]=np.log((frame.population/area.where(area.gt(0))).where(lambda x:x.gt(0)))
    frame["log_population"]=np.log(frame.population)
    return frame

def residual_moran(frame, geo, weighted=False, controls=False, county_effects=False, extra_controls=(), k=8):
    """Descriptive Moran's I of model residuals, row-standardised directed kNN."""
    x=frame[list(PREDICTORS)].copy()
    if controls:
        x["log_poblacio"]=np.log(frame.population)
        x["participacio_pct"]=frame.turnout_pct
    for col in extra_controls:
        x[col]=frame[col]
    if county_effects:
        x=pd.concat([x,pd.get_dummies(frame.county_code,drop_first=True,dtype=float)],axis=1)
    x=sm.add_constant(x,has_constant="add").astype(float)
    model=sm.WLS(frame.vote_pct,x,weights=frame.weight) if weighted else sm.OLS(frame.vote_pct,x)
    residual=model.fit().resid.to_numpy()
    coords=centers(geo)
    keep=np.array([i in coords for i in frame.ine])
    residual=residual[keep]
    xyz=np.array([coords[i] for i in frame.ine if i in coords])
    if len(residual)<=k:
        return np.nan
    _,indices=cKDTree(xyz).query(xyz,k=k+1)
    z=residual-residual.mean()
    lag=np.array([z[[j for j in row if j!=i][:k]].mean() for i,row in enumerate(indices)])
    return float(np.dot(z,lag)/np.dot(z,z)) if np.dot(z,z)>0 else np.nan

# All three birthplace shares are analysed separately with identical external
# controls. Never include the other two shares in a partial-correlation design:
# the composition sums to 100 and would make the target redundant.
MAP_PREDICTORS = {
    "pct_born_catalonia": "Nascuts a Catalunya",
    **PREDICTORS,
}

def control_matrix(d, basic_controls=False, county_effects=False, extra_controls=()):
    x=pd.DataFrame(index=d.index)
    if basic_controls:
        x["log_poblacio"]=np.log(d.population)
        x["participacio_pct"]=d.turnout_pct
    for col in extra_controls:
        x[col]=d[col]
    if county_effects:
        x=pd.concat([x,pd.get_dummies(d.county_code,prefix="comarca",drop_first=True,dtype=float)],axis=1)
    return x.to_numpy(dtype=float)

def partial_vector(x, y, controls, weights=None):
    """Residual Pearson, fitting controls inside the given sample by WLS/OLS."""
    x,y=np.asarray(x,float),np.asarray(y,float)
    z=np.asarray(controls,float)
    w=np.ones(len(x)) if weights is None else np.asarray(weights,float)
    if not (np.isfinite(x).all() and np.isfinite(y).all() and np.isfinite(z).all()
            and np.isfinite(w).all() and (w>0).all()):
        return np.nan
    if z.shape[1]:
        z=z[:,np.ptp(z,axis=0)>0]
        z=z-np.average(z,axis=0,weights=w)
        scale=np.sqrt(np.average(z*z,axis=0,weights=w))
        keep=scale>0
        z=z[:,keep]/scale[keep]
    z=np.column_stack([np.ones(len(x)),z])
    sw=np.sqrt(w)
    target=np.column_stack([x,y])
    coef,_,rank,_=np.linalg.lstsq(z*sw[:,None],target*sw[:,None],rcond=None)
    # At least five residual degrees of freedom beyond the target regression.
    if len(x)-rank-1<5:
        return np.nan
    residual=target-z@coef
    variance=np.average(residual**2,axis=0,weights=w)
    total_var=np.average((target-np.average(target,axis=0,weights=w))**2,axis=0,weights=w)
    if (variance<=np.maximum(total_var,1)*1e-12).any():
        return np.nan
    return pearson(residual[:,0],residual[:,1],w)

def adjusted_correlations(d,geo,k=30,weighted=False,basic_controls=False,
                          county_effects=False,extra_controls=(),predictors=None):
    """Local partial Pearson on one common complete-case sample."""
    default_birthplaces = predictors is None
    predictors = tuple(MAP_PREDICTORS) if default_birthplaces else tuple(predictors)
    coords=centers(geo)
    d=d.loc[d.ine.isin(coords)].reset_index(drop=True).copy()
    if default_birthplaces and "pct_born_catalonia" not in d:
        d["pct_born_catalonia"]=100-d.pct_born_rest_spain-d.pct_born_abroad
    if k<7 or len(d)<k:
        raise ValueError("Mostra insuficient per a la finestra ajustada")
    z=control_matrix(d,basic_controls,county_effects,extra_controls)
    y=d.vote_pct.to_numpy()
    w=d.weight.to_numpy() if weighted else None
    xs={col:d[col].to_numpy() for col in predictors}
    xyz=np.array([coords[i] for i in d.ine])
    dist,indices=cKDTree(xyz).query(xyz,k=k)
    records=[]
    for i,neighbors in enumerate(indices):
        row={"ine":d.ine.iloc[i],"n":k,
             "radius_km":float(6371*2*np.arcsin(np.clip(dist[i,-1]/2,0,1)))}
        for col,x in xs.items():
            row[col]=partial_vector(x[neighbors],y[neighbors],z[neighbors],
                                    w[neighbors] if w is not None else None)
        records.append(row)
    global_values={col:partial_vector(x,y,z,w) for col,x in xs.items()}
    local = pd.DataFrame(records)
    if default_birthplaces:
        global_values["delta_r"]=global_values["pct_born_rest_spain"]-global_values["pct_born_abroad"]
        local = with_difference(local)
    return local,global_values

def descriptive_coefficients(d, predictors, weighted=False, basic_controls=False,
                             county_effects=False, extra_controls=()):
    """OLS/WLS point estimates for synthetic predictors; no nominal inference."""
    predictors = tuple(predictors)
    z = control_matrix(d, basic_controls, county_effects, extra_controls)
    x = np.column_stack([np.ones(len(d)), d[list(predictors)].to_numpy(float), z])
    target_count = len(predictors)+1
    if len(d) <= x.shape[1]+1 or not np.isfinite(x).all() or np.linalg.matrix_rank(x)<x.shape[1]:
        raise ValueError("Mostra insuficient o col·linearitat a la regressió generacional")
    model = sm.WLS(d.vote_pct.to_numpy(), x, weights=d.weight.to_numpy()) if weighted else sm.OLS(d.vote_pct.to_numpy(), x)
    result = model.fit()
    return dict(zip(predictors, result.params[1:target_count])), float(result.rsquared)
