import io
import pandas as pd

COUNTS = ["census","turnout","blank","null"]
REQUIRED = ["ine","municipality","election","party","votes",*COUNTS,"source_url"]
PRESETS = {"Feixistòmetre": ["VOX","FO","PP","SALF"], "Catalanòmetre": []}
DENOMINATORS = {"Vots vàlids":"valid","Vots a candidatures":"candidate","Cens electoral":"census"}

def read_election(raw):
    d = pd.read_csv(io.BytesIO(raw), dtype={"ine":str,"party":str,"election":str}, encoding="utf-8-sig")
    if set(REQUIRED)-set(d.columns):
        raise ValueError("Falten columnes del format canònic: "+", ".join(sorted(set(REQUIRED)-set(d.columns))))
    if d[["ine","election","party","municipality","source_url"]].isna().any().any():
        raise ValueError("Identificadors absents")
    d["ine"] = d.ine.str.zfill(5)
    if not d.ine.str.fullmatch(r"(08|17|25|43)\d{3}").all():
        raise ValueError("Codis INE no catalans")
    d["party"] = d.party.str.strip()
    if d.party.eq("").any() or d.duplicated(["election","ine","party"]).any():
        raise ValueError("Candidatura absent o duplicada")
    for k in ["votes",*COUNTS]:
        v = pd.to_numeric(d[k],errors="coerce")
        if v.isna().any() or (v<0).any() or (v%1!=0).any():
            raise ValueError("Comptador invàlid: "+k)
        d[k] = v.astype("int64")
    g = d.groupby(["election","ine"])
    if (g[COUNTS].nunique()>1).any().any():
        raise ValueError("Totals municipals contradictoris")
    t = g[COUNTS].first()
    if (t.turnout>t.census).any() or (t.turnout-t["null"]-t.blank != g.votes.sum()).any():
        raise ValueError("Els vots a candidatures no quadren amb els totals")
    return d

def municipal(d, election):
    d = d[d.election.eq(election)]
    t = d.groupby("ine")[COUNTS].first()
    t["valid"] = t.turnout-t["null"]
    t["candidate"] = t.valid-t.blank
    votes = d.pivot(index="ine",columns="party",values="votes")
    votes.columns = ["party:"+x for x in votes.columns]
    return t.join(votes.fillna(0)).reset_index()

def aggregate(m, territory, selected, denominator="valid"):
    if denominator not in DENOMINATORS.values():
        raise ValueError("Denominador desconegut")
    if not selected:
        raise ValueError("Cal seleccionar candidatures")
    m = m.copy()
    m["group_votes"] = m[["party:"+p for p in selected]].sum(axis=1)
    if not set(m.ine)<=set(territory.ine):
        raise ValueError("Codis INE sense correspondència territorial")
    m = territory.merge(m,on="ine",how="left",validate="one_to_one")
    m["available"] = m.census.notna()
    cols = [*COUNTS,"valid","candidate","group_votes",*[c for c in m if c.startswith("party:")]]
    m["score"] = 100*m.group_votes/m[denominator].where(m[denominator]>0)
    g = m.groupby(["county_code","county"],as_index=False)
    c = g[cols].sum(min_count=1).merge(g.agg(observed=("available","sum"),expected=("available","size")),on=["county_code","county"])
    c["score"] = 100*c.group_votes/c[denominator].where(c[denominator]>0)
    c["map_score"] = c.score.where(c.observed.eq(c.expected))
    return m,c
