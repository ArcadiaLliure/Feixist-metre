"""Streamlit presentation of the municipal hypotheses laboratory."""
import altair as alt
import pandas as pd
import numpy as np
from .controls import load_controls
import folium
import streamlit as st
from streamlit_folium import st_folium
from .hypotheses import (PREDICTORS, analysis_frame, global_correlations, regression,
                         local_correlations, correlation_geojson, with_difference,
                         model_sample, add_density, residual_moran)

@st.cache_data(show_spinner=False)
def cached_local(frame, geography, k, weighted):
    return local_correlations(frame, geography, k, weighted)

def correlation_map(geo, local, column):
    fmap=folium.Map(location=[41.75,1.65],zoom_start=8,tiles="OpenStreetMap",
                    scroll_wheel_zoom=True)
    fields=["municipality","county","r"]
    aliases=["Municipi","Comarca","Diferència Δr" if column=="delta_r" else "Correlació local r"]
    if column=="delta_r":
        fields += ["r_spain","r_abroad"]
        aliases += ["r · Resta d’Espanya","r · Estranger"]
    layer=folium.GeoJson(
        correlation_geojson(geo,local,column),
        style_function=lambda f: {"fillColor":f["properties"]["fill"],"fillOpacity":.88,
                                  "color":"#666","weight":.45},
        highlight_function=lambda f: {"weight":2.5,"color":"#00a6d6","fillOpacity":.95},
        tooltip=folium.GeoJsonTooltip(fields=fields,aliases=aliases),
        popup=folium.GeoJsonPopup(fields=fields,aliases=aliases)
    ).add_to(fmap)
    fmap.fit_bounds(layer.get_bounds())
    return fmap

def legend(delta=False):
    st.markdown("""
<div style="height:12px;border-radius:4px;background:linear-gradient(to right,#2166ac,#f7f7f7,#b2182b);border:1px solid #bcbcbc"></div>
<div style="display:flex;justify-content:space-between;font-size:12px"><span>−1 · Negativa</span><span>0 · Nul·la</span><span>+1 · Positiva</span></div>
""".replace("−1 · Negativa","−2 · r estranger més alt" if delta else "−1 · Negativa").replace("+1 · Positiva","+2 · r resta d’Espanya més alt" if delta else "+1 · Positiva"),unsafe_allow_html=True)
    st.caption("Blau grisós: sense dades o variància nul·la. Escala fixa.")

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
    frame=add_density(analysis_frame(mm,population,denominator),geo)
    official,metadata=load_controls()
    if metadata:
        frame=frame.merge(official,on="ine",how="left",validate="one_to_one")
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
    local=with_difference(cached_local(frame,geo,k,weighted))
    left,right=st.columns(2)
    for container,(column,label) in zip((left,right),PREDICTORS.items()):
        with container:
            st.markdown("**Vot agrupat × "+label+"**")
            legend()
            st_folium(correlation_map(geo,local,column),height=520,use_container_width=True,
                      returned_objects=[],key="lab_map_"+column)
    st.markdown("**Diferència territorial de correlacions · Δr = r resta d’Espanya − r estranger**")
    legend(delta=True)
    st_folium(correlation_map(geo,local,"delta_r"),height=580,use_container_width=True,
              returned_objects=[],key="lab_map_delta")
    st.caption("Un Δr positiu indica un coeficient més positiu per als nascuts a la resta d’Espanya; no necessàriament una associació de major magnitud absoluta. No és un contrast de significació.")
    st.metric("Δr global",f"{result.iloc[0]['Pearson r']-result.iloc[1]['Pearson r']:+.3f}")
    with st.expander("Sensibilitat a la finestra local"):
        summaries=[]
        for window in (15,30,50,100):
            if window<=len(frame):
                a=with_difference(cached_local(frame,geo,window,weighted)).delta_r.dropna()
                summaries.append({"Municipis per finestra":window,"Δr mediana":a.median(),
                                  "% municipis amb Δr positiu":100*a.gt(0).mean(),"N":len(a)})
        st.dataframe(pd.DataFrame(summaries),hide_index=True)
    st.download_button("Exporta les correlacions locals",local.merge(frame[["ine","municipality","county"]],on="ine",validate="one_to_one").to_csv(index=False).encode("utf-8-sig"),"correlacions_locals.csv",key="lab_local_export")
    st.subheader("Regressió múltiple i contrast d'hipòtesis")
    st.write("Categoria de referència: població nascuda a Catalunya. Els coeficients expressen el canvi estimat en punts percentuals de vot per cada punt percentual de la variable, mantenint les altres constants.")
    controls=st.checkbox("Controlar per mida del municipi (log població) i participació electoral",key="lab_controls")
    counties=st.checkbox("Afegir efectes fixos comarcals",key="lab_counties")
    labels={"log_population":"Grandària municipal (log població)", "log_density":"Densitat de població (log, aproximada a partir de la geometria)"}
    labels.update({col:m["display"]+" · "+m["period"]+" · "+m["unit"] for col,m in metadata.items()})
    available=[col for col in labels if col in frame and frame[col].notna().sum()>=5 and frame[col].nunique()>1]
    # A compact, pre-specified high-coverage model; avoid all shares in a composition.
    preferred=["log_population","log_density","ine_net_income_person" if "ine_net_income_person" in available else "idescat_f10",
               "idescat_f389","idescat_f308","idescat_f28"]
    defaults=[col for col in preferred if col in available and frame[col].notna().mean()>=.9]
    extras=st.multiselect("Variables de control addicionals",available,default=defaults,
                         format_func=lambda col:labels[col]+f" · {int(frame[col].notna().sum())}/{len(frame)} municipis",
                         key="lab_extra_controls")
    if controls:
        extras=[col for col in extras if col!="log_population"]
    if not metadata:
        st.info("La instantània d’indicadors oficials encara no està disponible. Es pot utilitzar la densitat calculada i els controls electorals existents.")
    with st.expander("Fonts, períodes i cobertura de les variables"):
        if metadata:
            provenance=pd.DataFrame.from_dict(metadata,orient="index")
            st.dataframe(provenance[["display","period","unit","coverage","source","url"]],hide_index=True)
            st.download_button("Exporta les variables municipals",official.to_csv(index=False).encode("utf-8-sig"),"controls_municipals.csv")
        st.caption("No s’imputen valors absents. Els indicadors compostos d’immigració no s’inclouen com a controls per defecte. Evita seleccionar totes les categories d’una mateixa composició, perquè poden ser col·lineals.")
    sample=model_sample(frame,extras,controls)
    st.caption(f"Mostra del model: {len(sample)} de {len(frame)} municipis. El model brut es torna a estimar sobre aquesta mateixa mostra.")
    try:
        table,difference,r2=regression(sample,weighted,controls,counties,extras)
        base,base_diff,base_r2=regression(sample,weighted)
        comparison=pd.DataFrame({"Brut":base.loc[list(PREDICTORS),"coeficient"],"Ajustat":table.loc[list(PREDICTORS),"coeficient"]}).rename(index=PREDICTORS)
        st.dataframe(comparison,use_container_width=True)
        st.caption(f"Contrast brut: {base_diff['estimate']:+.3f} pp; ajustat: {difference['estimate']:+.3f} pp. R² brut: {base_r2:.3f}.")
        moran=residual_moran(sample,geo,weighted,controls,counties,extras)
        st.metric("Moran I dels residus (8 veïns)",f"{moran:+.3f}" if np.isfinite(moran) else "—")
        st.caption("Diagnòstic espacial descriptiu, sense p-valor; una autocorrelació residual positiva alerta sobre la dependència territorial.")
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
