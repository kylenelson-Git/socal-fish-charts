"""One use, then removed: how much of the chart's water each NOAA-20 pass saw, every 5th day of 2026. Read only; prints one line a pass."""
import datetime as dt, json, os, re, tempfile, time, urllib.parse, urllib.request
import numpy as np, h5py
import l3s_nasa as N, pace, polite; polite.install()
from big_cfg import LON0, LAT0, LON1, LAT1, RES
sea = np.load("b_sea.npy").astype(bool); http, clock = pace.default_http(), pace.Clock(1500)
tok = pace.get_token(os.environ.pop("EARTHDATA_USERNAME"), os.environ.pop("EARTHDATA_PASSWORD"), http, clock)
S = None; bad = 0
for n in range(0, 355, 5):
    d = dt.date(2026, 1, 1) + dt.timedelta(days=n)
    q = urllib.parse.urlencode({"collection_concept_id": "C2147488020-POCLOUD", "bounding_box": f"{LON0},{LAT0},{LON1},{LAT1}", "temporal": f"{d}T08:00:00Z,{d + dt.timedelta(days=1)}T07:59:00Z", "sort_key": "start_date", "page_size": 20})
    try: items = json.loads(http(urllib.request.Request(N.CMR + "?" + q, headers={"User-Agent": polite.UA}), clock.left(30)).read(8_000_000))["items"]
    except Exception as e: print("CAT", d, N.why(e, tok)[:80], flush=True); continue
    if not items: print("PASS", d, "none", flush=True)
    for it in items:
        u = it["umm"]; t = re.match(r"\d{14}", u["GranuleUR"])[0]
        try:
            url = next(x["URL"] for x in u["RelatedUrls"] if "opendap" in x["URL"])
            with tempfile.TemporaryDirectory() as td:
                p = os.path.join(td, "a.nc4"); pace.download(N.box_url(url), p, tok, http, clock, 20_000_000)
                with h5py.File(p) as f: ql = np.squeeze(f["quality_level"][()]); la, lo = f["lat"][()], f["lon"][()]
            i = np.clip(np.rint((la - LAT0) / RES).astype(int), 0, sea.shape[0] - 1); j = np.clip(np.rint((lo - LON0) / RES).astype(int), 0, sea.shape[1] - 1)
            S = sea[np.ix_(i, j)]; print("PASS", t, round(100 * float(((ql == 5) & S).sum() / S.sum()), 1), flush=True)
        except Exception as e:
            bad += 1; print("ERR", t, N.why(e, tok)[:80], flush=True)
            if bad > 25: raise SystemExit("too many errors")
        time.sleep(0.4)
print("DONE")
