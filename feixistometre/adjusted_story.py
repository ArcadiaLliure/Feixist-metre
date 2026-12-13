"""Build the adjusted correlation scrollytelling on the shared map renderer."""
from html import escape
import math
from .hypotheses import MAP_PREDICTORS, correlation_color

ORDER=(*MAP_PREDICTORS, "delta_r")
LABELS={**MAP_PREDICTORS, "delta_r":"Diferència de correlacions"}

def finite(value):
    return float(value) if value is not None and math.isfinite(float(value)) else None

def display(value):
    return f"{value:+.3f}".replace(".",",") if value is not None else "Sense dades"

def adjusted_story(geo, local, global_values, selected=(), scope_label="", labels=None, notes=None):
    labels = LABELS if labels is None else labels
    order = tuple(labels)
    notes = notes or {}
    lookup=local.set_index("ine").to_dict("index")
    chapters=[]
    for col in order:
        delta=col=="delta_r"
        chapters.append({"name":labels[col],"metric":"correlation","value":finite(global_values.get(col)),
                         "upper":2 if delta else 1,"selected":list(selected),
                         "source":"Correlació parcial ajustada" + (" · " + scope_label if scope_label else ""),
                         "description":("Vermell: correlació més positiva amb la resta d’Espanya. Blau: correlació més positiva amb l’estranger."
                                        if delta else "Vermell: associació positiva. Blau: associació negativa. Blanc: associació pròxima a zero.")})
        if col in notes:
            chapters[-1]["description"] += " " + notes[col]
    features=[]
    for f in geo["features"]:
        p=f["properties"]
        row=lookup.get(p["ine"],{})
        states=[]
        for col in order:
            v=finite(row.get(col))
            score=display(v)
            popup=f"<h3 style='margin:0 0 8px'>{escape(p['municipality'])}</h3><div>{escape(p['county'])}</div>"
            popup+=f"<div style='margin-top:8px'><b>{'Diferència ajustada Δr' if col=='delta_r' else 'Correlació ajustada r'}: {score}</b></div>"
            if col=="delta_r":
                popup+=f"<div>Resta d'Espanya: {display(finite(row.get('pct_born_rest_spain')))}</div><div>Estranger: {display(finite(row.get('pct_born_abroad')))}</div>"
            if col in notes:
                popup += f"<div>{escape(notes[col])}</div>"
            states.append({"value":v,"score":score,"popup":popup,"fill":correlation_color(v,2 if col=="delta_r" else 1)})
        features.append({"type":"Feature","geometry":f["geometry"],"properties":{
            "ine":p["ine"],"municipality":p["municipality"],"county":p["county"],
            "county_code":p["county_code"],"states":states}})
    return {"chapters":chapters,"geo":{"type":"FeatureCollection","features":features}}


def fold_story_alternatives(payload, index, default_label, labels):
    """Keep contiguous alternative indicators inside a single map stage."""
    count = len(labels)
    chapters = payload["chapters"]
    alternatives = chapters[index + 1:index + 1 + count]
    chapters[index]["variants"] = {"base": {"label": default_label},
                                   **{key: {"label": label, **entry} for (key, label), entry
                                      in zip(labels.items(), alternatives, strict=True)}}
    del chapters[index + 1:index + 1 + count]
    for feature in payload["geo"]["features"]:
        states = feature["properties"]["states"]
        states[index]["variants"] = dict(zip(labels, states[index + 1:index + 1 + count], strict=True))
        del states[index + 1:index + 1 + count]
