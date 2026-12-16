// The outside data timer's rules (requirement: /home/claude/plans/data-timer/requirement.md; README.md here). No requests in this
// file: tick.js asks, this decides. Everything here is plain functions of what was read and the time.

export const SITE = 'https://kylenelson-git.github.io/socal-fish-charts/';
export const STAMPS_URL = SITE + 'data/stamps.json';   // written by every build (pipeline/lanes.py stamp)
// The pipeline's own user agent (pipeline/polite.py UA): who we are, with a contact, on every request
export const UA = 'SaltwaterDashboard/1.0 (+https://kylenelson-git.github.io/socal-fish-charts; support@saltwaterdashboard.com)';
export const REPO = 'kylenelson-Git/socal-fish-charts';
export const WORKFLOW = 'daily.yml';                   // "Daily data and deploy"
export const GITHUB_API = 'https://api.github.com';
export const API_VERSION = '2022-11-28';

export const LANES = ['quick', 'hourly', 'full'];     // each includes the ones before it
export const EVERY_MIN = { quick: 20, hourly: 60, full: 180 };
export const SLACK_MIN = 2;          // ticks come every 10 minutes and clocks differ a little: a lane is due 2 minutes before its pace
export const FULL_GAP_MIN = 50;      // a newer satellite day starts a full build only when the last one started this long ago
export const FUTURE_MIN = 15;        // a stamp time up to this far ahead counts as now; further ahead it can't be right
export const STALE_MIN = 120;        // the line says so when no build has published for this long
// The once-a-day maps and the host whose listing knows them: exactly pipeline/polite.py HOLD_REFRESH_MIN
// (tools/test_data_timer.py checks they stay the same).
export const LISTINGS = {
  'coastwatch.noaa.gov': ['noaacwLEOACSPOSSTL3SnrtCDaily', 'noaacwN20VIIRSchlaSectorUSDaily', 'noaacwN21VIIRSchlaSectorUSDaily',
    'noaacwS3AOLCIchlaSectorDIDaily', 'noaacwS3BOLCIchlaSectorDIDaily',
    'noaacwS3AOLCIchlaSectorCIDaily', 'noaacwS3BOLCIchlaSectorCIDaily'],
  'coastwatch.pfeg.noaa.gov': ['erdMWchla1day', 'jplMURSST41'],
};

const MIN = 60e3;
// Python's urllib.parse.quote(s, safe=""): everything but letters, digits and _.-~ as %XX
const quote = s => encodeURIComponent(s).replace(/[!'()*]/g, c => '%' + c.charCodeAt(0).toString(16).toUpperCase());

/** ERDDAP's dataset listing for `ids` on `host`: one small request, the same address pipeline/polite.py newest() asks. */
export function listingUrl(host, ids) {
  const sorted = [...new Set(ids)].sort();
  return `https://${host}/erddap/tabledap/allDatasets.csv?datasetID,maxTime&datasetID=~` + quote('"(' + sorted.join('|') + ')"');
}

/** Milliseconds for "2026-12-13T21:00Z", "...:00Z" or an offset; null for anything else (a time with no zone included). */
export function parseTime(s) {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/.test(s)) return null;
  const ms = Date.parse(/T\d{2}:\d{2}(Z|[+-])/.test(s) ? s.replace(/(T\d{2}:\d{2})/, '$1:00') : s);
  return Number.isFinite(ms) ? ms : null;
}

export const minutes = ms => new Date(ms).toISOString().slice(0, 16) + 'Z';

/** The live site's stamp file: {ok, why} or {ok, lanes: {quick, hourly, full} (ms or null), sat: {id: ms}, built, timer}. */
export function readStamp(text, now) {
  let d;
  try { d = JSON.parse(text); } catch { return { ok: false, why: 'not JSON' }; }
  if (!d || typeof d !== 'object' || d.v !== 1 || !d.lanes || typeof d.lanes !== 'object') return { ok: false, why: 'not a stamp file' };
  const fix = s => { const ms = parseTime(s); return ms == null || ms > now + FUTURE_MIN * MIN ? null : Math.min(ms, now); };
  const own = Object.fromEntries(LANES.map(l => [l, fix(d.lanes[l])]));
  if (LANES.every(l => own[l] == null)) return { ok: false, why: 'no lane times' };
  const lanes = {};   // a bigger lane's build counts for the smaller ones too
  LANES.forEach((l, i) => { const ts = LANES.slice(i).map(x => own[x]).filter(t => t != null); lanes[l] = ts.length ? Math.max(...ts) : null; });
  const sat = {};
  for (const [id, s] of Object.entries(d.sat && typeof d.sat === 'object' ? d.sat : {})) { const ms = parseTime(s); if (ms != null) sat[id] = ms; }
  return { ok: true, lanes, sat, built: fix(d.built), timer: fix(d.timer) };
}

const age = (t, now) => (t == null ? null : (now - t) / MIN);

/** "quick 12 min ago, hourly 32, full 95" */
export function ages(stamp, now) {
  return LANES.map((l, i) => { const a = age(stamp.lanes[l], now); return `${l} ${a == null ? 'unknown' : Math.floor(a) + (i ? '' : ' min ago')}`; }).join(', ');
}

/** The biggest lane due by the clock, and the due lanes' ages ("full 180 min ago", ...), biggest first. */
export function dueLane(stamp, now) {
  const due = [];
  for (const l of [...LANES].reverse()) {
    const a = age(stamp.lanes[l], now);
    if (a == null || a >= EVERY_MIN[l] - SLACK_MIN) due.push(`${l} ${a == null ? 'never stamped' : Math.floor(a) + ' min ago'}`);
  }
  return { lane: due.length ? due[0].split(' ')[0] : null, due };
}

/** {datasetID: ms} from an allDatasets.csv answer, for `ids` only; {} for anything unreadable. */
export function parseListing(text, ids) {
  const out = {};
  for (const line of String(text || '').split('\n').slice(2)) {
    const [id, t] = line.trim().split(',');
    const ms = parseTime(t);
    if (ids.includes(id) && ms != null) out[id] = ms;
  }
  return out;
}

/** Datasets NOAA lists with a newer time than the chart was built from: [{id, theirs, ours}]. No time in the stamp: never. */
export function newerDays(listing, stamp) {
  return Object.keys(listing).sort().filter(id => stamp.sat[id] != null && listing[id] > stamp.sat[id])
    .map(id => ({ id, theirs: listing[id], ours: stamp.sat[id] }));
}

/** The first run of the workflow that isn't finished ({id, status, event}), or null. Throws on an answer that isn't the run list. */
export function busyRun(text) {
  const d = JSON.parse(text);
  if (!d || !Array.isArray(d.workflow_runs)) throw new Error('not a run list');
  return d.workflow_runs.find(r => r && r.status !== 'completed') || null;
}
