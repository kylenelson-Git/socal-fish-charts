"""Test helper: serve data/app.json as if it were built just now, so tests that read the Temps bar or the header aren't
thrown by the committed copy's age (the app says "This chart is 30 hours old" for an old file, by design)."""
import datetime as dt, json

async def fresh_data(ctx):
    async def app_json(route):
        r = await route.fetch(); d = await r.json()
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"); d["built"] = d["asof"] = now; d["heads"] = []
        await route.fulfill(response=r, body=json.dumps(d), headers={**r.headers, "content-type": "application/json"})
    await ctx.route("**/data/app.json*", app_json)
