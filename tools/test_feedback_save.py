"""Feedback must survive refused storage, and a delayed result must not clear new work."""
import asyncio
import json
import sys

from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SETUP = """() => {
    const put = Storage.prototype.setItem;
    window.refuse = true;
    window.blocked = 0;
    Storage.prototype.setItem = function(k, v) {
        if (k === 'sfc.fbQueue' && refuse) {
            ++window.blocked;
            throw new DOMException('Test refusal', 'QuotaExceededError');
        }
        return put.call(this, k, v);
    };
    window.connected = false;
    Object.defineProperty(navigator, 'onLine', {get: () => window.connected});
    const read = window.fetch.bind(window);
    window.fetch = (url, options) => {
        if (options && options.method === 'POST') {
            if (!['Earlier message', 'First window'].includes(JSON.parse(options.body).message)) throw Error('unexpected message');
            if (!window.connected) throw Error('unexpected post');
            return new Promise(resolve => {
                window.complete = ok => resolve(new Response(JSON.stringify({success:ok}), {status:ok ? 200 : 500}));
            });
        }
        return read(url, options);
    };
}"""
DRAFT = "JSON.parse(localStorage.getItem('sfc.fbDraft'))"
QUEUE = "JSON.parse(localStorage.getItem('sfc.fbQueue')) || []"


async def run():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                        is_mobile=True, has_touch=True, service_workers="block")
        await ctx.route("**/*", lambda r: r.continue_() if r.request.method == "GET" and
                        r.request.url.startswith(BASE) else r.abort())
        seed = {"test": 1, "tipsSeen": 1, "portSet": 1, "ver": "9.9.9"}
        await ctx.add_init_script("for (const [k,v] of Object.entries(" + json.dumps(seed) +
                                  ")) localStorage.setItem('sfc.'+k, JSON.stringify(v));(" + SETUP + ")()")
        pg = await ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        await pg.clock.set_system_time(1797020100)
        await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1']")
        await pg.wait_for_timeout(2500)

        async def draft(text):
            await pg.evaluate("document.querySelector('[data-fb]').click()")
            await pg.fill("#fbText", text)

        async def intact(text):
            assert await pg.is_visible("#fbForm") and await pg.input_value("#fbText") == text
            assert await pg.evaluate(DRAFT) == {"text": text}
            assert await pg.is_enabled("#fbSend")

        await draft("Test idea")
        await pg.click("#fbSend")
        await pg.wait_for_timeout(250)
        assert await pg.evaluate("blocked === 1")
        assert await pg.evaluate(QUEUE) == []
        await intact("Test idea")
        assert await pg.is_visible("#toast") and "try again" in (await pg.inner_text("#toast")).lower()
        await pg.screenshot(path="/tmp/feedback-refused.png")
        print("PASS refused queue preserves draft and allows retry")
        await pg.evaluate("window.refuse = false")
        await pg.click("#fbSend")
        await pg.wait_for_selector("#fbForm", state="hidden")
        q = await pg.evaluate(QUEUE)
        assert len(q) == 1 and q[0]["message"] == "Test idea"
        assert await pg.evaluate(DRAFT) is None
        print("PASS manual retry queues exactly one copy")

        for outcome in ("sent", "refused", "queued"):
            await draft("Earlier message")
            await pg.evaluate("""refusal => {
                window.complete = null;
                window.connected = true;
                window.refuse = refusal;
            }""", outcome == "refused")
            await pg.click("#fbSend")
            assert await pg.evaluate("typeof complete === 'function'")
            await pg.click("#fbClose")
            await draft("New work")
            assert await pg.is_disabled("#fbSend")
            await pg.evaluate("ok => complete(ok)", outcome == "sent")
            await pg.wait_for_timeout(300)
            await intact("New work")
            actual = await pg.evaluate(QUEUE)
            if outcome == "queued":
                assert actual[:-1] == q and actual[-1]["message"] == "Earlier message"
            else:
                assert actual == q
            if outcome == "refused":
                assert await pg.evaluate("blocked === 2")
                assert "earlier message" in await pg.inner_text("#toast")
            await pg.click("#fbClose")
            await pg.evaluate("document.querySelector('[data-fb]').click()")
            await intact("New work")
            await pg.click("#fbClose")
            print("PASS newer draft survives late result", outcome)
        await draft("First window")
        await pg.evaluate("window.complete = null")
        await pg.click("#fbSend")
        peer = await ctx.new_page()
        await peer.goto(BASE + "index.html", wait_until="domcontentloaded")
        await peer.wait_for_selector("body[data-ready='1']")
        await peer.evaluate("document.querySelector('[data-fb]').click()")
        await peer.fill("#fbText", "Second window")
        await pg.evaluate("complete(true)")
        await pg.wait_for_selector("#fbForm", state="hidden")
        assert await peer.evaluate(DRAFT) == {"text": "Second window"}
        await peer.click("#fbClose")
        await peer.evaluate("document.querySelector('[data-fb]').click()")
        assert await peer.input_value("#fbText") == "Second window"
        print("PASS sending in one window leaves another draft intact")
        await draft("First window")
        await pg.evaluate("window.complete = null")
        await pg.click("#fbSend")
        await pg.click("#fbClose")
        spaced = " First window "
        await peer.fill("#fbText", spaced)
        await pg.evaluate("document.querySelector('[data-fb]').click()")
        assert await pg.input_value("#fbText") == spaced and await pg.is_disabled("#fbSend")
        await pg.evaluate("complete(true)")
        await pg.locator("#fbSend:enabled").wait_for(state="visible", timeout=5000)
        await intact(spaced)
        print("PASS reopened draft preserves peer edits to outer spaces")
        assert not errors, errors
        await browser.close()


if __name__ == "__main__":
    asyncio.run(run())
