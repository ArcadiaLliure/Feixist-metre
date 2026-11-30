from pathlib import Path
import streamlit as st
from streamlit_folium import st_folium
from feixistometre.geography import load_territory, load_municipal_geography
from feixistometre.map_service import indicator, choropleth
from feixistometre.elections import read_election, municipal, PRESETS, DENOMINATORS
from feixistometre.import_vilaweb import download
from feixistometre.map_ui import municipal_map, electoral_popup
from feixistometre.demography import municipal_birthplaces, birthplace_indicator, INDICATORS, SOURCE_URL, SOURCE_YEAR

st.set_page_config(page_title="Feixistòmetre",layout="wide")
st.title("Feixistòmetre")
st.caption("Atles electoral i demogràfic de Catalunya · 947 municipis")
st.markdown("[Feixistòmetre](#feixistometre) · [Espanyòmetre](#espanyometre) · [Catalanòmetre](#catalanometre) · [Estranjòmetre](#estranjometre)")
st.caption("Desplaça't cap avall per explorar els quatre mapes. Fes servir els controls + i − per ampliar-los.")
st.markdown("""
<style>
@supports (animation-timeline: view()) {
  @keyframes map-heading-reveal {
    from { opacity: .6; transform: translateY(10px); }
    to { opacity: 1; transform: translateY(0); }
  }
  @media (prefers-reduced-motion: no-preference) {
    [data-testid="stHeading"] { animation: map-heading-reveal linear both;
      animation-timeline: view(); animation-range: entry 0% entry 100%; }
  }
}
</style>
""", unsafe_allow_html=True)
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


def render_electoral_map(name, parties, m, den, relative):
    selected=st.multiselect("Candidatures de l’indicador",parties,default=[p for p in PRESETS[name] if p in parties],key=name)
    missing=set(PRESETS[name])-set(parties)
    if missing:
        st.warning("Sigles predefinides no presents: "+", ".join(sorted(missing)))
    if not selected:
        st.info("Selecciona les candidatures que vols incloure.")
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
    lookup = mm.set_index("ine").to_dict("index")
    for feature in layer_data["features"]:
        props = feature["properties"]
        props["popup_html"] = electoral_popup(lookup[props["ine"]], props["score"])
        props.pop("coverage", None)
    fmap = municipal_map(layer_data, "Resultats electorals", electoral=True)
    st_folium(fmap, key="municipal_map_" + name + "_" + str(county_code), height=650,
              use_container_width=True, returned_objects=[])

    with st.expander("Taules i exportació electoral"):
        st.dataframe(c.sort_values("score",ascending=False),hide_index=True,use_container_width=True)
        view=mm if choice=="Totes" else mm[mm.county.eq(choice)]
        st.dataframe(view.sort_values("score",ascending=False),hide_index=True,use_container_width=True)
        st.download_button("Exporta comarques",c.to_csv(index=False).encode("utf-8-sig"),"comarques.csv",key="c_"+name)
        st.download_button("Exporta municipis",view.to_csv(index=False).encode("utf-8-sig"),"municipis.csv",key="m_"+name)


def render_election():
    if raw is None:
        st.info("Encara no hi ha dades electorals. Importa els resultats o carrega un CSV.")
        return
    try:
        data = read_election(raw)
        election = st.sidebar.selectbox("Elecció", sorted(data.election.unique(), reverse=True))
        d = data[data.election.eq(election)]
        parties = sorted(d.party.unique())
        m = municipal(data, election)
        st.caption(f"Font electoral: {d.source_url.iloc[0]}")
        missing = territory.loc[~territory.ine.isin(d.ine), "municipality"].tolist()
        if missing:
            st.warning("Sense dades electorals: " + ", ".join(missing))
        render_electoral_map("Feixistòmetre", parties, m, den, relative)
        with st.expander("Resultats de totes les candidatures"):
            st.dataframe(d, hide_index=True, use_container_width=True)
            st.download_button("Exporta totes les candidatures", d.to_csv(index=False).encode("utf-8-sig"), "candidatures.csv")
    except Exception as e:
        st.error(f"Dades electorals no disponibles: {e}")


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
        fmap = municipal_map(layer_data, label)
        st.caption("Escala fixa: blanc = 0%; negre = 100%; blau grisós = sense dades.")
        st_folium(fmap, key="demo_map_" + name + "_" + str(county_code), height=650,
                  use_container_width=True, returned_objects=[])
    except Exception as e:
        st.error(f"Cartografia no disponible: {e}")
    with st.expander("Taula i exportació demogràfica"):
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

st.header("Feixistòmetre", anchor="feixistometre")
render_election()
for name, anchor in [
    ("Espanyòmetre", "espanyometre"),
    ("Catalanòmetre", "catalanometre"),
    ("Estranjòmetre", "estranjometre"),
]:
    st.divider()
    st.header(name, anchor=anchor)
    render_demography(name)
st.caption("Indicadors electorals agregats i lloc de naixement; no classifiquen persones per ideologia, nacionalitat o identitat lingüística. Cartografia: ICGC / Generalitat de Catalunya; mapa base OpenStreetMap.")
