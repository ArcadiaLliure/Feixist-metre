from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from feixistometre.geography import load_territory, load_municipal_geography
from feixistometre.map_service import indicator
from feixistometre.elections import read_election, municipal, PRESETS, DENOMINATORS
from feixistometre.import_vilaweb import download
from feixistometre.demography import municipal_birthplaces, SOURCE_URL, SOURCE_YEAR
from feixistometre.story import build_story, story_html
from feixistometre.lab_ui import render_lab

st.set_page_config(page_title="Feixistòmetre", layout="wide")
st.markdown("""
<style>
.block-container {padding-top:2rem;padding-bottom:1rem}
</style>
""", unsafe_allow_html=True)
st.title("Feixistòmetre", anchor=False)
st.caption("Atles electoral i demogràfic de Catalunya · Fes scroll dins del relat per canviar de mapa; + i − per ampliar.")
DATA = Path(__file__).parent / "data/elections"

@st.cache_data(ttl=86400)
def territory_data():
    return load_territory()

@st.cache_data(ttl=86400)
def municipal_geography_data(t):
    return load_municipal_geography(t)

@st.cache_data(ttl=86400)
def demographic_data(t):
    return municipal_birthplaces(t)

try:
    territory = territory_data()
    geo = municipal_geography_data(territory)
except Exception as e:
    st.error(f"Cartografia no disponible: {e}")
    st.stop()

with st.sidebar:
    st.header("Configuració de l'atles")
    st.caption("El cercador del mapa filtra els quatre indicadors sense recarregar la pàgina.")
    st.header("Dades electorals")
    files = sorted(DATA.glob("*.csv"), reverse=True)
    local = st.selectbox("Convocatòria disponible", files, format_func=lambda p:p.stem) if files else None
    uploaded = st.file_uploader("CSV electoral canònic", type="csv")
    raw = uploaded.getvalue() if uploaded else st.session_state.get("downloaded") or (local.read_bytes() if local else None)
    if st.button("Importa el 29N de 2026 (VilaWeb)"):
        bar = st.progress(0, text="Important els municipis…")
        try:
            raw = download(progress=lambda n,t:bar.progress(n/t,text=f"{n}/{t} municipis"))
            st.session_state["downloaded"] = raw
            st.success("Importació validada.")
        except Exception as e:
            st.error(str(e))
    den = st.selectbox("Denominador electoral", list(DENOMINATORS))
    st.caption("Escala dels mapes: de 0 al màxim municipal de cada indicador.")
    if raw:
        st.download_button("Descarrega el CSV electoral", raw, "resultats.csv", "text/csv")

mm = c = d = None
selected = []
election_label = ""
election_source = ""
if raw:
    try:
        data = read_election(raw)
        election = st.sidebar.selectbox("Elecció", sorted(data.election.unique(), reverse=True))
        d = data[data.election.eq(election)]
        parties = sorted(d.party.unique())
        selected = st.sidebar.multiselect("Candidatures de l'indicador", parties,
                    default=[p for p in PRESETS["Feixistòmetre"] if p in parties])
        missing = set(PRESETS["Feixistòmetre"]) - set(parties)
        if missing:
            st.sidebar.warning("Sigles no presents: " + ", ".join(sorted(missing)))
        if selected:
            mm, c = indicator(municipal(data, election), territory, selected, DENOMINATORS[den])
            election_source = str(d.source_url.iloc[0])
            election_label = str(election) + " · " + election_source.split("/")[2] if "://" in election_source else str(election)
            missing_names = mm.loc[~mm.available, "municipality"].tolist()
            if missing_names:
                st.sidebar.warning("Sense dades electorals: " + ", ".join(missing_names))
        else:
            st.sidebar.info("Selecciona les candidatures per calcular l'indicador.")
    except Exception as e:
        st.sidebar.error(f"Dades electorals no disponibles: {e}")
else:
    st.sidebar.info("Encara no hi ha dades electorals.")

population = None
try:
    population, unmatched = demographic_data(territory)
    missing_names = population.loc[~population.available,"municipality"].tolist()
    if missing_names or unmatched:
        st.sidebar.warning("Correspondències demogràfiques pendents: " + ", ".join(missing_names + unmatched))
except Exception as e:
    st.sidebar.error(f"Dades demogràfiques no disponibles: {e}")

atlas_tab, lab_tab = st.tabs(["Atles", "Laboratori d'hipòtesis"])
with atlas_tab:
    try:
        payload = build_story(geo, territory, mm, population, DENOMINATORS[den],
                              selected=selected, election_label=election_label)
        components.html(story_html(payload), height=780, scrolling=False)
    except Exception as e:
        st.error(f"No s'ha pogut generar el relat cartogràfic: {e}")

    with st.expander("Taules i exportacions de tot Catalunya"):
        if mm is not None:
            view = mm
            st.dataframe(view.sort_values("score", ascending=False), hide_index=True)
            st.download_button("Exporta municipis", view.to_csv(index=False).encode("utf-8-sig"), "municipis.csv")
            st.download_button("Exporta comarques", c.to_csv(index=False).encode("utf-8-sig"), "comarques.csv")
        if d is not None:
            st.dataframe(d, hide_index=True)
            st.download_button("Exporta totes les candidatures", d.to_csv(index=False).encode("utf-8-sig"), "candidatures.csv")
        if population is not None:
            view = population
            st.dataframe(view, hide_index=True)
            st.download_button("Exporta dades demogràfiques", view.assign(year=SOURCE_YEAR, source_url=SOURCE_URL).to_csv(index=False).encode("utf-8-sig"), "demografia_2025.csv")

with lab_tab:
    try:
        render_lab(mm, population, geo, DENOMINATORS[den], selected, election_label, election_source=election_source)
    except Exception as e:
        st.error(f"No s'ha pogut calcular el laboratori: {e}")

st.caption("Indicadors electorals agregats i lloc de naixement; no classifiquen persones per ideologia, nacionalitat o identitat lingüística. Cartografia: ICGC / Generalitat de Catalunya; mapa base OpenStreetMap.")
