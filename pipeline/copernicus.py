"""Backup water temperature that doesn't depend on NOAA: the Met Office's OSTIA analysis (0.05 degree, daily, gap-free)
from the E.U. Copernicus Marine Service (product SST_GLO_SST_L4_NRT_OBSERVATIONS_010_001, doi:10.48670/moi-00165).

fetch.py runs this only when NASA's MUR and NOAA's Geo-Polar blend both fail, inside its own virtualenv (see fetch.ostia),
It is not part of the daily build any more (v0.8.0: no stand-in products); run it by hand with python3 fetch.py --ostia-only.
Writes an ERDDAP-style CSV with the same columns as the MUR file (time, latitude, longitude, analysed_sst in deg C,
units on the second line). Needs COPERNICUSMARINE_SERVICE_USERNAME and COPERNICUSMARINE_SERVICE_PASSWORD in the
environment (GitHub secrets); it never prints them.

Usage:  python3 copernicus.py OUT.csv [days]
Licence: free for any use, commercial included, with the credit "Generated using E.U. Copernicus Marine Service Information".
"""
import datetime as dt, os, sys
import pandas as pd
import copernicusmarine as cm
from big_cfg import LON0, LAT0, LON1, LAT1

DATASET = "METOFFICE-GLO-SST-L4-NRT-OBS-SST-V2"


def main():
    out = sys.argv[1]; days = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    user = os.environ.get("COPERNICUSMARINE_SERVICE_USERNAME", ""); pw = os.environ.get("COPERNICUSMARINE_SERVICE_PASSWORD", "")
    if not (user.strip() and pw.strip()):
        sys.exit("copernicus: no login set (COPERNICUSMARINE_SERVICE_USERNAME / COPERNICUSMARINE_SERVICE_PASSWORD)")
    # a secret pasted on a phone often picks up a space or line break at the end; say so (never the value) and trim it
    padded = [n for n, v in (("username", user), ("password", pw)) if v != v.strip()]
    if padded: print(f"copernicus: trimmed a space or line break off the {' and '.join(padded)} secret")
    now = dt.datetime.now(dt.timezone.utc)
    ds = cm.open_dataset(dataset_id=DATASET, variables=["analysed_sst"], username=user.strip(), password=pw.strip(),
                         minimum_longitude=LON0 - 0.05, maximum_longitude=LON1 + 0.05,
                         minimum_latitude=LAT0 - 0.05, maximum_latitude=LAT1 + 0.05,
                         start_datetime=(now - dt.timedelta(days=days + 4)).strftime("%Y-%m-%dT00:00:00"),
                         end_datetime=now.strftime("%Y-%m-%dT%H:%M:%S"),
                         coordinates_selection_method="inside")   # take what exists; the newest day may not be posted yet
    da = ds["analysed_sst"].load()
    if da.size == 0: sys.exit("copernicus: OSTIA returned no data for the box")
    df = da.to_dataframe().reset_index()[["time", "latitude", "longitude", "analysed_sst"]]
    keep = sorted(df["time"].unique())[-days:]                      # the newest `days` daily maps
    df = df[df["time"].isin(keep)].copy()
    for c in ("analysed_sst", "latitude", "longitude"): df[c] = df[c].astype("float64")   # float32 would print 30.274999...
    kelvin = df["analysed_sst"].median() > 200                      # OSTIA is in kelvin; guard in case that ever changes
    df["analysed_sst"] = (df["analysed_sst"] - (273.15 if kelvin else 0)).round(3)
    df["time"] = pd.to_datetime(df["time"]).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df["latitude"] = df["latitude"].round(4); df["longitude"] = df["longitude"].round(4)
    with open(out, "w") as f:
        f.write("time,latitude,longitude,analysed_sst\nUTC,degrees_north,degrees_east,degree_C\n")
        df.to_csv(f, header=False, index=False, na_rep="NaN")
    sea = df["analysed_sst"].dropna()
    print("copernicus: OSTIA time stamps", [str(t) for t in keep], "| grid", df["latitude"].nunique(), "x", df["longitude"].nunique(),
          "| first lat/lon", df["latitude"].min(), df["longitude"].min(), "| was kelvin" if kelvin else "| was deg C")
    print(f"copernicus: OSTIA {len(keep)} days {df['time'].min()[:10]} to {df['time'].max()[:10]}, {len(df):,} rows, "
          f"{len(sea):,} sea values, {sea.min():.1f} to {sea.max():.1f} C")


if __name__ == "__main__":
    main()
