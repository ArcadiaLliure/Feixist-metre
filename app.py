from pathlib import Path
import pandas as pd
import folium
import streamlit as st
from streamlit_folium import st_folium
from feixistometre.geography import load_territory, load_municipal_geography
from feixistometre.map_service import indicator, choropleth
from feixistometre.elections import read_election, municipal, PRESETS, DENOMINATORS
from feixistometre.import_vilaweb import download
from feixistometre.demography import municipal_birthplaces, birthplace_indicator, INDICATORS, SOURCE_URL, SOURCE_YEAR

st.set_page_config(page_title="Feixistòmetre",layout="wide")
st.title("Feixistòmetre")
st.caption("Atles electoral de Catalunya · 947 municipis · 43 unitats comarcals")
DATA=Path(__file__).parent/"data/elections"

@st.cache_data(ttl=86400)
def territory_data():
    return load_territory()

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
    geo=municipal_geography_data(territory)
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
    st.warning(f"Cobertura parcial: {len(territory)-len(missing_municipalities)}/{len(territory)} municipis. Sense dades: " + ", ".join(missing_municipalities) + ". Els totals i percentatges es calculen només sobre els municipis disponibles; els municipis sense dades es mostren en blau grisós.")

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
    # Municipal polygons are always the primary map, with no county-map fallback.
    opts = ["Totes"] + c.sort_values("county").county.tolist()
    choice = st.selectbox("Filtra els municipis per comarca (opcional)", opts, key="municipal_filter_" + name)
    county_code = c.set_index("county").county_code.to_dict().get(choice)
    try:
        layer_data, upper = choropleth(geo, mm, "municipis", relative, county_code)
    except Exception as e:
        st.error(f"Cartografia municipal no disponible: {e}")
        return
    st.caption(f"Blanc = 0%; negre = {upper:.2f}%; blau grisós = sense dades. Escala municipal de tot Catalunya.")
    st.caption("Passa el cursor o toca un municipi per veure'n els límits i l'indicador.")
    fmap = folium.Map(location=[41.75, 1.65], zoom_start=8, tiles="CartoDB positron")
    layer = folium.GeoJson(
        layer_data,
        name="Municipis de Catalunya",
        style_function=lambda f: {"fillColor": f["properties"]["fill"], "fillOpacity": .78, "weight": .65, "color": "#555b65"},
        highlight_function=lambda f: {"weight": 3.5, "color": "#00a6d6", "fillOpacity": .88},
        popup_keep_highlighted=True,
        tooltip=folium.GeoJsonTooltip(fields=["label", "score", "coverage"], aliases=["Municipi", "Indicador", "Cobertura"]),
        popup=folium.GeoJsonPopup(fields=["label", "score", "coverage"], aliases=["Municipi", "Indicador", "Cobertura"]),
    ).add_to(fmap)
    fmap.fit_bounds(layer.get_bounds())
    # Keep click/hover interactions in Leaflet without a Streamlit rerun.
    st_folium(fmap, key="municipal_map_" + name + "_" + str(county_code), height=650,
              use_container_width=True, returned_objects=[])
    st.dataframe(c.sort_values("score",ascending=False),hide_index=True,use_container_width=True)
    view=mm if choice=="Totes" else mm[mm.county.eq(choice)]
    st.dataframe(view.sort_values("score",ascending=False),hide_index=True,use_container_width=True)
    st.download_button("Exporta comarques",c.to_csv(index=False).encode("utf-8-sig"),"comarques.csv",key="c_"+name)
    st.download_button("Exporta municipis",view.to_csv(index=False).encode("utf-8-sig"),"municipis.csv",key="m_"+name)

@st.cache_data(ttl=86400)
def demographic_data(t):
    return municipal_birthplaces(t)

def render_demography(name):
    column, label = INDICATORS[name]
    st.subheader(label)
    st.caption(f"Cens anual de població, {SOURCE_YEAR} · [Idescat]({SOURCE_URL}) · Lloc de naixement, no nacionalitat ni identitat lingüística.")
    try:
        population, unmatched = demographic_data(territory)
        scores = birthplace_indicator(population, name)
    except Exception as e:
        st.error(f"Dades demogràfiques no disponibles: {e}")
        return
    observed = scores[scores.available]
    if len(observed) != len(territory):
        st.warning(f"Cobertura parcial: {len(observed)}/{len(territory)} municipis. Els municipis sense dades no es classifiquen ni s'estimen.")
    if unmatched:
        st.warning("Noms de la font sense correspondència exacta: " + ", ".join(unmatched))
    a, b, z = st.columns(3)
    a.metric("Persones (municipis disponibles)", f"{int(observed[column].sum()):,}".replace(",", "."))
    total = observed.population.sum()
    b.metric("Percentatge ponderat", f"{100 * observed[column].sum() / total:.2f}%" if total else "—")
    z.metric("Municipis amb dades", f"{len(observed)}/{len(territory)}")
    st.caption("Els recomptes originals poden estar arrodonits independentment. El denominador és la població total publicada, no el cens electoral.")
    counties = territory[["county", "county_code"]].drop_duplicates().sort_values("county")
    choice = st.selectbox("Filtra per comarca (opcional)", ["Totes"] + counties.county.tolist(), key="demo_filter_" + name)
    county_code = counties.set_index("county").county_code.to_dict().get(choice)
    try:
        layer_data, _ = choropleth(geo, scores, "municipis", False, county_code)
        lookup = scores.set_index("ine")
        for f in layer_data["features"]:
            p = f["properties"]
            row = lookup.loc[p["ine"]]
            p["count"] = int(row[column]) if row.available else "Sense dades"
            p["population"] = int(row.population) if row.available else "Sense dades"
        fmap = folium.Map(location=[41.75, 1.65], zoom_start=8, tiles="CartoDB positron")
        layer = folium.GeoJson(
            layer_data, name=label,
            style_function=lambda f: {"fillColor": f["properties"]["fill"], "fillOpacity": .78, "weight": .65, "color": "#555b65"},
            highlight_function=lambda f: {"weight": 3.5, "color": "#00a6d6", "fillOpacity": .88},
            popup_keep_highlighted=True,
            tooltip=folium.GeoJsonTooltip(fields=["label", "score"], aliases=["Municipi", label]),
            popup=folium.GeoJsonPopup(fields=["label", "count", "population", "score"], aliases=["Municipi", label, "Població total", "Percentatge"]),
        ).add_to(fmap)
        fmap.fit_bounds(layer.get_bounds())
        st.caption("Escala fixa: blanc = 0%; negre = 100%; blau grisós = sense dades.")
        st_folium(fmap, key="demo_map_" + name + "_" + str(county_code), height=650,
                  use_container_width=True, returned_objects=[])
    except Exception as e:
        st.error(f"Cartografia no disponible: {e}")
    view = scores if choice == "Totes" else scores[scores.county.eq(choice)]
    cols = ["ine", "municipality", "population", "born_catalonia", "born_rest_spain", "born_abroad",
            "pct_born_catalonia", "pct_born_rest_spain", "pct_born_abroad"]
    table = view[cols].rename(columns={"ine":"Codi INE", "municipality":"Municipi",
        "population":"Població total", "born_catalonia":"Nascuts a Catalunya",
        "born_rest_spain":"Nascuts a la resta d'Espanya", "born_abroad":"Nascuts a l'estranger",
        "pct_born_catalonia":"% Catalunya", "pct_born_rest_spain":"% Resta d'Espanya",
        "pct_born_abroad":"% Estranger"})
    st.dataframe(table, hide_index=True, use_container_width=True)
    st.download_button("Exporta dades demogràfiques", view[cols].assign(year=SOURCE_YEAR, source_url=SOURCE_URL).to_csv(index=False).encode("utf-8-sig"), "demografia_2025.csv", key="demo_download_" + name)

tabs=st.tabs(["Feixistòmetre","Catalanòmetre","Espanyòmetre","Estrangeròmetre","Resultats complets"])
with tabs[0]:
    render("Feixistòmetre")
with tabs[1]:
    render_demography("Catalanòmetre")
with tabs[2]:
    render_demography("Espanyòmetre")
with tabs[3]:
    render_demography("Estrangeròmetre")
with tabs[4]:
    st.dataframe(d,hide_index=True,use_container_width=True)
    st.download_button("Exporta totes les candidatures",d.to_csv(index=False).encode("utf-8-sig"),"candidatures.csv")
st.caption("Agrupacions editorials configurables; no són classificacions de persones. Cartografia: ICGC / Generalitat de Catalunya.")
