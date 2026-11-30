"""Browser regression test: run with python tests/browser_story.py."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_story import fixture
from feixistometre.story import build_story, story_html
from playwright.sync_api import sync_playwright

def check(page):
    page.wait_for_function("document.querySelector('#story').dataset.stage === '0'")
    page.evaluate("map.setZoom(map.getZoom()+1)")
    page.evaluate("polygons.getLayers()[0].openPopup()")
    page.wait_for_selector(".leaflet-popup-content")
    assert "VOX" in page.locator(".leaflet-popup-content").inner_text()
    before = page.evaluate("({center:map.getCenter(),zoom:map.getZoom(),id:L.stamp(map)})")
    page.mouse.move(350,350)
    page.mouse.wheel(800,800)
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

with TemporaryDirectory() as tmp:
    path=Path(tmp)/"story.html"
    path.write_text(story_html(build_story(*fixture(),relative=False)),encoding="utf-8")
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
