"""Streamlit presentation of the municipal hypotheses laboratory."""
import altair as alt
import folium
import streamlit as st
from streamlit_folium import st_folium
from .hypotheses import (PREDICTORS, analysis_frame, global_correlations, regression,
                         local_correlations, correlation_geojson)

@st.cache_data(show_spinner=False)
def cached_local(frame, geography, k, weighted):
    return local_correlations(frame, geography, k, weighted)

def correlation_map(geo, local, column):
    fmap=folium.Map(location=[41.75,1.65],zoom_start=8,tiles="OpenStreetMap",
                    scroll_wheel_zoom=True)
    layer=folium.GeoJson(
        correlation_geojson(geo,local,column),
        style_function=lambda f: {"fillColor":f["properties"]["fill"],"fillOpacity":.88,
                                  "color":"#666","weight":.45},
        highlight_function=lambda f: {"weight":2.5,"color":"#00a6d6","fillOpacity":.95},
        tooltip=folium.GeoJsonTooltip(fields=["municipality","county","r","n","radius"],
                    aliases=["Municipi","Comarca","Correlació local r","Municipis de la finestra","Radi màxim"]),
        popup=folium.GeoJsonPopup(fields=["municipality","r","n","radius"],
                    aliases=["Municipi de referència","Correlació local r","Municipis de la finestra","Radi màxim"])
    ).add_to(fmap)
    fmap.fit_bounds(layer.get_bounds())
    return fmap

def legend():
    st.markdown("""
<div style="height:12px;border-radius:4px;background:linear-gradient(to right,#2166ac,#f7f7f7,#b2182b);border:1px solid #bcbcbc"></div>
<div style="display:flex;justify-content:space-between;font-size:12px"><span>−1 · Negativa</span><span>0 · Nul·la</span><span>+1 · Positiva</span></div>
""",unsafe_allow_html=True)
    st.caption("Blau grisós: sense dades o variància nul·la. Mateixa escala fixa als dos mapes.")

def scatter(frame,column):
    label=PREDICTORS[column]
    points=alt.Chart(frame).mark_circle(size=30,opacity=.55,color="#617586").encode(
        x=alt.X(column+":Q",title="% "+label),
        y=alt.Y("vote_pct:Q",title="% vot agrupat"),
        tooltip=[alt.Tooltip("municipality:N",title="Municipi"),
                 alt.Tooltip(column+":Q",title=label,format=".2f"),
                 alt.Tooltip("vote_pct:Q",title="% vot agrupat",format=".2f")])
    line=points.transform_regression(column,"vote_pct").mark_line(color="#b2182b").encode(
        x=column+":Q",y="vote_pct:Q")
    return (points+line).properties(height=310).interactive()

def render_lab(mm,population,geo,denominator,selected,election_label):
    st.header("Laboratori d'hipòtesis")
    st.caption("Anàlisi ecològica municipal · "+election_label+" · Idescat, cens 2025")
    if mm is None or population is None:
        st.info("Calen dades electorals i demogràfiques per calcular el laboratori.")
        return
    frame=analysis_frame(mm,population,denominator)
    st.write("Candidatures analitzades: "+", ".join(selected)+". Les proporcions demogràfiques són per lloc de naixement.")
    st.caption(f"Mostra comuna: {len(frame)} municipis; {len(mm)-len(frame)} exclosos per manca de dades o denominador nul.")
    if len(frame)<5:
        st.warning("Mostra insuficient.")
        return
    mode=st.radio("Ponderació",["Cada municipi pesa igual","Ponderat pel denominador electoral"],horizontal=True,key="lab_weight")
    weighted=mode.startswith("Ponderat")
    result=global_correlations(frame,weighted)
    st.subheader("Correlacions globals")
    left,right=st.columns(2)
    for container,(_,row) in zip((left,right),result.iterrows()):
        container.metric(row["Variable"],f"{row['Pearson r']:+.3f}")
    st.dataframe(result,hide_index=True)
    st.caption("Pearson mesura l'associació lineal (ponderada si s'ha seleccionat). Spearman és ordinal i es presenta sempre sense ponderar.")
    left,right=st.columns(2)
    for container,column in zip((left,right),PREDICTORS):
        with container:
            st.altair_chart(scatter(frame,column),use_container_width=True)
    st.caption("Rectes dels gràfics: regressions simples no ponderades, només orientatives.")
    st.subheader("Mapes de correlació local")
    st.write("Cada polígon mostra el coeficient de Pearson dels municipis més propers amb dades, inclòs el municipi de referència. No és una correlació d'un sol municipi.")
    k=st.slider("Municipis per finestra local",min_value=5,max_value=min(100,len(frame)),
                value=min(30,len(frame)),step=1,key="lab_k")
    st.caption("Veïnatge adaptatiu per distància entre centroides. Mateix veïnatge i ponderació per a les dues variables. Les finestres se solapen; són mapes descriptius, no proves locals de significació.")
    local=cached_local(frame,geo,k,weighted)
    left,right=st.columns(2)
    for container,(column,label) in zip((left,right),PREDICTORS.items()):
        with container:
            st.markdown("**Vot agrupat × "+label+"**")
            legend()
            st_folium(correlation_map(geo,local,column),height=520,use_container_width=True,
                      returned_objects=[],key="lab_map_"+column)
    st.download_button("Exporta les correlacions locals",local.merge(frame[["ine","municipality","county"]],on="ine",validate="one_to_one").to_csv(index=False).encode("utf-8-sig"),"correlacions_locals.csv",key="lab_local_export")
    st.subheader("Regressió múltiple i contrast d'hipòtesis")
    st.write("Categoria de referència: població nascuda a Catalunya. Els coeficients expressen el canvi estimat en punts percentuals de vot per cada punt percentual de la variable, mantenint les altres constants.")
    controls=st.checkbox("Controlar per mida del municipi (log població) i participació electoral",key="lab_controls")
    counties=st.checkbox("Afegir efectes fixos comarcals",key="lab_counties")
    try:
        table,difference,r2=regression(frame,weighted,controls,counties)
        st.metric("R²",f"{r2:.3f}")
        st.dataframe(table.loc[list(PREDICTORS)].rename(index=PREDICTORS),use_container_width=True)
        st.markdown("**Contrast de Wald: coeficient resta d'Espanya − coeficient estranger**")
        st.metric("Diferència estimada",f"{difference['estimate']:+.3f} pp")
        st.write(f"IC 95% nominal: [{difference['lower']:+.3f}, {difference['upper']:+.3f}] · p nominal = {difference['p']:.4g}")
        st.caption("Covariància HC3 robusta a heteroscedasticitat, però no a autocorrelació espacial. Els intervals i p-valors són exploratoris; no són evidència causal.")
        with st.expander("Tots els coeficients del model"):
            st.dataframe(table,use_container_width=True)
    except ValueError as exc:
        st.warning(str(exc))
    st.info("Fal·làcia ecològica: aquestes associacions agregades no permeten identificar qui vota cada candidatura ni inferir causalitat. El lloc de naixement no és la nacionalitat. Les dades demogràfiques i electorals pertanyen a anys diferents.")
