"""Download official municipal covariates in bulk from Idescat EMEX.
Keep source labels, reference periods, units and missingness; no imputation.
"""
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API = "https://api.idescat.cat/emex/v1/dades.xml"
OUT = Path(__file__).resolve().parents[1] / "data" / "controls"
# Table/row rules are intentionally conservative. Never use a composite including
# immigration, or birthplace/nationality shares, as a default confounder.
RULES = [
    ("age", r"poblacio.*per grups d.edat", r"de 0 a 14|de 15 a 64|de 65 a 84|de 85|total", "share"),
    ("sex", r"^poblacio\. per sexe$", r"^dones$|^total$", "share"),
    ("education", r"nivell de formacio assolit", r"educacio primaria|primera etapa|segona etapa|educacio superior|estudis superiors", "percent"),
    ("activity", r"poblacio.*relacio amb l.activitat economica", r"ocupada|desocupada|activa|inactiva", "activity"),
    ("unemployment", r"atur registrat.*per sectors", r"^total$", "percapita"),
    ("sectors", r"afiliacions.*regim general.*per sectors", r"agricultura|industria|construccio|serveis|total", "share"),
    ("housing", r"habitatges familiars principals.*regim de tinenca", r"propietat|lloguer|total", "share"),
    ("housing", r"habitatges familiars.*per tipus", r"no principals|total", "share"),
    ("income", r"renda.*bruta.*llars|renda familiar disponible bruta", r"per habitant|per persona", "level"),
    ("income_tax", r"impost sobre la renda.*persones fisiques", r"per declarant", "level"),
    ("language", r"coneixement del catala", r"sap parlar|el sap parlar|sap escriure|el sap escriure|total", "share"),
    ("territory", r"indicadors geografics|densitat de poblacio", r"^densitat$|^superficie$|^altitud$", "level"),
    ("household", r"llars.*grandaria", r"una persona|total", "share"),
    ("pensions", r"pensions contributives.*seguretat social", r"pensio mitjana", "level"),
]

def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD",str(s).lower()) if unicodedata.category(c)!="Mn").replace("’","'")

def text(node, tag):
    return (node.findtext(tag) or "").strip()

def catalog(root):
    selected={}
    for table in root.findall(".//gg//t"):
        title=text(table,"c")
        for f in table.findall("./ff/f"):
            label=text(f,"c")
            for family,table_re,row_re,kind in RULES:
                if re.search(table_re,fold(title)) and re.search(row_re,fold(label)):
                    ident=f.get("id")
                    if ident and re.fullmatch(r"f\d+",ident):
                        selected[ident]={"id":ident,"table_id":table.get("id"),"table":title,
                                         "row":label,"family":family,"kind":kind}
                    break
    return selected

def parse_batch(root, chosen):
    cols=[(c.get("id"),c.get("scheme")) for c in root.findall("./cols/col")]
    if not cols:
        raise ValueError("Idescat: resposta sense columnes")
    muni=[(i,code[:5]) for i,(code,scheme) in enumerate(cols)
          if scheme=="mun" and code and re.fullmatch(r"\d{6}",code)]
    if len({code for _,code in muni})!=len(muni):
        raise ValueError("Idescat: codis municipals duplicats")
    values={}
    meta={}
    for row in root.findall("./indicadors/i"):
        ident=row.get("id")
        if ident not in chosen or row.get("error"):
            continue
        vector=text(row,"v").split(",")
        if len(vector)!=len(cols):
            raise ValueError("Idescat: vector de longitud incorrecta "+ident)
        period=text(row,"r")
        years=re.findall(r"\b(?:19|20)\d{2}\b",period)
        # Keep older published covariates visible, but do not use post-election periods.
        if not years or max(map(int,years))>2026:
            continue
        updated=text(row,"updated")
        if updated[:10] and updated[:10]>"2026-11-29":
            continue
        unit=text(row,"u")
        vals=pd.Series({code:pd.to_numeric(vector[i],errors="coerce") for i,code in muni},dtype=float)
        if not np.isfinite(vals).any():
            continue
        values[ident]=vals
        meta[ident]={**chosen[ident],"label":text(row,"c") or chosen[ident]["row"],
                     "period":period,"unit":unit,"source":text(row,"s") or "Idescat",
                     "url":text(row,"l") or "https://www.idescat.cat/emex/","updated":updated}
    return values,meta

def derive_controls(values,meta,population):
    """Produce comparable rates; never silently mix denominators from different years."""
    base=pd.DataFrame(values)
    result=pd.DataFrame(index=population.index)
    manifest={}
    for ident,m in meta.items():
        v=base[ident].reindex(result.index)
        kind=m["kind"]
        label=m["table"]+" · "+m["row"]
        unit=m["unit"]
        if kind=="share":
            if fold(m["row"])=="total" or "%" in m["row"]:
                continue
            totals=[key for key,other in meta.items() if other["table_id"]==m["table_id"]
                    and other["period"]==m["period"] and fold(other["row"])=="total"]
            if len(totals)!=1:
                continue
            denom=base[totals[0]].reindex(result.index)
            v=100*v/denom.where(denom.gt(0))
            v=v.where(v.between(0,100))
            unit="%"
        elif kind=="activity":
            if not re.search(r"desocupada|aturada",fold(m["row"])):
                continue
            active=[key for key,other in meta.items() if other["table_id"]==m["table_id"]
                    and other["period"]==m["period"] and re.search(r"^poblacio activa$|^activa$",fold(other["row"]))]
            if len(active)!=1:
                continue
            denom=base[active[0]].reindex(result.index)
            v=(100*v/denom.where(denom.gt(0))).where(lambda x:x.between(0,100))
            label="Taxa d'atur censal"
            unit="%"
        elif kind=="percent":
            if "%" not in unit and "percent" not in fold(unit):
                continue
            v=v.where(v.between(0,100))
        elif kind=="percapita":
            # 2025 population denominator; this is not the unemployment rate.
            if "2025" not in m["period"]:
                continue
            v=1000*v/population.where(population.gt(0))
            label="Atur registrat (per 1.000 habitants)"
            unit="per 1.000 habitants"
        else:
            if re.search(r"^superficie$",fold(m["row"])):
                continue
        v=v.replace([np.inf,-np.inf],np.nan)
        if kind=="level" and "index" in fold(unit):
            continue
        if v.notna().sum()<100 or v.nunique()<2:
            continue
        key="idescat_"+ident
        result[key]=v
        manifest[key]={**m,"display":label,"unit":unit,"coverage":int(v.notna().sum())}
    result.index.name="ine"
    return result.reset_index(),manifest

def download_controls():
    from .geography import load_territory
    from .demography import municipal_birthplaces
    territory=load_territory()
    population,_=municipal_birthplaces(territory)
    pop=population.set_index("ine").population
    session=requests.Session()
    session.headers["User-Agent"]="Feixistometre/1.0 (public municipal statistical research)"
    session.mount("https://",HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1,status_forcelist=[429,500,502,503,504],respect_retry_after_header=True)))
    def get(**params):
        response=session.get(API,params={**params,"lang":"ca"},timeout=(10,60))
        response.raise_for_status()
        return ET.fromstring(response.content)
    selected={}
    for code in ("080193","081000","250122"):
        selected.update(catalog(get(id=code)))
    if not selected:
        raise ValueError("No s'han identificat indicadors oficials")
    ids=sorted(selected)
    values,meta={},{}
    for start in range(0,len(ids),5):
        chunk=ids[start:start+5]
        v,m=parse_batch(get(i=",".join(chunk),tipus="mun"),selected)
        values.update(v);meta.update(m)
    result,manifest=derive_controls(values,meta,pop)
    if len(result)!=947 or len(manifest)<3:
        raise ValueError(f"Importació insuficient: {len(result)} municipis, {len(manifest)} variables")
    OUT.mkdir(parents=True,exist_ok=True)
    result.to_csv(OUT/"municipal_controls.csv",index=False)
    (OUT/"sources.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Variables verificades:",len(manifest))
    print(pd.DataFrame(manifest).T[["display","period","unit","coverage"]].to_string())

def load_controls():
    path=OUT/"municipal_controls.csv"
    manifest=OUT/"sources.json"
    if not path.exists() or not manifest.exists():
        return pd.DataFrame({"ine":pd.Series(dtype=str)}),{}
    frame=pd.read_csv(path,dtype={"ine":str})
    meta=json.loads(manifest.read_text(encoding="utf-8"))
    if frame.ine.duplicated().any() or set(frame.columns)-{"ine"}!=set(meta):
        raise ValueError("Fitxer de controls o metadades inconsistent")
    # Retain the raw snapshot but exclude redundant and irrelevant controls.
    excluded={"idescat_f335","idescat_f401","idescat_f8"}
    frame=frame.drop(columns=list(excluded & set(frame.columns)))
    meta={k:v for k,v in meta.items() if k not in excluded}
    # Independent rounding of very small affiliation counts can yield shares
    # that do not sum to 100. Exclude large discrepancies; retain modest rounding.
    sector_cols=[c for c,m in meta.items() if m.get("family")=="sectors"]
    if len(sector_cols)==4:
        complete=frame[sector_cols].notna().all(axis=1)
        bad=complete & frame[sector_cols].sum(axis=1).sub(100).abs().gt(5)
        frame.loc[bad,sector_cols]=np.nan
        for c in sector_cols:
            meta[c]["coverage"]=int(frame[c].notna().sum())
            meta[c]["note"]="Excloses sumes sectorials que difereixen més de 5 pp del 100% (arrodoniment)."
    ine_path=OUT/"ine_controls.csv"
    ine_manifest=OUT/"ine_sources.json"
    if ine_path.exists() and ine_manifest.exists():
        extra=pd.read_csv(ine_path,dtype={"ine":str})
        extra_meta=json.loads(ine_manifest.read_text(encoding="utf-8"))
        if extra.ine.duplicated().any() or set(extra.columns)-{"ine"}!=set(extra_meta):
            raise ValueError("Fitxer de controls INE inconsistent")
        frame=frame.merge(extra,on="ine",how="left",validate="one_to_one")
        meta.update(extra_meta)
    return frame,meta

if __name__=="__main__":
    download_controls()
