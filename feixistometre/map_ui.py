"""Presentation helpers for municipal maps; all labels are escaped."""
from html import escape
import re
import pandas as pd
import folium

# Conventional party colours; unknown candidatures deliberately use neutral grey.
PARTY_COLORS = {
    "PP": "#1d70b7", "VOX": "#63be21", "FO": "#a51b26",
    "SALF": "#7731a8", "PSC": "#e30613", "PSOE": "#e30613",
    "ERC": "#f0ac00", "JUNTS": "#00a8a9", "CUP": "#e0b800",
    "AC": "#133b81", "COMUNS": "#923c91", "SUMAR": "#e85b8f",
    "PODEMOS": "#68318b", "PACMA": "#81b940", "CS": "#f47620",
    "ALHORA": "#6b806b", "PDeCAT": "#008b91", "PNC": "#007d88",
}

def party_color(party):
    code = str(party).strip().upper()
    if code.startswith("JUNTS"):
        return PARTY_COLORS["JUNTS"]
    if code.startswith("COMUN"):
        return PARTY_COLORS["COMUNS"]
    if code.startswith("PSC"):
        return PARTY_COLORS["PSC"]
    if code.startswith("ERC"):
        return PARTY_COLORS["ERC"]
    if code.startswith("CUP"):
        return PARTY_COLORS["CUP"]
    return PARTY_COLORS.get(code, "#888888")

def number(value):
    return f"{int(value):,}".replace(",", ".")

def electoral_popup(row, score):
    name = escape(str(row["municipality"]))
    header = f'<div style="font-size:16px;font-weight:700;margin-bottom:6px">{name}</div>'
    header += f'<div style="margin-bottom:8px">Indicador: <b>{escape(str(score))}</b></div>'
    if not row["available"]:
        return header + '<div>Sense dades electorals</div>'
    votes = [(k[6:], int(v)) for k, v in row.items()
             if k.startswith("party:") and pd.notna(v)]
    votes.sort(key=lambda pair: (-pair[1], pair[0]))
    items = []
    for party, count in votes:
        color = party_color(party)
        items.append(f'<div style="display:flex;align-items:center;gap:8px;padding:3px 0">'
                     f'<span aria-hidden="true" style="background:{color};width:11px;height:11px;flex:none;border-radius:2px"></span>'
                     f'<span style="flex:1">{escape(party)}</span><b>{number(count)}</b></div>')
    return header + '<div style="max-height:230px;overflow:auto;min-width:190px">' + "".join(items) + '</div>'

def municipal_map(layer_data, label, electoral=False):
    """Use a single map renderer, with wheel zoom off to allow page scrolling."""
    fmap = folium.Map(location=[41.75, 1.65], zoom_start=8,
                      tiles="OpenStreetMap", scroll_wheel_zoom=False)
    popup = (folium.GeoJsonPopup(fields=["popup_html"], labels=False,
                                localize=False, max_width=300)
             if electoral else folium.GeoJsonPopup(
                 fields=["label", "count", "population", "score"],
                 aliases=["Municipi", label, "Població total", "Percentatge"]))
    layer = folium.GeoJson(
        layer_data, name=label,
        style_function=lambda f: {"fillColor": f["properties"]["fill"],
                                  "fillOpacity": .83, "weight": .65, "color": "#555b65"},
        highlight_function=lambda f: {"weight": 3.5, "color": "#00a6d6", "fillOpacity": .92},
        popup_keep_highlighted=True,
        tooltip=folium.GeoJsonTooltip(fields=["label", "score"],
                                      aliases=["Municipi", "Indicador" if electoral else label]),
        popup=popup,
    ).add_to(fmap)
    fmap.fit_bounds(layer.get_bounds())
    return fmap
