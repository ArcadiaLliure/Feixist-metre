from pathlib import Path
import pandas as pd
import folium
import streamlit as st
from streamlit_folium import st_folium
from feixistometre.geography import load_territory, load_geography, load_municipal_geography
from feixistometre.map_service import indicator, choropleth
from feixistometre.elections import read_election, municipal, PRESETS, DENOMINATORS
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

@st.cache_data(ttl=86400)
def municipal_geography_data(t):
    return load_municipal_geography(t)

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
    mm,c=indicator(m,territory,selected,DENOMINATORS[den])
    observed=mm[mm.available]
    a,b,z=st.columns(3)
    a.metric("Vots seleccionats",int(observed.group_votes.sum()))
    denom=observed[DENOMINATORS[den]].sum()
    b.metric("Percentatge",f"{100*observed.group_votes.sum()/denom:.2f}%" if denom else "—")
    z.metric("Municipis",f"{len(observed)}/{len(territory)}")
    import re
    level_key = "level_" + name
    selection_key = "county_" + name
    pending = st.session_state.pop("drill_" + name, None)
    if pending is not None:
        st.session_state[level_key] = "Municipis"
        st.session_state[selection_key] = pending
    level = st.radio("Nivell territorial", ["Comarques", "Municipis"], horizontal=True, key=level_key)
    opts = ["Totes"] + c.sort_values("county").county.tolist()
    choice = st.selectbox("Explora la comarca", opts, key=selection_key)
    by_county = c.set_index("county").county_code.to_dict()
    county_code = by_county.get(choice)
    try:
        if level == "Municipis":
            layer_data, upper = choropleth(municipal_geography_data(territory), mm, "municipis", relative, county_code)
        else:
            layer_data, upper = choropleth(geo, c, "comarques", relative)
    except Exception as e:
        st.error(f"Cartografia no disponible: {e}")
        return
    st.caption(f"Blanc = 0%; negre = {upper:.2f}%; blau grisós = dades incompletes. Escala de tot Catalunya per al nivell seleccionat.")
    if level == "Comarques":
        st.caption("Fes clic en una comarca per explorar-ne el mapa municipal.")
    fmap = folium.Map(location=[41.75,1.65], zoom_start=8, tiles="CartoDB positron")
    layer = folium.GeoJson(
        layer_data,
        style_function=lambda f: {"fillColor": f["properties"]["fill"], "fillOpacity": .9, "weight": 1, "color": "#666"},
        highlight_function=lambda f: {"weight": 3},
        tooltip=folium.GeoJsonTooltip(fields=["label", "score", "coverage"], aliases=["Territori", "Indicador", "Cobertura"]),
        popup=folium.GeoJsonPopup(fields=["label", "score", "coverage"]),
    ).add_to(fmap)
    fmap.fit_bounds(layer.get_bounds())
    event = st_folium(fmap, key="map_" + name + "_" + level + "_" + str(county_code if level == "Municipis" else ""), height=550,
                      use_container_width=True, returned_objects=["last_object_clicked_tooltip"])
    clicked = (event or {}).get("last_object_clicked_tooltip")
    if level == "Comarques":
        if not clicked:
            st.session_state.pop("last_" + name, None)
        elif clicked != st.session_state.get("last_" + name):
            st.session_state["last_" + name] = clicked
            match = re.search(r"(\\d{2})\\s*·", str(clicked))
            lookup = c.set_index("county_code").county.to_dict()
            if match and match.group(1) in lookup:
                st.session_state["drill_" + name] = lookup[match.group(1)]
                st.rerun()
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
