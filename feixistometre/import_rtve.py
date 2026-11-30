"""Importació de taules públiques RTVE. No accedeix a APIs privades."""
import re
import time
import unicodedata
from pathlib import Path
from urllib.parse import urljoin, urlparse
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
from .geography import load_territory
from .elections import read_election, REQUIRED

BASE = "https://resultados-elecciones.rtve.es/generales/2026/congreso/catalunya/"
PROVINCES = {"08":"barcelona","17":"girona","25":"lleida","43":"tarragona"}
ELECTION = "2026-11-29-congres"
OUTPUT = Path(__file__).resolve().parents[1]/"data/elections/catalunya_2026.csv"

def key(text):
    s = "".join(c for c in unicodedata.normalize("NFKD",str(text).casefold()) if not unicodedata.combining(c))
    s = s.replace("(municipio)","")
    return " ".join(sorted(re.findall(r"[a-z0-9]+",s)))

def integer(s):
    s = re.sub(r"[.\s\u00a0\u202f]","",s)
    if not s.isdigit():
        raise ValueError("Valor no enter: "+s)
    return int(s)

def soup(session,url):
    time.sleep(0.6)
    r = session.get(url,timeout=(10,30))
    r.raise_for_status()
    return BeautifulSoup(r.content,"html.parser")

def links(page, province):
    prefix = urlparse(BASE+province+"/").path
    out = {}
    for a in page.select("a[href]"):
        url = urljoin(BASE+province+"/",a["href"])
        u = urlparse(url)
        suffix = u.path.removeprefix(prefix).strip("/")
        if u.netloc==urlparse(BASE).netloc and u.path.startswith(prefix) and suffix and "/" not in suffix:
            name = key(a.get_text(" ",strip=True))
            if name:
                out.setdefault(name,set()).add(u._replace(query="",fragment="").geturl())
    return out

def extract(page, ine, name, url):
    text = page.get_text(" ",strip=True)
    if not re.search(r"100(?:[,.]0+)?\s*%\s*escrutado",text,re.I):
        raise ValueError("Escrutini no complet: "+name)
    # Les pàgines mostren la taula de 2026 primer, seguida de l'històric.
    table = None
    for t in page.find_all("table"):
        headers = key(" ".join(x.get_text(" ",strip=True) for x in t.find_all("th")))
        if "partidos" in headers and "votos" in headers and "porcentaje" in headers:
            table = t
            break
    if table is None:
        raise ValueError("Taula de candidatures no identificada: "+name)
    totals = {}
    wanted = {"votos totales":"turnout","abstenciones":"abstention","votos en blanco":"blank","votos nulos":"null"}
    for tr in page.find_all("tr"):
        cells = [c.get_text(" ",strip=True) for c in tr.find_all(["th","td"],recursive=False)]
        if len(cells)>=2 and cells[0].casefold() in wanted:
            field = wanted[cells[0].casefold()]
            totals.setdefault(field,integer(cells[1]))
    if set(totals)!=set(wanted.values()):
        raise ValueError("Fitxa de participació no identificada: "+name)
    votes = {}
    for tr in table.find_all("tr"):
        cells = [c.get_text(" ",strip=True) for c in tr.find_all("td",recursive=False)]
        if len(cells)<3 or "%" not in cells[2]:
            continue
        label = cells[0].strip()
        if label in votes:
            raise ValueError("Candidatura duplicada: "+label)
        votes[label] = integer(cells[1])
    if not votes or sum(votes.values()) != totals["turnout"]-totals["blank"]-totals["null"]:
        raise ValueError("Taula incompleta o inconsistent: "+name)
    return [dict(ine=ine,municipality=name,election=ELECTION,party=p,votes=v,census=totals["turnout"]+totals["abstention"],turnout=totals["turnout"],blank=totals["blank"],null=totals["null"],source_url=url) for p,v in votes.items()]

def download(territory=None, progress=None):
    territory = load_territory() if territory is None else territory
    rows = []
    errors = []
    with requests.Session() as s:
        s.headers["User-Agent"] = "Feixistometre/0.2 (public election data; research)"
        s.mount("https://",HTTPAdapter(max_retries=Retry(total=3,backoff_factor=2,status_forcelist=[429,500,502,503,504],respect_retry_after_header=True)))
        completed = 0
        for code,province in PROVINCES.items():
            index = links(soup(s,BASE+province+"/"),province)
            for m in territory[territory.ine.str.startswith(code)].itertuples(index=False):
                try:
                    candidates = index.get(key(m.municipality),set())
                    if len(candidates)!=1:
                        raise ValueError("Enllaç municipal absent o ambigu")
                    url = next(iter(candidates))
                    rows.extend(extract(soup(s,url),m.ine,m.municipality,url))
                except (ValueError,requests.RequestException) as e:
                    errors.append(f"{m.ine} {m.municipality}: {e}")
                completed += 1
                if progress:
                    progress(completed,len(territory))
    if errors:
        raise ValueError("Importació no completada; no es desarà cap fitxer parcial. "+" | ".join(errors[:20])+f" ({len(errors)} errors)")
    raw = pd.DataFrame(rows,columns=REQUIRED).to_csv(index=False).encode("utf-8-sig")
    checked = read_election(raw)
    if set(checked.ine)!=set(territory.ine) or len(territory)!=947:
        raise ValueError("Cobertura incompleta")
    return raw

if __name__=="__main__":
    raw = download(progress=lambda n,t: print(f"{n}/{t}",flush=True) if n%25==0 or n==t else None)
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    tmp = OUTPUT.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(OUTPUT)
    print(OUTPUT)
