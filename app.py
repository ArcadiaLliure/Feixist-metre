from pathlib import Path
import pandas as pd
import folium
import streamlit as st
from streamlit_folium import st_folium
from feixistometre.geography import load_territory, load_geography
from feixistometre.elections import read_election, municipal, aggregate, PRESETS, DENOMINATORS
from feixistometre.import_vilaweb import download

st.set_page_config(page_title="Feixistòmetre",layout="wide")
st.title("Feixistòmetre")
st.caption("Atles electoral de Catalunya · 947 municipis · 43 unitats comarcals")
DATA=Path(__file__).parent/"data/elections"

@st.cache_data(ttl=86400)
def territory_data():
    return load_territory()

@st.cache_data(ttl=86400)
def geography_data(t):
    return load_geography(t)

with st.sidebar:
    st.header("Dades electorals")
    files=sorted(DATA.glob("*.csv"),reverse=True)
    local=st.selectbox("Convocatòria disponible",files,format_func=lambda p:p.stem) if files else None
    uploaded=st.file_uploader("CSV electoral canònic",type="csv")
    raw=uploaded.getvalue() if uploaded else st.session_state.get("downloaded") or (local.read_bytes() if local else None)
    if st.button("Importa el 29N de 2026 (VilaWeb)"):
        bar=st.progress(0,text="Important els municipis…")
        try:
            raw=download(progress=lambda n,t:bar.progress(n/t,text=f"{n}/{t} municipis"))
            st.session_state["downloaded"]=raw
            st.success("Importació validada; consulta la cobertura de les dades.")
        except Exception as e:
            st.error(str(e))
    if raw:
        st.download_button("Descarrega el CSV electoral",raw,"resultats.csv","text/csv")
    den=st.selectbox("Denominador",list(DENOMINATORS))
    relative=st.radio("Escala",["Relativa","Absoluta"])=="Relativa"

try:
    territory=territory_data()
    geo=geography_data(territory)
except Exception as e:
    st.error(f"Cartografia no disponible: {e}")
    st.stop()

if raw is None:
    st.info("Encara no hi ha dades incorporades. Importa els resultats provisionals del 29N o carrega un CSV.")
    st.stop()
try:
    data=read_election(raw)
except Exception as e:
    st.error(str(e))
    st.stop()
election=st.sidebar.selectbox("Elecció",sorted(data.election.unique(),reverse=True))
d=data[data.election.eq(election)]
parties=sorted(d.party.unique())
m=municipal(data,election)
st.caption(f"Font electoral: {d.source_url.iloc[0].split('/')[2] if '://' in d.source_url.iloc[0] else d.source_url.iloc[0]}. Resultats provisionals del 29N.")
missing_municipalities = territory.loc[~territory.ine.isin(d.ine), "municipality"].tolist()
if missing_municipalities:
    st.warning(f"Cobertura parcial: {len(territory)-len(missing_municipalities)}/{len(territory)} municipis. Sense dades: " + ", ".join(missing_municipalities) + ". Els totals i percentatges es calculen només sobre els municipis disponibles; les comarques incompletes no es pinten.")

def render(name):
    selected=st.multiselect("Candidatures de l’indicador",parties,default=[p for p in PRESETS[name] if p in parties],key=name)
    missing=set(PRESETS[name])-set(parties)
    if missing:
        st.warning("Sigles predefinides no presents: "+", ".join(sorted(missing)))
    if not selected:
        st.info("Selecciona les candidatures que vols incloure. No s'ha fixat cap criteri per defecte al Catalanòmetre.")
        return
    mm,c=aggregate(m,territory,selected,DENOMINATORS[den])
    observed=mm[mm.available]
    a,b,z=st.columns(3)
    a.metric("Vots seleccionats",int(observed.group_votes.sum()))
    denom=observed[DENOMINATORS[den]].sum()
    b.metric("Percentatge",f"{100*observed.group_votes.sum()/denom:.2f}%" if denom else "—")
    z.metric("Municipis",f"{len(observed)}/{len(territory)}")
    maximum=c.map_score.max()
    upper=float(maximum) if relative and pd.notna(maximum) and maximum>0 else 100.
    lookup=c.set_index("county_code").to_dict("index")
    features=[]
    for f in geo["features"]:
        p=f["properties"].copy()
        row=lookup[p["county_code"]]
        score=row["map_score"]
        v=round(255*(1-min(1,max(0,float(score)/upper)))) if pd.notna(score) else None
        p["fill"]=f"#{v:02x}{v:02x}{v:02x}" if v is not None else "#a8b9c8"
        p["score"]=f"{score:.2f}%" if pd.notna(score) else "Sense cobertura completa"
        p["coverage"]=f"{row['observed']}/{row['expected']}"
        p["label"]=p["county_code"]+" · "+p["county"]
        features.append({"type":"Feature","properties":p,"geometry":f["geometry"]})
    st.caption(f"Blanc = 0%; negre = {upper:.2f}%; blau grisós = dades incompletes.")
    fmap=folium.Map(location=[41.75,1.65],zoom_start=8,tiles="CartoDB positron")
    layer=folium.GeoJson({"type":"FeatureCollection","features":features},style_function=lambda f:{"fillColor":f["properties"]["fill"],"fillOpacity":.9,"weight":1,"color":"#666"},highlight_function=lambda f:{"weight":3},tooltip=folium.GeoJsonTooltip(fields=["label","score","coverage"],aliases=["Comarca","Indicador","Municipis"]),popup=folium.GeoJsonPopup(fields=["label","score","coverage"])).add_to(fmap)
    fmap.fit_bounds(layer.get_bounds())
    event=st_folium(fmap,key="map_"+name,height=550,use_container_width=True,returned_objects=["last_object_clicked_tooltip"])
    import re
    opts=["Totes"]+c.sort_values("county").county.tolist()
    selection_key="county_"+name
    clicked=(event or {}).get("last_object_clicked_tooltip")
    if clicked and clicked!=st.session_state.get("last_"+name):
        match=re.search(r"(\d{2})\s*·",str(clicked))
        if match and match.group(1) in lookup:
            st.session_state[selection_key]=lookup[match.group(1)]["county"]
        st.session_state["last_"+name]=clicked
    choice=st.selectbox("Explora la comarca",opts,key=selection_key)
    st.dataframe(c.sort_values("score",ascending=False),hide_index=True,use_container_width=True)
    view=mm if choice=="Totes" else mm[mm.county.eq(choice)]
    st.dataframe(view.sort_values("score",ascending=False),hide_index=True,use_container_width=True)
    st.download_button("Exporta comarques",c.to_csv(index=False).encode("utf-8-sig"),"comarques.csv",key="c_"+name)
    st.download_button("Exporta municipis",view.to_csv(index=False).encode("utf-8-sig"),"municipis.csv",key="m_"+name)

tabs=st.tabs(["Feixistòmetre","Catalanòmetre","Resultats complets"])
with tabs[0]:
    render("Feixistòmetre")
with tabs[1]:
    render("Catalanòmetre")
with tabs[2]:
    st.dataframe(d,hide_index=True,use_container_width=True)
    st.download_button("Exporta totes les candidatures",d.to_csv(index=False).encode("utf-8-sig"),"candidatures.csv")
st.caption("Agrupacions editorials configurables; no són classificacions de persones. Cartografia: ICGC / Generalitat de Catalunya.")
