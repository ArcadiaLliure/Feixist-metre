"""Streamlit presentation of the adjusted municipal hypotheses laboratory."""
import altair as alt
import pandas as pd
import numpy as np
import streamlit as st
import streamlit.components.v1 as components
from .controls import load_controls
from .birthplace_series import AGES, YEARS, SOURCE_URL, age_structure
from .birthplace_lab import AGE_CONTROLS, scoped_frame, compare_scopes
from .demography import SOURCE_YEAR
from .generation_lab import cached_generations, render_generations
from .generations import ANCESTRY_LABEL, ANCESTRY_PREDICTOR, MODEL_YEAR, CED_URL, PARENT_COLUMNS, ancestry_correlations, load_parent_counts
from .hypotheses import (PREDICTORS, MAP_PREDICTORS, analysis_frame, global_correlations,
                         regression, model_sample, add_density, residual_moran,
                         adjusted_correlations)
from .adjusted_story import LABELS, adjusted_story, display, finite, fold_story_alternatives
from .story import story_html
from .vote_scenario import attach_vote_scenarios

@st.cache_data(show_spinner=False)
def cached_ancestry(sample, territory, geo, k, weighted, controls, counties, extras, parent_count):
    if parent_count is None:
        estimates, _ = cached_generations(territory)
    else:
        estimates = load_parent_counts(territory)
    return ancestry_correlations(sample, estimates, geo, k, weighted, controls,
                                 counties, extras, parent_count=parent_count)

@st.cache_data(show_spinner=False)
def cached_adjusted(frame, geo, k, weighted, basic, counties, extras):
    return adjusted_correlations(frame,geo,k,weighted,basic,counties,extras)

def scatter(frame,column):
    label=MAP_PREDICTORS[column]
    points=alt.Chart(frame).mark_circle(size=30,opacity=.55,color="#617586").encode(
        x=alt.X(column+":Q",title="% "+label),
        y=alt.Y("vote_pct:Q",title="% vot agrupat"),
        tooltip=[alt.Tooltip("municipality:N",title="Municipi"),
                 alt.Tooltip(column+":Q",title=label,format=".2f"),
                 alt.Tooltip("vote_pct:Q",title="% vot agrupat",format=".2f")])
    line=points.transform_regression(column,"vote_pct").mark_line(color="#b2182b").encode(
        x=column+":Q",y="vote_pct:Q")
    return (points+line).properties(height=280).interactive()

ORIGIN_MAP_TITLE = "Resta de l’Estat espanyol o ascendents resta de l’Estat espanyol"
REST_BIRTHS = "pct_born_rest_spain"
FOREIGN_BIRTHS = "pct_born_abroad"
ORIGIN_DISCLAIMER = ("Associacions municipals, no inferències individuals. L’origen no identifica "
                     "la nacionalitat, la ideologia ni el vot de ningú. Correlació no implica causalitat.")


def origin_map_methodology(election_source, denominator, weighted, k):
    """Expose the actual sample settings, provenance and limits beside the map."""
    vote_base = {"valid": "vots vàlids", "turnout": "votants", "census": "cens electoral"}.get(denominator, denominator)
    links = [
        {"label": "Idescat · Cens de població CENSPH 535", "url": SOURCE_URL},
        {"label": "Centre d’Estudis Demogràfics · Origen de la població, p. 16", "url": CED_URL},
        {"label": "Fitxers de dades i model reproduïble", "url": "https://github.com/ArcadiaLliure/Feixist-metre#model-generacional-g0g1g2-estimació-sintètica"},
    ]
    if election_source.startswith(("https://", "http://")):
        links.insert(0, {"label": "Font de l’elecció seleccionada", "url": election_source})
    weight = "Ponderació pel denominador electoral." if weighted else "Tots els municipis tenen el mateix pes."
    return {
        "disclaimer": ORIGIN_DISCLAIMER,
        "paragraphs": [
            "Naixement observat: 100 × residents nascuts al lloc triat ÷ residents del municipi de l’any i la franja seleccionats. Les categories de naixement a la resta de l’Estat i fora de l’Estat són diferents.",
            f"Ascendència estimada: escenari central de {MODEL_YEAR}, agregat per cohorts de residents nascuts a Catalunya i dividit pel total de residents del municipi. No hi ha dades de famílies enllaçades ni validació municipal del model. G1 té almenys un progenitor nascut a la resta de l’Estat; G2 té tots dos pares nascuts a Catalunya i almenys un avi o àvia de la resta de l’Estat. G1 i G2 no se solapen.",
            "Nombre de progenitors: si p és la probabilitat calibrada per cohort i h el paràmetre d’homogàmia, P(2) = hp + (1−h)p²; P(1) = 2(1−h)p(1−p); P(0) = h(1−p) + (1−h)(1−p)². Les tres categories sumen la població nascuda a Catalunya.",
            f"Indicador electoral: 100 × vots de les candidatures seleccionades ÷ {vote_base}. El nom de l’indicador no és una classificació oficial ni una etiqueta individual de votants.",
            "Escenari de vot: si y és el vot observat i p el pes del grup entre els residents, s’assumeix que el grup representa una fracció p dels vots vàlids. El suport simulat és y + (1−p) × el diferencial triat, limitat pels totals. El rang mostra els repartiments compatibles amb aquest supòsit, no un interval de confiança.",
            f"Correlació local: Pearson entre els residus d’ajustar el vot i la proporció demogràfica als controls actius, dins dels {k} municipis més propers amb dades. Sense controls, és Pearson brut. La global usa tota la mostra disponible. {weight} Les finestres se solapen i no es calculen proves de significació local.",
        ],
        "links": links,
    }


def render_lab(mm,population,geo,denominator,selected,election_label,*,election_source=""):
    st.header("Laboratori d'hipòtesis")
    if mm is None or population is None:
        st.info("Calen dades electorals i demogràfiques.")
        return
    frame=add_density(analysis_frame(mm,population,denominator),geo)
    official,metadata=load_controls()
    if metadata:
        frame=frame.merge(official,on="ine",how="left",validate="one_to_one")
    st.caption("Candidatures: "+", ".join(selected)+" · "+election_label)
    base_frame = frame
    scope = st.radio("Població de referència",
                     ["Total actual", "Per edat", "Històric"], horizontal=True, key="lab_scope")
    year, age = SOURCE_YEAR, "all"
    if scope == "Per edat":
        age = st.selectbox("Franja d'edat", list(AGES)[1:], format_func=AGES.get, key="lab_age")
    elif scope == "Històric":
        year = st.selectbox("Any demogràfic", YEARS, index=len(YEARS)-1, key="lab_year")
    scope_label = f"{year} · {AGES[age]}"
    try:
        base_frame = base_frame.merge(age_structure(population), on="ine", how="left", validate="one_to_one")
        frame = base_frame if scope == "Total actual" else scoped_frame(base_frame, population, year, age)
    except (OSError, ValueError) as exc:
        st.warning(f"Sèrie demogràfica no disponible: {exc}")
        if scope != "Total actual":
            return
        frame = base_frame
    st.caption(f"Composició per lloc de naixement: {scope_label}. "
               "El denominador és la població resident de l'any i franja seleccionats; "
               "la mida municipal i l'estructura d'edat dels controls són de 2025.")
    st.caption(f"Font de l'ampliació: [Idescat · CENSPH 535]({SOURCE_URL}).")
    mode=st.radio("Ponderació",["Cada municipi pesa igual","Ponderat pel denominador electoral"],horizontal=True,key="lab_weight")
    weighted=mode.startswith("Ponderat")
    controls=st.checkbox("Controlar per mida del municipi i participació electoral",value=True,key="lab_controls")
    counties=st.checkbox("Afegir efectes fixos comarcals",key="lab_counties")
    labels={"log_population":"Grandària municipal (log població)",
            "log_density":"Densitat de població (log, aproximada a partir de la geometria)"}
    labels.update(AGE_CONTROLS)
    labels.update({col:m["display"]+" · "+m["period"]+" · "+m["unit"] for col,m in metadata.items()})
    available=[col for col in labels if col in frame and frame[col].notna().sum()>=5 and frame[col].nunique()>1]
    if controls:
        available=[col for col in available if col!="log_population"]
    preferred=["log_population","log_density","ine_net_income_person" if "ine_net_income_person" in available else "idescat_f10",
               "idescat_f389","idescat_f308","idescat_f28"]
    defaults=[col for col in preferred if col in available and frame[col].notna().mean()>=.9]
    # Remove stale options when the basic-control checkbox changes.
    if "lab_extra_controls" in st.session_state:
        st.session_state["lab_extra_controls"]=[col for col in st.session_state["lab_extra_controls"] if col in available]
    extras=st.multiselect("Variables de control addicionals",available,default=defaults,
                         format_func=lambda col:labels[col],key="lab_extra_controls")
    if not metadata:
        st.warning("Instantània de controls oficials no disponible.")
    sample=model_sample(frame,extras,controls)
    st.caption(f"{len(sample)} de {len(mm)} municipis analitzats.")
    if len(sample)<7:
        st.warning("Mostra insuficient per a les correlacions ajustades.")
        return
    if not (controls or counties or extras):
        st.warning("No has seleccionat controls: les correlacions són brutes.")
    k=st.slider("Municipis per finestra local",min_value=7,max_value=min(100,len(sample)),
                value=min(30,len(sample)),step=1,key="lab_k_adjusted")
    local,global_values=cached_adjusted(sample,geo,k,weighted,controls,counties,tuple(extras))
    st.subheader(f"Correlacions ajustades · {scope_label}")
    for box,(col,label) in zip(st.columns(3),MAP_PREDICTORS.items()):
        box.metric(label,display(finite(global_values.get(col))))
    st.caption("Fes scroll al panell lateral per canviar d'indicador; sobre el mapa, la roda fa zoom.")
    ancestry_note = (f"Escenari central de {MODEL_YEAR}: nascuts a Catalunya amb algun progenitor "
                     "de la resta d’Espanya (G1), o amb tots dos pares nascuts a Catalunya i algun "
                     "avi o àvia de la resta d’Espanya (G2). No inclou G0 ni és una dada censal.")
    options = {None: "Ascendents (G1+G2)", 0: "0 progenitors", 1: "1 progenitor", 2: "2 progenitors"}
    # Keep the separate foreign-birth chapter and Δr; fold the rest-of-Spain
    # chapter into the selector without recalculating the observed indicators.
    standalone = {col: label for col, label in LABELS.items() if col != REST_BIRTHS}
    observed_rest = "Nascuts a la resta de l’Estat espanyol"
    observed_notes = {
        REST_BIRTHS: "Dada observada: residents nascuts a Espanya fora de Catalunya, sense estimació de progenitors.",
        FOREIGN_BIRTHS: "Dada observada: residents nascuts fora d’Espanya; lloc de naixement, no nacionalitat.",
    }
    labels = dict(standalone)
    notes = dict(observed_notes)
    alternatives = {}
    if year == MODEL_YEAR and age == "all":
        default_label = options[None]
        for count, option in options.items():
            col = ANCESTRY_PREDICTOR if count is None else f"{ANCESTRY_PREDICTOR}_{count}"
            note = ancestry_note if count is None else (
                f"Escenari central de {MODEL_YEAR}: nascuts a Catalunya amb exactament "
                f"{option} nascut" + ("s" if count != 1 else "") +
                " a la resta d’Espanya, com a percentatge del total municipal. "
                "És una estimació, no una dada censal ni de nacionalitat."
                + (" Pot incloure persones amb avis de la resta d’Espanya." if count == 0 else "")
            )
            try:
                ancestry, r, n = cached_ancestry(
                    sample, population, geo, k, weighted, controls, counties, tuple(extras), count,
                )
                local = local.merge(
                    ancestry.rename(columns={ANCESTRY_PREDICTOR: col}), on="ine", how="left", validate="one_to_one",
                )
                global_values[col] = r
                note += f" Mostra: {n} municipis amb estimació."
            except (OSError, ValueError):
                if count is not None:
                    continue
                note += " Sense prou municipis amb estimació per a la finestra seleccionada."
            labels[col] = ANCESTRY_LABEL if count is None else f"{option} de la resta d’Espanya (estimació)"
            notes[col] = note
            if count is not None:
                alternatives[col] = option
        labels[REST_BIRTHS] = observed_rest
        alternatives[REST_BIRTHS] = observed_rest
    else:
        default_label = observed_rest
        labels[REST_BIRTHS] = default_label
        notes[REST_BIRTHS] += f" Les variants d’ascendència només estan disponibles per al total de {MODEL_YEAR}."
    payload = adjusted_story(geo, local, global_values, selected, scope_label, labels=labels, notes=notes)
    combined = len(standalone)
    if alternatives:
        fold_story_alternatives(payload, combined, default_label, alternatives)
    payload["chapters"][combined].update(
        fixedTitle=ORIGIN_MAP_TITLE,
        selectorLabel="Població comparada",
        methodology=origin_map_methodology(election_source, denominator, weighted, k),
    )
    # The full electoral margins, not the complete-case correlation sample.
    # No counterfactual for historical or age slices (e.g. residents aged 0–19).
    if scope == "Total actual":
        shares = population.set_index("ine")[[REST_BIRTHS]].copy()
        try:
            estimates, _ = cached_generations(population)
            g = estimates.set_index("ine")
            shares["base"] = g["pct_g1"] + g["pct_g2"]
            # Separate option within the scenario, without changing correlation measures.
            shares["g012"] = g["pct_g012"]
        except (OSError, ValueError):
            pass
        try:
            parents = load_parent_counts(population).set_index("ine")
            for count, column in PARENT_COLUMNS.items():
                variant = f"{ANCESTRY_PREDICTOR}_{count}"
                if variant in alternatives:
                    shares[variant] = parents[column]
        except (OSError, ValueError):
            pass
        attach_vote_scenarios(payload, combined, mm, shares)
    payload["storageKey"] = "feixistometre:correlacions-ajustades:v2"
    payload["previousStorage"] = {"key": "feixistometre:correlacions-ajustades:v1",
                                  "stages": [0, combined, 1, 2, combined],
                                  "variantStage": combined, "variantFrom": 4,
                                  "birthStage": 1, "birthVariant": REST_BIRTHS}
    components.html(story_html(payload), height=780, scrolling=False)
    st.download_button("Exporta els valors locals",local.merge(sample[["ine","municipality","county"]],on="ine",validate="one_to_one").assign(year=year, age=age).to_csv(index=False).encode("utf-8-sig"),"correlacions_ajustades.csv",key="lab_adjusted_export")
    st.subheader("Comparació del model brut i ajustat")
    model_results=None
    try:
        table,difference,r2=regression(sample,weighted,controls,counties,extras)
        base,base_diff,base_r2=regression(sample,weighted)
        comparison=pd.DataFrame({"Brut":base.loc[list(PREDICTORS),"coeficient"],"Ajustat":table.loc[list(PREDICTORS),"coeficient"]}).rename(index=PREDICTORS)
        st.dataframe(comparison,use_container_width=True)
        a,b=st.columns(2)
        a.metric("Diferència estimada",f"{difference['estimate']:+.3f} pp")
        b.metric("R² ajustat pels controls (R² del model)",f"{r2:.3f}")
        model_results=(table,difference,r2,base_diff,base_r2)
    except ValueError as exc:
        st.warning(str(exc))
    with st.expander("Desglossament de nascuts a la resta d’Espanya", expanded=True):
        st.markdown("Comparació de les correlacions amb el mateix resultat electoral, "
                    "per franges d'edat (2025) i anys històrics. "
                    "La taula utilitza una mostra comuna a totes les files i els controls seleccionats.")
        try:
            comparison = compare_scopes(base_frame, population, weighted, controls, counties, tuple(extras))
            st.dataframe(comparison, hide_index=True, use_container_width=True)
            st.download_button("Exporta la comparació per edat i any",
                               comparison.to_csv(index=False).encode("utf-8-sig"),
                               "comparacio_demografica.csv", key="lab_scope_export")
        except (OSError, ValueError) as exc:
            st.warning(f"No es pot calcular el desglossament: {exc}")
        st.caption("Les franges comparen proporcions dins de cada grup d'edat, no sobre el total municipal. "
                   "Els anys històrics es creuen amb la mateixa elecció i el catàleg municipal actual; "
                   "els canvis de límits i de composició poden afectar la comparabilitat.")
    with st.expander("Pares i avis · model generacional (estimació)", expanded=False):
        render_generations(base_frame, population, geo, k, weighted, controls, counties,
                           tuple(extras), selected)
    with st.expander("Informació metodològica"):
        st.markdown("""
**Què mostren els mapes?** Correlació parcial de Pearson, amb els mateixos controls i ponderació per a les tres proporcions. En cada finestra dels municipis més propers, s'ajusten per OLS/WLS tant el vot com la proporció demogràfica als controls seleccionats, i es correlacionen els residus. La correlació global utilitza tota la mostra comuna. Si selecciones una comarca, el panell mostra la mediana dels valors locals, no una correlació comarcal recalculada.

Les tres proporcions de naixement es tracten per separat: no s'ajusten les unes per les altres perquè formen una composició. No són els coeficients de la regressió múltiple. El mapa Δr resta els dos coeficients ajustats (resta d'Espanya menys estranger), no les seves magnituds absolutes.

Les finestres se solapen. S'exclouen valors sense dades, variància residual nul·la o menys de cinc graus de llibertat residuals. Les distàncies són entre centroides. No s'imputen valors ni es fan contrasts locals de significació.

**Regressió múltiple:** categoria de referència, nascuts a Catalunya. Els coeficients demogràfics són punts percentuals de vot per cada punt percentual de la proporció, mantenint constants les altres variables. Els controls tenen les seves pròpies unitats. Els dos models es calculen sobre la mateixa mostra. HC3 no corregeix l'autocorrelació espacial.

**Franges i història:** els numeradors són els naixements de cada procedència dins del grup escollit i el denominador és la població publicada del mateix grup i any. No són generacions familiars. La població total de 2025 continua sent la base dels controls de mida i densitat. Els controls d'edat opcionals són percentatges sobre la població de 2025; el grup 0–19 és la referència omesa per evitar redundància. La Canonja no té dades el 2001; els grups sense residents no tenen percentatge. Les dades absents no s'imputen.

**Límits:** aquestes associacions agregades no identifiquen qui vota cada candidatura ni estableixen causalitat. Lloc de naixement no és nacionalitat ni identitat lingüística. Les dades corresponen a anys diferents.
""")
        if metadata:
            provenance=pd.DataFrame.from_dict(metadata,orient="index")
            st.dataframe(provenance[["display","period","unit","coverage","source","url"]],hide_index=True)
            st.download_button("Exporta les variables municipals",official.to_csv(index=False).encode("utf-8-sig"),"controls_municipals.csv")
        st.markdown("**Correlacions brutes globals (mateixa mostra)**")
        st.dataframe(global_correlations(sample,weighted),hide_index=True)
        if st.checkbox("Mostra els gràfics bruts de dispersió",key="lab_show_scatter"):
            for box,col in zip(st.columns(3),MAP_PREDICTORS):
                with box:
                    st.altair_chart(scatter(sample,col),use_container_width=True)
        if st.checkbox("Calcula la sensibilitat a la finestra local",key="lab_sensitivity_adjusted"):
            summaries=[]
            for window in (15,30,50,100):
                if window<=len(sample):
                    values,_=cached_adjusted(sample,geo,window,weighted,controls,counties,tuple(extras))
                    a=values.delta_r.dropna()
                    summaries.append({"Municipis per finestra":window,"Δr mediana":a.median(),
                                      "% municipis amb Δr positiu":100*a.gt(0).mean(),"N":len(a)})
            st.dataframe(pd.DataFrame(summaries),hide_index=True)
        if model_results is not None:
            table,difference,r2,base_diff,base_r2=model_results
            st.write(f"Contrast brut: {base_diff['estimate']:+.3f} pp; ajustat: {difference['estimate']:+.3f} pp. R² brut: {base_r2:.3f}.")
            st.write(f"Contrast de Wald: IC95% nominal [{difference['lower']:+.3f}, {difference['upper']:+.3f}] · p nominal = {difference['p']:.4g}")
            moran=residual_moran(sample,geo,weighted,controls,counties,extras)
            st.metric("Moran I dels residus (8 veïns)",f"{moran:+.3f}" if np.isfinite(moran) else "—")
            st.caption("Diagnòstic espacial descriptiu, sense p-valor.")
            st.dataframe(table,use_container_width=True)
