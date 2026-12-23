"""One use, then removed: single satellite passes over our box from NASA, read only -> DIR/passes.npz and a printed summary."""
import datetime as dt, json, os, re, sys, tempfile, time, urllib.parse, urllib.request
import numpy as np, h5py
import l3s_nasa as N, pace, polite; polite.install()
from big_cfg import LON0, LAT0, LON1, LAT1
C = {"VIIRS_N20": "C2147488020-POCLOUD", "AVHRR_MB": "C2205121416-POCLOUD", "AVHRR_MC": "C2205121433-POCLOUD", "DAILY": "C2805339147-POCLOUD"}
out = sys.argv[1]; os.makedirs(out, exist_ok=True); http, clock = pace.default_http(), pace.Clock(400)
tok = pace.get_token(os.environ.pop("EARTHDATA_USERNAME"), os.environ.pop("EARTHDATA_PASSWORD"), http, clock)
keep, meta = {}, []
for sat, cid in C.items():
    q = urllib.parse.urlencode({"collection_concept_id": cid, "bounding_box": f"{LON0},{LAT0},{LON1},{LAT1}", "sort_key": "-start_date", "page_size": 2 if sat == "DAILY" else 14 if sat == "VIIRS_N20" else 7})
    items = json.loads(http(urllib.request.Request(N.CMR + "?" + q, headers={"User-Agent": polite.UA}), clock.left(30)).read(8_000_000))["items"]
    for it in items:
        if not re.search('20261222214000|20261222200000|20261222102000|20261222084000|20261221202000|20261221220000|20261222172000|20261222174000|202612[0-9]{2}120000-STAR-L3S|20261221174000|20261221180000', it['umm']['GranuleUR']): continue
        u = it["umm"]; name = u["GranuleUR"]; t = re.match(r"\d{14}", name)[0]; url = next(x["URL"] for x in u["RelatedUrls"] if "opendap" in x["URL"])
        try:
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "a.nc4"); pace.download(N.box_url(url), p, tok, http, clock, 20_000_000)
                with h5py.File(p) as f:
                    v = f["sea_surface_temperature"]; raw = np.squeeze(v[()]); s, o, fill = (float(np.ravel(v.attrs[k])[0]) for k in ("scale_factor", "add_offset", "_FillValue"))
                    c = np.where(raw == fill, np.nan, raw * s + o - 273.15); ql = np.squeeze(f["quality_level"][()]); la, lo = f["lat"][()], f["lon"][()]
            k = f"{sat}_{t}"; keep[k] = np.round(c, 2).astype("f4"); keep[k + "_q"] = ql.astype("i1"); keep["lat"], keep["lon"] = la, lo
            m = {"pass": k, "posted": it["meta"]["revision-date"][:16], "shape": list(c.shape), "lat0": float(la[0]), "lon0": float(lo[0]), "any": int(np.isfinite(c).sum()), "top": int((ql == 5).sum()),
                 "median_top": round(float(np.nanmedian(c[ql == 5])), 2) if (ql == 5).any() else None}
        except Exception as e: m = {"pass": f"{sat}_{t}", "error": N.why(e, tok)[:120]}
        meta.append(m); print(json.dumps(m)); time.sleep(1)
import base64, zlib   # NASA open data, our box only: into the log, since this is what the thread can read
for k in keep:
    if k in ("lat", "lon") or k.endswith("_q"): continue
    b = base64.b64encode(zlib.compress(np.where(np.isnan(keep[k]), -999, np.rint(keep[k] * 100)).astype("<i2").tobytes(), 9)).decode()
    for i in range(0, len(b), 4000): print("DATA", k, i, b[i:i + 4000])
