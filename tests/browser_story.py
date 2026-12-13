"""Browser regression test: run with python tests/browser_story.py."""
import sys
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_story import fixture
import copy
from html import escape
from feixistometre.vote_scenario import attach_vote_scenarios
from feixistometre.story import build_story, story_html
from feixistometre.adjusted_story import adjusted_story, fold_story_alternatives, LABELS
import pandas as pd
from playwright.sync_api import sync_playwright

def prepare_page(page):
    page.route("https://tile.openstreetmap.org/**", lambda route: route.abort())
    # Optional local copy of the exact Leaflet version for an offline browser run.
    if path := environ.get("LEAFLET_TEST_DIR"):
        for name, kind in (("leaflet.js", "application/javascript"), ("leaflet.css", "text/css")):
            asset = Path(path) / name
            page.route(f"https://unpkg.com/leaflet@1.9.4/dist/{name}",
                       lambda route, _request, asset=asset, kind=kind: route.fulfill(path=asset, content_type=kind))


def check(page):
    page.wait_for_function("document.querySelector('#story').dataset.stage === '0'")
    # A wheel gesture over the map changes zoom, not the narrative stage.
    initial_zoom = page.evaluate("map.getZoom()")
    initial_scroll = page.evaluate("root.scrollTop")
    page.locator("#map").hover(position={"x": 180, "y": 180})
    page.mouse.wheel(0, -120)
    page.wait_for_function("z => map.getZoom() > z", arg=initial_zoom)
    zoomed = page.evaluate("map.getZoom()")
    assert page.evaluate("root.scrollTop") == initial_scroll
    assert page.locator("#story").get_attribute("data-stage") == "0"
    page.mouse.wheel(0, 120)
    page.wait_for_function("z => map.getZoom() < z", arg=zoomed)
    assert page.evaluate("root.scrollTop") == initial_scroll
    assert page.locator("#story").get_attribute("data-stage") == "0"
    page.evaluate("map.stop()")
    page.evaluate("map.setZoom(map.getZoom()+1,{animate:false})")
    page.evaluate("polygons.getLayers()[0].openPopup()")
    page.wait_for_selector(".leaflet-popup-content")
    assert "VOX" in page.locator(".leaflet-popup-content").inner_text()
    before = page.evaluate("({center:map.getCenter(),zoom:map.getZoom(),id:L.stamp(map)})")
    page.locator("#steps").hover(position={"x": 100, "y": 350})
    page.mouse.wheel(0,800)
    page.wait_for_function("document.querySelector('#story').dataset.stage === '1'")
    assert page.locator("#title").inner_text() == "Espanyòmetre"
    assert "15" in page.locator(".leaflet-popup-content").inner_text()
    page.mouse.wheel(0,800)
    page.wait_for_function("document.querySelector('#story').dataset.stage === '2'")
    page.mouse.wheel(0,800)
    page.wait_for_function("document.querySelector('#story').dataset.stage === '3'")
    assert page.locator("#title").inner_text() == "Estranjòmetre"
    page.mouse.wheel(0,-800)
    page.wait_for_function("document.querySelector('#story').dataset.stage === '2'")
    page.locator("#nav button").first.click()
    page.wait_for_function("document.querySelector('#story').dataset.stage === '0'")
    assert "VOX" in page.locator(".leaflet-popup-content").inner_text()
    after = page.evaluate("({center:map.getCenter(),zoom:map.getZoom(),id:L.stamp(map)})")
    assert before == after, (before,after)
    assert page.locator(".leaflet-container").count() == 1

    search=page.locator("#search-input")
    search.fill("ca")
    assert page.locator("#suggestions").is_hidden()
    search.fill("cab")
    page.get_by_role("option",name="Cabanes Municipi · Alt Empordà").click()
    assert page.locator("#story").get_attribute("data-selection") == "municipality:17030"
    assert page.evaluate("polygons.getLayers().filter(l=>l.options.fillColor === '#ffffff').length") == 2
    assert page.locator(".map-clear-button").count() == 1
    assert "60,00%" in page.locator("#step-0 .chapter-stat").inner_text()
    page.mouse.move(1100,350)
    page.mouse.wheel(0,800)
    page.wait_for_function("document.querySelector('#story').dataset.stage === '1'")
    assert page.locator("#story").get_attribute("data-selection") == "municipality:17030"
    assert "15,00%" in page.locator("#step-1 .chapter-stat").inner_text()
    page.locator(".map-clear-button").click()
    assert page.locator("#story").get_attribute("data-selection") == ""
    assert search.input_value() == ""
    assert page.locator(".map-clear-button").count() == 0

    search.fill("alt emporda")
    page.get_by_role("option",name="Alt Empordà Comarca").click()
    assert page.locator("#story").get_attribute("data-selection") == "county:02"
    assert page.evaluate("polygons.getLayers().filter(l=>l.options.fillColor === '#ffffff').length") == 1
    assert "22,50%" in page.locator("#step-1 .chapter-stat").inner_text()
    page.locator("#search-clear").click()
    assert page.locator("#story").get_attribute("data-selection") == ""
    assert page.locator(".map-clear-button").count() == 0
    assert search.input_value() == ""

    # Double-click a visible municipal polygon, using the same selection as search.
    page.evaluate("map.closePopup(); map.fitBounds(polygons.getBounds(),{padding:[15,15],animate:false})")
    point = page.evaluate("""() => {
        const layer=polygons.getLayers().find(l=>l.feature.properties.ine==="17030");
        const p=map.latLngToContainerPoint(layer.getBounds().getCenter());
        const rect=map.getContainer().getBoundingClientRect();
        return {x:p.x+rect.left,y:p.y+rect.top};
    }""")
    page.mouse.dblclick(point["x"],point["y"])
    page.wait_for_function("document.querySelector('#story').dataset.selection === 'municipality:17030'")
    assert search.input_value() == "Cabanes"
    assert page.locator(".map-clear-button").count() == 1
    assert page.evaluate("polygons.getLayers().filter(l=>l.options.fillColor === '#ffffff').length") == 2
    assert "15,00%" in page.locator("#step-1 .chapter-stat").inner_text()
    page.locator("#search-clear").click()
    assert page.locator("#story").get_attribute("data-selection") == ""

def search_fixture():
    geo, territory, election, population = fixture()
    for ine,name,county,code,offset,rest in [
        ("17031","Figueres","Alt Empordà","02",.18,30),
        ("17032","Olot","Garrotxa","19",.36,40),
    ]:
        feature=copy.deepcopy(geo["features"][0])
        feature["properties"].update(ine=ine,municipality=name,county=county,county_code=code)
        for point in feature["geometry"]["coordinates"][0]:
            point[0]+=offset
        geo["features"].append(feature)
        for frame_name, frame in [("territory",territory),("election",election),("population",population)]:
            row=frame.iloc[0].copy()
            row["ine"],row["municipality"],row["county"],row["county_code"]=ine,name,county,code
            if frame_name=="population":
                row["born_rest_spain"],row["pct_born_rest_spain"]=rest,float(rest)
                row["born_catalonia"],row["pct_born_catalonia"]=80-rest,float(80-rest)
            frame.loc[len(frame)] = row
    return geo,territory,election,population

def check_variant(browser):
    geo, *_ = search_fixture()
    labels = {**LABELS, "ancestry": "Ascendents (estimació)",
              "parents0": "0 progenitors", "parents1": "1 progenitor", "parents2": "2 progenitors"}
    values = dict(zip(labels, [0.1, 0.2, 0.3, -0.1, 0.2, -0.6, 0.35, 0.75], strict=True))
    local = pd.DataFrame([{"ine": feature["properties"]["ine"], **values} for feature in geo["features"]])
    payload = adjusted_story(geo, local, values, labels=labels)
    fold_story_alternatives(payload, 4, "Ascendents (G1+G2)", {k: labels[k] for k in ("parents0","parents1","parents2")})
    payload["storageKey"] = "browser-test-correlation-map"
    # Same-origin srcdoc with the permissions of Streamlit's iframe.
    wrapper = '<iframe style="width: 1190px;height:780px;border:0" sandbox="allow-scripts allow-same-origin" srcdoc="' + escape(story_html(payload), quote=True) + '"></iframe>'
    page = browser.new_page(viewport={"width":1200,"height":800}, reduced_motion="reduce")
    page.route("https://maps.test/story", lambda route: route.fulfill(status=200, body=wrapper, content_type="text/html; charset=utf-8"))
    prepare_page(page)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("https://maps.test/story", wait_until="load")
    page.locator("iframe").wait_for()
    frame = page.frames[1]
    frame.wait_for_function("document.querySelector('#story').dataset.stage==='0'")
    assert frame.locator("#nav button").count() == 5
    frame.locator("#nav button").nth(4).click()
    frame.wait_for_function("document.querySelector('#story').dataset.stage==='4'")
    frame.evaluate("window.testMap = map; window.testZoom = map.getZoom(); window.testScroll = root.scrollTop;")
    control = frame.get_by_label("Progenitors nascuts a la resta d’Espanya")
    for option in ("0 progenitors", "1 progenitor", "2 progenitors"):
        control.select_option(label=option)
        assert frame.locator("#story").get_attribute("data-stage") == "4"
        assert frame.locator("#title").inner_text() == option
        assert frame.evaluate("window.testMap === map && window.testZoom === map.getZoom() && window.testScroll === root.scrollTop")
    assert "+0,750" in frame.locator("#step-4 .chapter-stat").inner_text()
    page.reload(wait_until="load")
    frame = page.frames[1]
    frame.wait_for_function("document.querySelector('#story').dataset.stage==='4'")
    assert frame.get_by_label("Progenitors nascuts a la resta d’Espanya").input_value() == "parents2"
    assert frame.locator("#title").inner_text() == "2 progenitors"
    assert not errors, errors
    page.close()


def check_combined_origin(browser):
    geo, *_ = search_fixture()
    labels = {"native": "Nascuts a Catalunya", "abroad": "A l’estranger", "delta_r": "Diferència",
              "ancestry": "Ascendents", "rest": "Nascuts a la resta"}
    values = dict(zip(labels, [0.1, 0.2, 0.3, -0.1, 0.45], strict=True))
    local = pd.DataFrame([{"ine": f["properties"]["ine"], **values} for f in geo["features"]])
    payload = adjusted_story(geo, local, values, labels=labels)
    fold_story_alternatives(payload, 3, "Ascendents", {"rest": labels["rest"]})
    ids = [f["properties"]["ine"] for f in geo["features"]]
    election = pd.DataFrame({"ine": ids, "valid": 100, "group_votes": 30})
    shares = pd.DataFrame({"g012": 40., "base": 25., "rest": 15.}, index=ids)
    attach_vote_scenarios(payload, 3, election, shares)
    stage = payload["chapters"][3]
    stage.update(fixedTitle="Mapa de naixement i ascendència", selectorLabel="Població comparada",
                 methodology={"disclaimer": "Correlació no implica causalitat.",
                              "paragraphs": ["Pearson sobre municipis."],
                              "links": [{"label": "Idescat", "url": "https://www.idescat.cat/"}]})
    payload["storageKey"] = "browser-combined-v2"
    payload["previousStorage"] = {"key": "browser-combined-v1", "stages": [0, 3, 1, 2, 3],
                                  "variantStage": 3, "variantFrom": 4,
                                  "birthStage": 1, "birthVariant": "rest"}
    wrapper = '<iframe style="width: 1190px;height:780px;border:0" sandbox="allow-scripts allow-same-origin" srcdoc="' + escape(story_html(payload), quote=True) + '"></iframe>'
    page = browser.new_page(viewport={"width":1200,"height":800}, reduced_motion="reduce")
    page.route("https://maps.test/combined", lambda route: route.fulfill(status=200, body=wrapper, content_type="text/html; charset=utf-8"))
    page.add_init_script("if (!sessionStorage.getItem('browser-combined-v1')) sessionStorage.setItem('browser-combined-v1', JSON.stringify({stage:1}));")
    prepare_page(page)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("https://maps.test/combined", wait_until="load")
    frame = page.frames[1]
    frame.wait_for_function("document.querySelector('#story').dataset.stage==='3'")
    select = frame.get_by_label("Població comparada")
    assert select.input_value() == "rest"
    assert frame.locator("#title").inner_text() == stage["fixedTitle"]
    assert "+0,450" in frame.locator("#step-3 .chapter-stat").inner_text()
    assert select.locator("option").all_text_contents() == ["Ascendents", "Nascuts a la resta"]
    assert frame.locator("#nav button").nth(1).get_attribute("aria-label") == "A l’estranger"
    select.select_option("base")
    assert frame.locator("#story").get_attribute("data-stage") == "3"
    assert frame.locator("#title").inner_text() == stage["fixedTitle"]
    assert "-0,100" in frame.locator("#step-3 .chapter-stat").inner_text()
    frame.get_by_text("Fonts, càlculs i límits").click()
    assert frame.get_by_role("link",name="Idescat").is_visible()
    page.reload(wait_until="load")
    frame = page.frames[1]
    frame.wait_for_function("document.querySelector('#story').dataset.stage==='3'")
    assert frame.get_by_label("Població comparada").input_value() == "base"
    before = frame.evaluate("({id:L.stamp(map),zoom:map.getZoom(),stage:active})")
    frame.get_by_role("button", name="Escenari de vot").click()
    stat = frame.locator("#step-3 .chapter-stat")
    assert "30 %" in stat.inner_text()
    assert frame.get_by_label("Grup simulat").input_value() == "g012"
    frame.get_by_label("Diferència de suport que suposem").select_option("4")
    assert "42 %" in stat.inner_text()
    assert frame.locator("#upper").inner_text() == "100%"
    assert before == frame.evaluate("({id:L.stamp(map),zoom:map.getZoom(),stage:active})")
    frame.evaluate("polygons.getLayers()[0].openPopup()")
    assert "Rang compatible" in frame.locator(".leaflet-popup-content").inner_text()
    page.reload(wait_until="load")
    frame = page.frames[1]
    frame.wait_for_function("document.querySelector('#story').dataset.stage==='3'")
    assert frame.get_by_label("Diferència de suport que suposem").input_value() == "4"
    frame.get_by_role("button", name="Correlació", exact=True).click()
    assert "-0,100" in frame.locator("#step-3 .chapter-stat").inner_text()
    assert not errors, errors
    page.close()


with TemporaryDirectory() as tmp:
    path=Path(tmp)/"story.html"
    path.write_text(story_html(build_story(*search_fixture(),relative=False)),encoding="utf-8")
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=environ.get("CHROME_EXECUTABLE") or None)
        if "--variants-only" not in sys.argv:
            page=browser.new_page(viewport={"width":1200,"height":780})
            prepare_page(page)
            errors=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.goto(path.as_uri(),wait_until="load")
            check(page)
            assert not errors, errors
        check_variant(browser)
        check_combined_origin(browser)
        browser.close()
print("Scrollytelling: variants in place and restored after iframe reload")
