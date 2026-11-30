"""Import income, poverty and inequality from official INE ADRH 2024 tables."""
from pathlib import Path
import io
import json
import re
import pandas as pd
import requests
from .controls import fold, OUT

TABLES = {
    "08": (30896,37686,30901),
    "17": (31016,37697,31021),
    "25": (31079,37704,31084),
    "43": (31223,37718,31228),
}
VARIABLES = {
    "ine_net_income_person": ("Renda neta mitjana per persona", "€", "renta neta media por persona"),
    "ine_net_income_household": ("Renda neta mitjana per llar", "€", "renta neta media por hogar"),
    "ine_median_income_equivalent": ("Mediana de la renda per unitat de consum", "€", "mediana de la renta por unidad de consumo"),
    "ine_mean_income_equivalent": ("Mitjana de la renda per unitat de consum", "€", "media de la renta por unidad de consumo"),
    "ine_gross_income_person": ("Renda bruta mitjana per persona", "€", "renta bruta media por persona"),
    "ine_gini": ("Índex de Gini", "punts (0–100)", "indice de gini"),
    "ine_p80p20": ("Ràtio de renda P80/P20", "ràtio", "p80/p20"),
    "ine_poverty_60": ("Població amb renda inferior al 60% de la mediana", "%", "por debajo 60% de la mediana"),
}
GROUPS = (tuple(list(VARIABLES)[:5]), ("ine_gini","ine_p80p20"), ("ine_poverty_60",))

def parse_table(frame, codes, variables):
    cols={fold(c).strip():c for c in frame.columns}
    territory=next((c for k,c in cols.items() if k in ("unidades territoriales","municipios","municipio")),None)
    period=cols.get("periodo")
    value=cols.get("total")
    if not all((territory,period,value)):
        raise ValueError(f"Format INE desconegut: {list(frame.columns)}")
    labels=[c for c in frame if c not in (territory,period,value,cols.get("sexo"))]
    if len(labels)!=1:
        raise ValueError(f"Dimensió estadística ambigua: {labels}")
    d=frame.copy()
    d["ine"]=d[territory].astype(str).str.extract(r"^\s*(\d{5})(?=\s|$)")[0]
    d=d.loc[d.ine.isin(codes) & d[period].astype(str).str.strip().eq("2024")].copy()
    if "sexo" in cols:
        d=d.loc[d[cols["sexo"]].map(fold).str.strip().eq("total")]
    d["_label"]=d[labels[0]].map(fold).str.strip()
    d["_value"]=pd.to_numeric(d[value].astype(str).str.replace(".","",regex=False).str.replace(",",".",regex=False),errors="coerce")
    out={}
    for key in variables:
        _,unit,needle=VARIABLES[key]
        match=d.loc[d._label.str.contains(needle,regex=False,na=False),["ine","_value"]]
        if match.ine.duplicated().any():
            raise ValueError("Duplicats de municipi/indicador INE: "+key)
        v=match.set_index("ine")._value
        if key=="ine_poverty_60" or key=="ine_gini":
            v=v.where(v.between(0,100))
        else:
            v=v.where(v.gt(0))
        out[key]=v
    return pd.DataFrame(out)

def download():
    from .geography import load_territory
    codes=load_territory().ine
    all_values=[]
    sources={}
    for province,tables in TABLES.items():
        subset=set(codes[codes.str.startswith(province)])
        cols=[]
        for table,variables in zip(tables,GROUPS):
            url=f"https://www.ine.es/jaxiT3/files/t/csv_bdsc/{table}.csv"
            response=requests.get(url,timeout=(15,120),headers={"User-Agent":"Feixistometre/1.0"})
            response.raise_for_status()
            raw=pd.read_csv(io.BytesIO(response.content),sep=";",dtype=str,encoding="utf-8-sig")
            cols.append(parse_table(raw,subset,variables))
            for key in variables:
                sources.setdefault(key,[]).append(url)
        all_values.append(pd.concat(cols,axis=1))
    result=pd.concat(all_values).reindex(codes.tolist())
    result.index.name="ine"
    meta={}
    for key,(label,unit,_) in VARIABLES.items():
        n=int(result[key].notna().sum())
        if n<100:
            raise ValueError(f"Indicador INE insuficient: {key}: {n}")
        meta[key]={"display":label,"period":"2024","unit":unit,"coverage":n,
                   "source":"INE · Atlas de distribución de renta de los hogares",
                   "url":"https://ine.es/dyngs/INEbase/es/operacion.htm?c=Estadistica_C&cid=1254736177088&idp=1254735976608&menu=resultados",
                   "downloads":sources[key],"family":"income_ine"}
    OUT.mkdir(parents=True,exist_ok=True)
    result.to_csv(OUT/"ine_controls.csv")
    (OUT/"ine_sources.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(pd.DataFrame(meta).T[["display","period","coverage"]].to_string())

if __name__=="__main__":
    download()
