"""Browser regression test: run with python tests/browser_story.py."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_story import fixture
import copy
from feixistometre.story import build_story, story_html
from playwright.sync_api import sync_playwright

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

with TemporaryDirectory() as tmp:
    path=Path(tmp)/"story.html"
    path.write_text(story_html(build_story(*search_fixture(),relative=False)),encoding="utf-8")
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1200,"height":780})
        page.route("https://tile.openstreetmap.org/**",lambda route:route.abort())
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(path.as_uri(),wait_until="load")
        check(page)
        assert not errors, errors
        browser.close()
print("Scrollytelling: four stages, reverse scroll, popup and viewport preservation OK")
