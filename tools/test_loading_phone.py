"""Offline checks for interrupted and slow loads. Uses invented inputs only."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright
from test_late_history import chart

WEB = Path(__file__).resolve().parents[1] / 'web'
DAY = datetime(2026, 12, 25, 20, tzinfo=timezone.utc)
BASE = 'http://127.0.0.1:7067'
PORTS = dict(spots=[], ports=[dict(n='Demo Bay', lat=32.67, lon=-117.6, tide=['9999999','Demo'])], boundary=[])


def make(br, saved=False):
    page = br.new_page(viewport={'width': 390, 'height': 844}, service_workers='block', timezone_id='America/Los_Angeles')
    page.clock.set_fixed_time(DAY)
    page.add_init_script("""localStorage.setItem('sfc.test','1');
        window.finds = [];
        Object.defineProperty(navigator,'geolocation',{value:{
          watchPosition:(ok,fail)=>finds.push({ok,fail}), clearWatch:()=>{},
          getCurrentPosition:(ok,fail)=>fail({code:3})}});
    """ + ("localStorage.setItem('sfc.portSet','1')" if saved else ''))
    pending = {}
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))

    def serve(r):
        url = urlsplit(r.request.url)
        if url.netloc != urlsplit(BASE).netloc:
            return r.abort()
        name = url.path.lstrip('/') or 'index.html'
        if name in ['data/'+f+'.json' for f in ('spots','app','chart','tides','landings','bait')]:
            pending.setdefault(name[5:-5], []).append(r)
            return
        file = WEB / name
        if not name.startswith('data/') and file.is_file() and file.resolve().is_relative_to(WEB.resolve()):
            return r.fulfill(path=file)
        return r.fulfill(status=404, json={})

    page.route('**/*',serve)
    page.goto(BASE+'/',wait_until='domcontentloaded')
    def finish(key, value=None):
        for _ in range(90):
            if pending.get(key):
                break
            page.wait_for_timeout(50)
        assert pending.get(key), (key, list(pending), errors)
        for route in pending.pop(key):
            if value is None:
                route.abort()
            else:
                route.fulfill(json=value)
    return page, finish, pending, errors



def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page, finish, pending, errors = make(browser)
        expect(page.locator('#line')).to_contain_text('Loading harbors', timeout=4000)
        finish('spots', PORTS)
        page.locator('button[data-i="0"]').first.click(timeout=4500)
        assert page.locator('#planPort option:checked').inner_text() == 'Demo Bay'
        assert 'Harbor saved.' in page.locator('#departureNote').text_content()
        finish('app', chart())
        page.wait_for_selector('body[data-ready="1"]', timeout=5000)
        page.wait_for_function("document.querySelector('#line').textContent.includes('Checking the next tide')")
        assert 'Satellite blend' in page.locator('#line').text_content()
        assert 'Dec 25' in page.locator('#line').text_content()
        assert page.locator('#departureNote').is_hidden()
        assert page.locator('#planPort').input_value() == '0'
        page.evaluate("document.querySelector('[data-go=plan]').click()")
        page.get_by_text('Checking tides, bait and fish counts…', exact=True).wait_for(timeout=4000)
        finish('bait')
        page.get_by_text('Bait report didn’t load', exact=True).wait_for(timeout=4500)
        assert 'Checking tides…' in page.locator('body').inner_text()
        assert 'Checking fish counts…' in page.locator('body').inner_text()
        finish('landings')
        page.get_by_text('Counts didn’t load', exact=True).wait_for(timeout=4500)
        page.evaluate("document.querySelector('#planGo').click()")
        expect(page.locator('#planOut')).to_contain_text('Checking fishing areas', timeout=4000)
        assert 'warning' in page.locator('#planOut').text_content().lower()
        finish('tides')
        page.get_by_text('Tides didn’t load',exact=True).first.wait_for(timeout=4500)
        assert not errors, errors
        print('PASS early harbor, mixed report states, Plan warnings, tide and satellite date')
        page.wait_for_timeout(250)
        page.close()

        page, finish, pending, errors = make(browser, True)
        finish('spots', PORTS)
        finish('app')
        finish('app')  # chart loader asks again after the early request failed
        expect(page.locator('#line')).to_contain_text('Still loading the chart', timeout=7000)
        finish('chart')
        expect(page.locator('#line')).to_contain_text('and chart didn’t load', timeout=5000)
        for key in list(pending):
            finish(key)
        assert not errors, errors
        print('PASS chart pending then cut')
        page.wait_for_timeout(250)
        page.close()

        page, finish, pending, errors = make(browser)
        finish('spots', PORTS)
        finish('app', chart())
        page.wait_for_selector('body[data-ready="1"]', timeout=5000)
        assert page.locator('#planPort').input_value() == ''
        page.evaluate("document.querySelector('#planGo').click()")
        assert 'Choose your departure harbor.' in page.locator('#planOut').text_content()
        assert 'Choose a departure harbor before printing.' in page.locator('#departureNote').text_content()
        page.locator('#planPort').evaluate("el => {el.value='0'; el.dispatchEvent(new Event('change'))}")
        assert page.locator('#departureNote').is_hidden()
        for key in list(pending):
            finish(key)
        assert not errors, errors
        print('PASS no silent default and explicit first harbor')
        page.wait_for_timeout(250)
        page.close()

        page, finish, pending, errors = make(browser)
        finish('spots')
        page.wait_for_timeout(250)
        if pending.get('spots'):
            finish('spots')
        expect(page.locator('#line')).to_contain_text('Harbors didn’t load', timeout=4000)
        assert page.locator('#homeRetry').is_visible()
        finish('app', chart())
        page.evaluate("document.querySelector('#btnLocate').click()")
        page.wait_for_timeout(2750)
        assert not page.locator('#locateNote').evaluate('el => el.hidden')
        page.evaluate("document.querySelector('#btnLocate').click()")
        assert page.locator('#locateNote').evaluate('el => el.hidden')
        page.evaluate("document.querySelector('#btnLocate').click(); finds[1].fail({code:1})")
        page.evaluate("document.querySelector('#locTry').click()")
        assert 'Still looking' in page.locator('#locateNote').text_content()
        page.evaluate("finds[0].fail({code:2})")
        assert 'Still looking' in page.locator('#locateNote').text_content()
        page.evaluate("finds[2].fail({code:2})")
        assert page.locator('#locateNote').evaluate('el => el.hidden')
        if pending.get('chart'):
            finish('chart')
        assert not errors, errors
        print('PASS cut harbor load, retry, active location and cancellation')
        page.wait_for_timeout(250)
        page.close()
        browser.close()


if __name__ == '__main__':
    run()
