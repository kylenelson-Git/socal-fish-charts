// One tick of the outside data timer: read, decide, maybe start one build, and return the one line that says what happened.
// At most 5 requests: the stamp file, GitHub's run list, the two NOAA listings (at :00 and :30 only), one dispatch.
import {
  STAMPS_URL, UA, REPO, WORKFLOW, GITHUB_API, API_VERSION, LISTINGS, FULL_GAP_MIN, STALE_MIN,
  listingUrl, readStamp, dueLane, ages, parseListing, newerDays, busyRun, minutes,
} from './decide.js';

const MIN = 60e3;
const RUNS = `${GITHUB_API}/repos/${REPO}/actions/workflows/${WORKFLOW}/runs?per_page=10`;
const DISPATCH = `${GITHUB_API}/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`;

async function ask(fetchFn, url, init, ms) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(new DOMException('timed out', 'TimeoutError')), ms);
  try {
    const r = await fetchFn(url, { ...init, cache: 'no-store', signal: ctl.signal });
    return { status: r.status, ok: r.ok, text: await r.text(), headers: r.headers };
  } catch (e) {
    return { status: null, ok: false, error: e && (e.name === 'TimeoutError' || e.name === 'AbortError') ? 'timed out' : 'no answer' };
  } finally { clearTimeout(timer); }
}
const said = r => (r.status == null ? r.error : String(r.status));

// Why GitHub said no, as the line's verdict
function githubProblem(r, what, now) {
  if (r.status == null) return `GitHub didn't answer (${what}: ${r.error}); the next tick decides again`;
  const h = k => (r.headers && r.headers.get(k)) || '';
  if ((r.status === 403 || r.status === 429) && (h('x-ratelimit-remaining') === '0' || h('retry-after') || r.status === 429)) {
    const reset = Number(h('x-ratelimit-reset')) * 1000;
    return `GitHub's rate limit (HTTP ${r.status})` + (reset > now ? `, until ${minutes(reset).slice(11)}` : '') + '; the next tick decides again';
  }
  if (r.status === 401 || r.status === 403) return `GitHub refused the token (HTTP ${r.status}): it may have expired or been revoked, or it doesn't cover socal-fish-charts with Actions read and write. GitHub's own timer keeps building meanwhile`;
  if (r.status === 404) return `GitHub can't see the workflow with this token (HTTP 404): it may not cover socal-fish-charts`;
  if (r.status === 422) return `GitHub refused the inputs (HTTP 422): daily.yml on main may not have the lane input yet`;
  return `GitHub answered HTTP ${r.status} to ${what}; the next tick decides again`;
}

/**
 * now: ms; scheduled: the cron's scheduled time (ms); token: GITHUB_DISPATCH_TOKEN or empty (dry run); fetch: the network.
 * Returns the tick's one line.
 */
export async function tick({ now, scheduled, token, fetch: fetchFn, timeouts = {} }) {
  const T = { stamp: 10e3, noaa: 15e3, github: 10e3, ...timeouts };
  const tickMs = Math.floor((scheduled ?? now) / (10 * MIN)) * 10 * MIN;
  const minute = new Date(tickMs).getUTCMinutes();
  const dry = !token;
  const asked = [];
  const line = (verdict) => `${dry ? 'dry run: ' : ''}${verdict} | asked: ${asked.join(', ')}`;
  const gh = { 'User-Agent': UA, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': API_VERSION, Authorization: `Bearer ${token}` };

  // 1. what the live site has
  const s = await ask(fetchFn, `${STAMPS_URL}?t=${tickMs}`, { headers: { 'User-Agent': UA } }, T.stamp);
  asked.push(`stamps ${said(s)}`);
  const stamp = s.status === 200 ? readStamp(s.text, now) : { ok: false, why: s.status === 404 ? 'missing (HTTP 404)' : null, err: s.status == null ? s.error : `HTTP ${s.status}` };
  let lane = null; const due = []; const notes = [];
  if (!stamp.ok) {
    const what = stamp.why && stamp.why.startsWith('missing') ? stamp.why : `unreadable (${stamp.why || stamp.err})`;
    if (minute !== 0) return line(`nothing started: the stamp file is ${what}; a full build at the next :00 tick`);
    lane = 'full'; notes.push(`the stamp file is ${what}: a full build on the hour`);
  } else {
    const d = dueLane(stamp, now); lane = d.lane; due.push(...d.due);
    const last = stamp.built ?? Math.max(...Object.values(stamp.lanes).filter(t => t != null));
    if (now - last >= STALE_MIN * MIN) { const m = Math.floor((now - last) / MIN); notes.push(`no build has published for ${Math.floor(m / 60)} h ${m % 60} min`); }
  }
  const listingTick = stamp.ok && minute % 30 === 0 && lane !== 'full';

  // 2. is a build already queued or running? (GitHub keeps one waiting run and drops older ones)
  if (!dry && (lane || listingTick)) {
    const r = await ask(fetchFn, RUNS, { headers: gh }, T.github);
    asked.push(`github runs ${said(r)}`);
    if (!r.ok) return line(`not started: ${githubProblem(r, 'the run list', now)}`);
    let busy;
    try { busy = busyRun(r.text); } catch { return line('not started: GitHub\'s run list was unreadable; the next tick decides again'); }
    if (busy) return line(`waiting: run ${busy.id} is ${busy.status}` + (lane ? `; ${lane} due (${[...due, ...notes].join(', ')})` : ''));
  }

  // 3. has NOAA posted a newer satellite day? (at :00 and :30 only: one small listing request per host)
  if (listingTick) {
    const hosts = Object.keys(LISTINGS);
    const got = await Promise.all(hosts.map(h => ask(fetchFn, listingUrl(h, LISTINGS[h]), { headers: { 'User-Agent': UA } }, T.noaa)));
    const listing = {};
    hosts.forEach((h, i) => { asked.push(`${h} ${said(got[i])}`); if (got[i].ok) Object.assign(listing, parseListing(got[i].text, LISTINGS[h])); });
    const newer = newerDays(listing, stamp);
    if (newer.length) {
      const what = newer.map(n => `${n.id} ${minutes(n.theirs)}`).join(', ');
      const fullAge = stamp.lanes.full == null ? null : (now - stamp.lanes.full) / MIN;
      if (fullAge == null || fullAge >= FULL_GAP_MIN) {
        lane = 'full';
        notes.unshift(`NOAA posted ${newer.map(n => `${n.id} ${minutes(n.theirs)} (the site has ${minutes(n.ours)})`).join(', ')}`);
      } else notes.push(`NOAA posted ${what}: a full build once the last one is ${FULL_GAP_MIN} min old`);
    }
  }

  const why = [due.join(', '), ...notes].filter(Boolean).join('; ');
  if (!lane) return line(`nothing due: ${stamp.ok ? ages(stamp, now) : ''}${notes.length ? '; ' + notes.join('; ') : ''}`);
  if (dry) return line(`would start ${lane}: ${why}`);

  // 4. start it
  const body = JSON.stringify({ ref: 'main', inputs: { lane, asked: minutes(tickMs), why: why.slice(0, 200) } });
  const r = await ask(fetchFn, DISPATCH, { method: 'POST', headers: { ...gh, 'Content-Type': 'application/json' }, body }, T.github);
  asked.push(`dispatch ${said(r)}`);
  if (!r.ok) return line(`not started: ${githubProblem(r, 'the dispatch', now)}`);
  let id = null;
  try { id = JSON.parse(r.text).workflow_run_id ?? null; } catch { /* 204: no body */ }
  return line(`started ${lane}${id ? ` (run ${id})` : ''}: ${why}`);
}
