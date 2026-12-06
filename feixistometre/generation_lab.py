"""Generational municipal comparisons, with explicit model-scenario sensitivity."""
import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from .generations import PREDICTORS, SCENARIOS, CED_URL, load_generations
from .hypotheses import adjusted_correlations, control_matrix, model_sample, partial_vector, pearson, descriptive_coefficients
from .adjusted_story import adjusted_story, display, finite
from .story import story_html


@st.cache_data(show_spinner=False)
def cached_generations(territory):
    return load_generations(territory)


@st.cache_data(show_spinner=False)
def generation_maps(frame, geo, k, weighted, basic, counties, extras):
    return adjusted_correlations(frame, geo, k, weighted, basic, counties, extras,
                                 predictors=tuple(PREDICTORS))


def generation_frame(frame, estimates, basic, extras):
    """Same fixed electoral outcome and controls, joined by official municipal key."""
    data = estimates.drop(columns=["municipality", "population"])
    result = frame.merge(data, on="ine", how="inner", validate="one_to_one")
    needed = [col for col in data if col != "ine"]
    result = result.loc[np.isfinite(result[needed]).all(axis=1)]
    return model_sample(result, extras, basic)


def scenario_frame(frame, scenario):
    if scenario == "central":
        return frame.copy()
    if scenario not in {s.name for s in SCENARIOS}:
        raise ValueError("Escenari generacional desconegut")
    result = frame.copy()
    for col in PREDICTORS:
        if col != "pct_g0":
            result[col] = result[f"{col}_{scenario}"]
    return result


@st.cache_data(show_spinner=False)
def compare_generations(frame, weighted, basic, counties, extras):
    """Each scenario and predictor uses exactly the same municipalities."""
    z = control_matrix(frame, basic, counties, extras)
    y = frame.vote_pct.to_numpy()
    w = frame.weight.to_numpy() if weighted else None
    rows = []
    for scenario in SCENARIOS:
        data = scenario_frame(frame, scenario.name)
        for col, label in PREDICTORS.items():
            x = data[col].to_numpy()
            rows.append({"Indicador": label, "Escenari": scenario.name,
                         "Pearson brut": pearson(x, y, w),
                         "Pearson ajustat": partial_vector(x, y, z, w), "Municipis": len(frame)})
    return pd.DataFrame(rows)



@st.cache_data(show_spinner=False)
def compare_generation_regression(frame, weighted, basic, counties, extras):
    """Point-estimate sensitivity, not confidence intervals for modeled ancestry."""
    predictors = ("pct_g0", "pct_g1", "pct_g2", "pct_born_abroad")
    rows = []
    for scenario in SCENARIOS:
        data = scenario_frame(frame, scenario.name)
        try:
            coeff, r2 = descriptive_coefficients(data, predictors, weighted, basic,
                                                  counties, extras)
        except ValueError:
            coeff, r2 = dict.fromkeys(predictors, np.nan), np.nan
        rows.append({"Escenari": scenario.name, **coeff, "R²": r2})
    return pd.DataFrame(rows)


def render_generations(base_frame, territory, geo, k, weighted, basic, counties, extras, selected):
    st.subheader("Generacions de migració des de la resta d'Espanya")
    st.warning("G1 i G2 són estimacions sintètiques, no dades censals d'ascendència. "
               "No identifiquen famílies, identitat, nacionalitat ni el vot de cap persona.")
    try:
        estimates, metadata = cached_generations(territory)
        data = generation_frame(base_frame, estimates, basic, extras)
    except (OSError, ValueError) as exc:
        st.error(f"Estimació generacional no disponible: {exc}")
        return
    st.markdown("""
- **G0:** nascuts a la resta d'Espanya (dada observada).
- **G1:** nascuts a Catalunya amb almenys un progenitor nascut a la resta d'Espanya.
- **G2:** nascuts a Catalunya, tots dos progenitors nascuts a Catalunya i almenys un avi o àvia nascut a la resta d'Espanya.
- **G0 + G1 + G2:** suma de tres grups mútuament excloents.

Tots els percentatges es calculen sobre la població resident total de 2025.
""")
    central = metadata["scenarios"]["central"]["aggregate_2025_pct"]
    aggregates = [s["aggregate_2025_pct"] for s in metadata["scenarios"].values()]
    for box, (col, label) in zip(st.columns(4), PREDICTORS.items()):
        lo, hi = min(s[col] for s in aggregates), max(s[col] for s in aggregates)
        box.metric(label, f"{central[col]:.1f}%")
        if col != "pct_g0":
            box.caption(f"Escenaris: {lo:.1f}–{hi:.1f}%")
    st.caption("Xifres de tot Catalunya, ponderades per població; rang dels escenaris, no interval de confiança.")
    st.download_button("Exporta estimacions demogràfiques municipals (tots els escenaris)",
                       estimates.to_csv(index=False).encode("utf-8-sig"),
                       "estimacions_generacionals_2025.csv", key="generation_demographic_export")
    if len(data) < 7:
        st.warning("Mostra insuficient per a les correlacions generacionals.")
        return
    st.caption(f"{len(data)} municipis en la mostra comuna; mateix vot, ponderació i controls que al laboratori. "
               "El bloc generacional sempre utilitza la població total de 2025, no l'any o franja del selector superior.")
    summary = compare_generations(data, weighted, basic, counties, extras)
    mid = summary.loc[summary.Escenari.eq("central")].set_index("Indicador")
    bound = summary.groupby("Indicador")["Pearson ajustat"].agg(["min", "max"])
    comparison = mid[["Pearson brut", "Pearson ajustat", "Municipis"]].join(
        bound.rename(columns={"min": "Mín. ajustat (escenaris)", "max": "Màx. ajustat (escenaris)"}))
    st.dataframe(comparison, use_container_width=True)
    st.download_button("Exporta correlacions de tots els escenaris",
                       summary.to_csv(index=False).encode("utf-8-sig"),
                       "correlacions_generacions_escenaris.csv", key="generation_scenarios_export")
    if st.checkbox("Mostra la regressió múltiple generacional", key="generation_regression_enabled"):
        regression = compare_generation_regression(data, weighted, basic, counties, extras)
        st.caption("Coeficients en punts percentuals de vot per punt percentual de població. "
                   "Inclou G0, G1, G2 i nascuts a l'estranger; referència: resta de residents. "
                   "No inclou la suma G0+G1+G2 per evitar col·linearitat. "
                   "Els coeficients són descriptius: la incertesa de les proxies no permet "
                   "interpretar-los com estimacions causals ni calcular intervals nominals fiables.")
        if regression["R²"].isna().any():
            st.warning("Alguns escenaris no admeten la regressió amb aquests controls: col·linearitat o mostra insuficient.")
        st.dataframe(regression.rename(columns={**PREDICTORS, "pct_born_abroad": "Nascuts a l'estranger"}),
                     hide_index=True, use_container_width=True)
    if st.checkbox("Mostra els mapes de correlació generacional", key="generation_maps_enabled"):
        options = {s.name: f"{'Central' if s.name=='central' else s.name.upper()} · {s.gap} anys, "
                   f"homogàmia {s.homogamy:.2f}" for s in SCENARIOS}
        scenario = st.selectbox("Escenari demogràfic", list(options), format_func=options.get,
                                key="generation_scenario")
        chosen = scenario_frame(data, scenario)
        local, global_values = generation_maps(chosen, geo, min(k, len(chosen)), weighted,
                                               basic, counties, tuple(extras))
        scope = f"Generacions 2025 · {options[scenario]} · G1/G2 estimacions"
        payload = adjusted_story(geo, local, global_values, selected, scope, labels=PREDICTORS)
        lookup = chosen.set_index("ine")
        for feature in payload["geo"]["features"]:
            props = feature["properties"]
            if props["ine"] not in lookup.index:
                continue
            row = lookup.loc[props["ine"]]
            for col, state in zip(PREDICTORS, props["states"]):
                kind = "Dada observada" if col == "pct_g0" else "Estimació del model"
                state["popup"] += f"<div>{kind}: {row[col]:.1f}% de la població total</div>"
                if col != "pct_g0":
                    state["popup"] += (f"<div>Rang d'escenaris: {row[col+'_min']:.1f}–"
                                       f"{row[col+'_max']:.1f}%</div>")
        components.html(story_html(payload), height=780, scrolling=False)
        local = local.rename(columns={col: f"r_{col}" for col in PREDICTORS})
        exported = chosen[["ine", "municipality", *PREDICTORS]].merge(local, on="ine", validate="one_to_one")
        st.download_button("Exporta correlacions locals i proporcions generacionals",
                           exported.assign(scenario=scenario).to_csv(index=False).encode("utf-8-sig"),
                           "correlacions_generacionals_locals.csv", key="generation_locals_export")
    with st.expander("Metodologia, calibratge i incertesa generacional"):
        st.markdown(f"""
**Font de calibratge:** [CED, Origen de la població (2024), p. 16]({CED_URL}).
El CED indica que el 2021 el 35,9% havia nascut fora de Catalunya, el 65,8% havia nascut
fora o tenia almenys un progenitor nascut fora, i el 74,2% dels nascuts a Catalunya
amb progenitors de fora tenia pare o mare nascut a la resta d'Espanya. S'utilitza
també la seva aproximació d'un 75% incloent els avis, no una observació directa.

S'assignen probabilitats segons cohorts quinquennals del CENSPH 535 (2001–2025),
un salt central de 30 anys i una barreja de parelles independents i homogàmes.
Les cohorts petites es regularitzen amb la distribució catalana de la mateixa edat i any.
S'ajusten els marges de 2021 i s'apliquen els paràmetres el 2025; les dues branques
d'avis es consideren independents condicionades a la proxy.

L'estimació és territorial, no genealògica. La residència actual no és la residència
històrica dels progenitors; els anys anteriors a 2001 i l'edat oberta 85+ són proxies
especialment febles. G2 es calibra només sobre el total amb ascendents de fora de Catalunya;
la seva divisió entre resta d'Espanya i estranger depèn del model i no té validació local.
Els escenaris varien salt, homogàmia, regularització i marges de calibratge; són proves
de sensibilitat, no límits probabilístics ni intervals de confiança.
El model no utilitza cap resultat electoral durant el calibratge. Les correlacions
posteriors no estableixen causalitat ni permeten inferència individual.
""")
        rows = [{"Escenari": name, "Salt (anys)": s["gap"], "Homogàmia": s["homogamy"],
                 "Pseudorecomptes": s["prior"], "G1 fora 2021 (%)": 100*s["calibration_g1_any"],
                 "G1 resta Espanya 2021 (%)": 100*s["calibration_g1_rest"],
                 "G2 fora 2021 (%)": 100*s["calibration_g2_any"]}
                for name,s in metadata["scenarios"].items()]
        st.dataframe(pd.DataFrame(rows), hide_index=True)
