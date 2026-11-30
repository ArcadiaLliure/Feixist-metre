"""Importa les taules públiques del 29N de VilaWeb amb memòria cau."""
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
import pandas as pd
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from .import_rtve import key, integer, ELECTION, OUTPUT
from .geography import load_territory
from .elections import REQUIRED, read_election

INDEX = "https://www.vilaweb.cat/noticies/resultats-eleccions-espanyoles-2026-municipi/"
CACHE = OUTPUT.parent / ".vilaweb-cache"
# Excepció temporal autoritzada: escrutini pendent, mai vots zero ficticis.
PENDING_INE = "25909"
ALIASES = {"VOX":"VOX", "FRONT OBRER":"FO", "FRENTE OBRERO":"FO"}

# VilaWeb's shared "cabanes" slug points to Cabanes (Castelló), not Girona.
# Verified provisional 29N results for INE 17030 from RTVE (100% escrutado).
CABANES_SOURCE = "https://resultados-elecciones.rtve.es/generales/2026/congreso/catalunya/girona/cabanes/"
def cabanes_girona():
    votes = {"JUNTS":121, "VOX":111, "PSOE":102, "ERC":88, "PP":60,
             "FRONT AMPLI":12, "ALHORA":7, "PACMA":4, "FO":3, "PCTC":0}
    return [dict(ine="17030", municipality="Cabanes", election="2026-11-29-congres",
                 party=party, votes=count, census=657, turnout=518, blank=3,
                 null=7, source_url=CABANES_SOURCE) for party,count in votes.items()]

# Denominacions històriques de VilaWeb, verificades al seu índex del 29N.
MUNICIPAL_ALIASES = {
    "08023": "Bigues i Riells",
    "25025": "Alt Aran",
    "25057": "Les Bordes",
    "25243": "Viella",
    "43105": "Les Piles",
}

def get(session, url):
    time.sleep(0.5)
    r = session.get(url, timeout=(10, 45))
    r.raise_for_status()
    return BeautifulSoup(r.content, "html.parser")

def discover(page):
    found = {}
    for a in page.select("a[href]"):
        url = urlparse(urljoin(INDEX, a["href"]))
        m = re.fullmatch(r"/eleccions-espanyoles-2026-resultats/([^/]+)/?", url.path)
        if url.netloc == "www.vilaweb.cat" and m:
            found.setdefault(key(a.get_text(" ", strip=True)), set()).add(m[1])
    return found

def extract(page, ine, name, url):
    title = page.find("h1")
    allowed_titles = {key("Resultats a "+name)}
    if ine in MUNICIPAL_ALIASES:
        allowed_titles.add(key("Resultats a "+MUNICIPAL_ALIASES[ine]))
    if not title or key(title.get_text(" ",strip=True)) not in allowed_titles:
        raise ValueError("Identitat municipal no confirmada: "+name)
    text = page.get_text(" ",strip=True)
    if not re.search(r"29.N\s+2026", text, re.I) or not re.search(r"Escrutat\s+100(?:[,.]0+)?\s*%",text,re.I):
        raise ValueError("Convocatòria o escrutini no confirmat: "+name)
    def total(label):
        m = re.search(r"\b"+label+r"\s+([\d.]+)",text,re.I)
        if not m: raise ValueError("Comptador absent: "+label)
        return integer(m[1])
    census, turnout = total("Cens"), total("Votants")
    table = None
    for t in page.find_all("table"):
        header = " ".join(h.get_text(" ",strip=True).lower() for h in t.find_all("th"))
        if "candidatura" in header and "vots" in header:
            table = t
            break
    if table is None: raise ValueError("Taula de candidatures absent")
    votes, totals = {}, {}
    for tr in table.find_all("tr"):
        cells = [c.get_text(" ",strip=True) for c in tr.find_all(["th","td"],recursive=False)]
        if len(cells)<3 or not re.fullmatch(r"[\d.]+",cells[1]): continue
        name_raw = re.sub(r"\s+[\d.]+\s+vots?$","",cells[0],flags=re.I).strip()
        label = name_raw.upper()
        count = integer(cells[1])
        if label == "VOTS EN BLANC": totals["blank"] = count
        elif label == "VOTS NULS": totals["null"] = count
        else:
            label = ALIASES.get(label,label)
            if label in votes: raise ValueError("Candidatura repetida: "+label)
            votes[label] = count
    if set(totals)!={"blank","null"} or not votes or sum(votes.values())+sum(totals.values()) != turnout or turnout>census:
        raise ValueError("Recompte inconsistent: "+name)
    return [dict(ine=ine,municipality=name,election=ELECTION,party=p,votes=v,census=census,turnout=turnout,source_url=url,**totals) for p,v in votes.items()]

def download(territory=None, progress=None):
    territory = load_territory() if territory is None else territory
    CACHE.mkdir(parents=True,exist_ok=True)
    rows, errors = [], []
    with requests.Session() as s:
        s.headers["User-Agent"]="Feixistometre/0.2 (public electoral data)"
        s.mount("https://",HTTPAdapter(max_retries=Retry(total=2,backoff_factor=2,status_forcelist=[429,500,502,503,504],respect_retry_after_header=True)))
        index=discover(get(s,INDEX))
        for m in territory.itertuples(index=False):
            try:
                path=CACHE/(m.ine+".json")
                if m.ine == "17030" and ELECTION == "2026-11-29-congres":
                    # Do not reuse the incorrect cached response or ambiguous VilaWeb slug.
                    chunk = cabanes_girona()
                elif path.exists():
                    chunk=json.loads(path.read_text(encoding="utf8"))
                    d=read_election(pd.DataFrame(chunk,columns=REQUIRED).to_csv(index=False).encode("utf-8-sig"))
                    if set(d.ine)!={m.ine} or set(d.election)!={ELECTION}: raise ValueError("Memòria cau incorrecta")
                else:
                    slugs=index.get(key(MUNICIPAL_ALIASES.get(m.ine,m.municipality)),set())
                    if len(slugs)!=1: raise ValueError("Enllaç absent o ambigu")
                    url="https://eleccions.vilaweb.cat/202629N/index.php?slug="+next(iter(slugs))
                    chunk=extract(get(s,url),m.ine,m.municipality,url)
                    tmp=path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(chunk,ensure_ascii=False),encoding="utf8")
                    tmp.replace(path)
                rows.extend(chunk)
            except (ValueError,requests.RequestException) as e:
                if (m.ine == PENDING_INE and isinstance(e, ValueError)
                        and str(e) == "Convocatòria o escrutini no confirmat: "+m.municipality):
                    print(f"Pendent d'escrutini: {m.ine} {m.municipality}", flush=True)
                else:
                    errors.append(f"{m.ine} {m.municipality}: {e}")
            done=len({r["ine"] for r in rows})
            if progress: progress(done,len(territory))
    if errors: raise ValueError(f"Importació parcial: {len(errors)} errors. "+" | ".join(errors[:30]))
    raw=pd.DataFrame(rows,columns=REQUIRED).to_csv(index=False).encode("utf-8-sig")
    checked=read_election(raw)
    expected, observed = set(territory.ine), set(checked.ine)
    if len(territory)!=947 or len(expected)!=947 or observed-expected or expected-observed not in (set(), {PENDING_INE}):
        raise ValueError("Cobertura incompleta")
    print(f"Cobertura validada: {len(observed)}/{len(expected)} municipis", flush=True)
    return raw

if __name__=="__main__":
    raw=download(progress=lambda n,t: print(f"{n}/{t} municipis validats",flush=True))
    tmp=OUTPUT.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(OUTPUT)
    print(OUTPUT)
