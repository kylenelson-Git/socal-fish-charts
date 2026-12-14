// One tick end to end with every request faked (requirement W1 to W11): node --test data-timer/test/
import test from 'node:test';
import assert from 'node:assert/strict';
import { tick } from '../src/tick.js';
import { STAMPS_URL, UA, LISTINGS, listingUrl, API_VERSION } from '../src/decide.js';

const MIN = 60e3;
const iso = ms => new Date(ms).toISOString().slice(0, 16) + 'Z';
const AT = (hhmm) => Date.parse(`2026-12-13T${hhmm}:00Z`);
const RUNS = 'https://api.github.com/repos/kylenelson-Git/socal-fish-charts/actions/workflows/daily.yml/runs?per_page=10';
const DISPATCH = 'https://api.github.com/repos/kylenelson-Git/socal-fish-charts/actions/workflows/daily.yml/dispatches';
const CW = listingUrl('coastwatch.noaa.gov', LISTINGS['coastwatch.noaa.gov']);
const PFEG = listingUrl('coastwatch.pfeg.noaa.gov', LISTINGS['coastwatch.pfeg.noaa.gov']);
const SAT = { jplMURSST41: '2026-12-11T09:00:00Z', erdMWchla1day: '2026-12-11T12:00:00Z', noaacwLEOACSPOSSTL3SnrtCDaily: '2026-12-12T12:00:00Z' };

function stampAt(now, q, h, f, extra = {}) {
  return JSON.stringify({ v: 1, built: iso(now - Math.min(q, h, f) * MIN + 4 * MIN), lane: 'quick', by: 'timer',
    lanes: { quick: iso(now - q * MIN), hourly: iso(now - h * MIN), full: iso(now - f * MIN) }, timer: iso(now - q * MIN), sat: SAT, ...extra });
}
const listingCsv = rows => 'datasetID,maxTime\n,UTC\n' + Object.entries(rows).map(([k, v]) => `${k},${v}`).join('\n') + '\n';
const runsJson = statuses => JSON.stringify({ total_count: statuses.length, workflow_runs: statuses.map((s, i) => ({ id: 900 + i, status: s, event: 'schedule', name: 'Daily data and deploy' })) });

// A fake network: routes[url] is a body string, {status, body, headers}, a function, or 'hang' (never answers until aborted)
function net(routes) {
  const calls = [];
  const fetch = async (url, init = {}) => {
    calls.push({ url, init });
    const base = url.startsWith(STAMPS_URL) ? STAMPS_URL : url;
    let r = routes[base];
    if (typeof r === 'function') r = r(url, init);
    if (r === undefined) throw new TypeError('no route (test): ' + url);
    if (r === 'down') throw new TypeError('fetch failed');
    if (r === 'hang') return new Promise((_, rej) => init.signal?.addEventListener('abort', () => rej(init.signal.reason)));
    if (typeof r === 'string') r = { status: 200, body: r };
    return new Response([204, 304].includes(r.status) ? null : (r.body ?? ''), { status: r.status, headers: r.headers || {} });
  };
  return { fetch, calls };
}
const run = (now, routes, opts = {}) => {
  const n = net(routes);
  return tick({ now, scheduled: now, token: 'token' in opts ? opts.token : 'ghp_test', fetch: n.fetch, timeouts: { stamp: 200, noaa: 200, github: 200 } })
    .then(line => ({ line, calls: n.calls, dispatched: n.calls.filter(c => c.url === DISPATCH) }));
};
const idle = { [RUNS]: runsJson(['completed', 'completed']), [DISPATCH]: { status: 204 } };

test('W1/W2: nothing due: one line saying so, and only the stamp was asked', async () => {
  const now = AT('21:10');
  const r = await run(now, { [STAMPS_URL]: stampAt(now, 10, 30, 70) });
  assert.equal(r.line.split('\n').length, 1);
  assert.match(r.line, /^nothing due: quick 10 min ago, hourly 30, full 70 \| asked: stamps 200$/);
  assert.equal(r.calls.length, 1);
  assert.match(r.calls[0].url, /stamps\.json\?t=\d+$/);   // a new address every tick, so no cache answers with an old stamp
});

test('W2/W11: quick due: GitHub asked once, one dispatch with the lane, the tick and why; headers as GitHub asks', async () => {
  const now = AT('21:20');
  const r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 40, 80), ...idle });
  assert.match(r.line, /^started quick: quick 20 min ago \| asked: stamps 200, github runs 200, dispatch 204$/);
  assert.equal(r.dispatched.length, 1);
  const body = JSON.parse(r.dispatched[0].init.body);
  assert.deepEqual(body, { ref: 'main', inputs: { lane: 'quick', asked: '2026-12-13T21:20Z', why: 'quick 20 min ago' } });
  for (const c of r.calls.filter(c => c.url.startsWith('https://api.github.com/'))) {
    assert.equal(c.init.headers['User-Agent'], UA);
    assert.equal(c.init.headers['X-GitHub-Api-Version'], API_VERSION);
    assert.equal(c.init.headers.Authorization, 'Bearer ghp_test');
    assert.equal(c.init.headers.Accept, 'application/vnd.github+json');
  }
  assert.ok(r.calls.length <= 5);
});

test('W2: hourly and full lanes are sent as the biggest lane due, with every reason', async () => {
  let now = AT('21:20');
  let r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 60, 80), ...idle });
  assert.match(r.line, /^started hourly: hourly 60 min ago, quick 20 min ago \|/);
  assert.equal(JSON.parse(r.dispatched[0].init.body).inputs.lane, 'hourly');
  now = AT('21:40');
  r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 60, 180), ...idle });
  assert.equal(JSON.parse(r.dispatched[0].init.body).inputs.lane, 'full');
  assert.match(r.line, /^started full: full 180 min ago, hourly 60 min ago, quick 20 min ago \|/);
});

test('W1: a 200 answer with the run\'s id puts the id in the line', async () => {
  const now = AT('21:20');
  const r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 40, 80), [RUNS]: runsJson(['completed']), [DISPATCH]: { status: 200, body: JSON.stringify({ workflow_run_id: 4242 }) } });
  assert.match(r.line, /^started quick \(run 4242\): /);
});

test('W3: at :00 and :30 the two listings are asked (user agent included); a newer day starts the full lane', async () => {
  const now = AT('21:30');
  const routes = { [STAMPS_URL]: stampAt(now, 10, 30, 70), ...idle,
    [CW]: listingCsv({ noaacwLEOACSPOSSTL3SnrtCDaily: '2026-12-13T12:00:00Z' }), [PFEG]: listingCsv({ jplMURSST41: '2026-12-11T09:00:00Z' }) };
  const r = await run(now, routes);
  const noaa = r.calls.filter(c => c.url.includes('noaa.gov'));
  assert.deepEqual(noaa.map(c => c.url).sort(), [CW, PFEG]);
  for (const c of noaa) assert.equal(c.init.headers['User-Agent'], UA);
  assert.equal(JSON.parse(r.dispatched[0].init.body).inputs.lane, 'full');
  assert.match(r.line, /^started full: NOAA posted noaacwLEOACSPOSSTL3SnrtCDaily 2026-12-13T12:00Z \(the site has 2026-12-12T12:00Z\) \| asked: stamps 200, github runs 200, coastwatch\.noaa\.gov 200, coastwatch\.pfeg\.noaa\.gov 200, dispatch 204$/);
});

test('W3: other ticks never ask NOAA; nothing newer starts nothing; a newer day within 50 min of the last full build waits', async () => {
  let now = AT('21:10');
  let r = await run(now, { [STAMPS_URL]: stampAt(now, 10, 30, 70), ...idle });
  assert.equal(r.calls.filter(c => c.url.includes('noaa.gov')).length, 0);
  now = AT('22:00');
  const same = { [CW]: listingCsv({ noaacwLEOACSPOSSTL3SnrtCDaily: '2026-12-12T12:00:00Z' }), [PFEG]: listingCsv(SAT) };
  r = await run(now, { [STAMPS_URL]: stampAt(now, 10, 30, 70), ...idle, ...same });
  assert.match(r.line, /^nothing due: quick 10 min ago, hourly 30, full 70 \|/);
  assert.equal(r.dispatched.length, 0);
  const newer = { [CW]: listingCsv({ noaacwLEOACSPOSSTL3SnrtCDaily: '2026-12-13T12:00:00Z' }), [PFEG]: listingCsv(SAT) };
  r = await run(now, { [STAMPS_URL]: stampAt(now, 10, 30, 40), ...idle, ...newer });
  assert.equal(r.dispatched.length, 0);
  assert.match(r.line, /^nothing due: quick 10 min ago, hourly 30, full 40; NOAA posted noaacwLEOACSPOSSTL3SnrtCDaily 2026-12-13T12:00Z: a full build once the last one is 50 min old \|/);
});

test('W4: no token: a dry run, the same decision, GitHub never called, nothing started; NOAA still asked at :00 and :30', async () => {
  const now = AT('22:00');
  const r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 40, 80), [CW]: listingCsv({}), [PFEG]: listingCsv(SAT) }, { token: undefined });
  assert.match(r.line, /^dry run: would start quick: quick 20 min ago \| asked: stamps 200, coastwatch\.noaa\.gov 200, coastwatch\.pfeg\.noaa\.gov 200$/);
  assert.equal(r.calls.filter(c => c.url.includes('github.com')).length, 0);
  const r2 = await run(now, { [STAMPS_URL]: stampAt(now, 20, 40, 80), [CW]: listingCsv({}), [PFEG]: listingCsv(SAT) }, { token: '' });
  assert.match(r2.line, /^dry run: would start quick/);
});

test('W5: the token refused (401, or 403 that is not a rate limit): one line, no dispatch, no second try', async () => {
  const now = AT('21:20');
  for (const [status, body] of [[401, '{"message":"Bad credentials"}'], [403, '{"message":"Resource not accessible by personal access token"}']]) {
    const r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 40, 80), [RUNS]: { status, body }, [DISPATCH]: { status: 204 } });
    assert.equal(r.dispatched.length, 0);
    assert.equal(r.calls.filter(c => c.url === RUNS).length, 1);
    assert.match(r.line, new RegExp(`^not started: GitHub refused the token \\(HTTP ${status}\\)`));
    assert.match(r.line, /expired or been revoked/);
  }
  const r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 40, 80), [RUNS]: runsJson(['completed']), [DISPATCH]: { status: 401, body: '{}' } });
  assert.equal(r.dispatched.length, 1);
  assert.match(r.line, /^not started: GitHub refused the token \(HTTP 401\)/);
});

test('W6: a rate limit, a GitHub error, no answer, or the inputs refused: one line, nothing started, next tick decides again', async () => {
  const now = AT('21:20');
  const base = { [STAMPS_URL]: stampAt(now, 20, 40, 80), [DISPATCH]: { status: 204 } };
  let r = await run(now, { ...base, [RUNS]: { status: 403, body: '{"message":"API rate limit exceeded"}', headers: { 'x-ratelimit-remaining': '0', 'x-ratelimit-reset': String(Math.floor(now / 1000) + 600) } } });
  assert.equal(r.dispatched.length, 0);
  assert.match(r.line, /^not started: GitHub's rate limit \(HTTP 403\), until 21:30Z/);
  r = await run(now, { ...base, [RUNS]: { status: 429, body: '', headers: { 'retry-after': '60' } } });
  assert.match(r.line, /^not started: GitHub's rate limit \(HTTP 429\)/);
  r = await run(now, { ...base, [RUNS]: { status: 502, body: 'bad gateway' } });
  assert.match(r.line, /^not started: GitHub answered HTTP 502 to the run list; the next tick decides again/);
  r = await run(now, { ...base, [RUNS]: 'down' });
  assert.match(r.line, /^not started: GitHub didn't answer \(the run list: no answer\); the next tick decides again/);
  r = await run(now, { ...base, [RUNS]: 'hang' });
  assert.match(r.line, /^not started: GitHub didn't answer \(the run list: timed out\)/);
  r = await run(now, { ...base, [RUNS]: runsJson(['completed']), [DISPATCH]: { status: 422, body: '{"message":"Unexpected inputs provided"}' } });
  assert.match(r.line, /^not started: GitHub refused the inputs \(HTTP 422\): daily\.yml on main may not have the lane input yet/);
});

test('W7: a build already queued or running: wait, without asking NOAA or starting anything', async () => {
  const now = AT('21:30');
  for (const s of ['in_progress', 'pending', 'queued']) {
    const r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 40, 80), [RUNS]: runsJson(['completed', s]), [DISPATCH]: { status: 204 } });
    assert.equal(r.dispatched.length, 0);
    assert.equal(r.calls.filter(c => c.url.includes('noaa.gov')).length, 0);
    assert.match(r.line, new RegExp(`^waiting: run 901 is ${s}; quick due \\(quick 20 min ago\\) \\| asked: stamps 200, github runs 200$`));
  }
});

test('W8: a NOAA listing that is down, slow or garbled counts as nothing known; the time rules still apply', async () => {
  const now = AT('22:00');
  const r = await run(now, { [STAMPS_URL]: stampAt(now, 20, 40, 80), ...idle, [CW]: 'hang', [PFEG]: { status: 500, body: 'Internal error' } });
  assert.equal(JSON.parse(r.dispatched[0].init.body).inputs.lane, 'quick');
  assert.match(r.line, /^started quick: quick 20 min ago \| asked: stamps 200, github runs 200, coastwatch\.noaa\.gov timed out, coastwatch\.pfeg\.noaa\.gov 500, dispatch 204$/);
  const r2 = await run(now, { [STAMPS_URL]: stampAt(now, 10, 30, 70), ...idle, [CW]: 'down', [PFEG]: '<html>oops</html>' });
  assert.equal(r2.dispatched.length, 0);
  assert.match(r2.line, /coastwatch\.noaa\.gov no answer, coastwatch\.pfeg\.noaa\.gov 200$/);
});

test('W10: the stamp missing or unreadable: a full build only on the :00 tick, nothing at other ticks', async () => {
  let r = await run(AT('21:10'), { [STAMPS_URL]: { status: 404, body: 'Not Found' }, ...idle });
  assert.equal(r.calls.length, 1);
  assert.match(r.line, /^nothing started: the stamp file is missing \(HTTP 404\); a full build at the next :00 tick \| asked: stamps 404$/);
  r = await run(AT('22:00'), { [STAMPS_URL]: { status: 200, body: '' }, ...idle });
  assert.equal(JSON.parse(r.dispatched[0].init.body).inputs.lane, 'full');
  assert.match(r.line, /^started full: the stamp file is unreadable \(not JSON\): a full build on the hour \|/);
  r = await run(AT('22:00'), { [STAMPS_URL]: 'hang', ...idle }, { token: undefined });
  assert.match(r.line, /^dry run: would start full: the stamp file is unreadable \(timed out\): a full build on the hour \| asked: stamps timed out$/);
});

test('W10: an old stamp: lanes due as usual, and the line says how long since a build last published', async () => {
  const now = AT('21:20');
  const r = await run(now, { [STAMPS_URL]: stampAt(now, 200, 200, 200), ...idle });
  assert.match(r.line, /^started full: full 200 min ago, hourly 200 min ago, quick 200 min ago; no build has published for 3 h 16 min \|/);
  const r2 = await run(now, { [STAMPS_URL]: stampAt(now, 150, 150, 150), ...idle });
  assert.match(r2.line, /^started hourly: hourly 150 min ago, quick 150 min ago; no build has published for 2 h 26 min \|/);
});

test('W9: the scheduled time, not a late start, sets the tick: a :30 tick that runs at :31 still asks NOAA and stamps :30', async () => {
  const sched = AT('21:30');
  const n = net({ [STAMPS_URL]: stampAt(sched, 20, 40, 80), ...idle, [CW]: listingCsv({}), [PFEG]: listingCsv(SAT) });
  const line = await tick({ now: sched + 70e3, scheduled: sched, token: 'x', fetch: n.fetch, timeouts: { stamp: 200, noaa: 200, github: 200 } });
  assert.match(line, /^started quick/);
  assert.equal(n.calls.filter(c => c.url.includes('noaa.gov')).length, 2);
  assert.equal(JSON.parse(n.calls.find(c => c.url === DISPATCH).init.body).inputs.asked, '2026-12-13T21:30Z');
});

test('W11: a tick never makes more than 5 requests, and the why sent to GitHub stays short', async () => {
  const now = AT('22:00');
  const r = await run(now, { [STAMPS_URL]: stampAt(now, 200, 200, 200, { sat: {} }), ...idle, [CW]: listingCsv({}), [PFEG]: listingCsv({}) });
  assert.ok(r.calls.length <= 5, r.calls.length);
  assert.ok(JSON.parse(r.dispatched[0].init.body).inputs.why.length <= 200);
});
