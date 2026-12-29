# Leaving NOAA's West Coast server (coastwatch.pfeg.noaa.gov, upwell.pfeg.noaa.gov)

The requirement is in the spec: "Stop asking NOAA's West Coast server: the requirement" (Dec 27, 2026). Built Dec 28, 2026. The code alone changes nothing: daily.yml turns the switches on (Kyle's yes, Dec 27, 2026).
Its robots.txt bars programs from the downloads we make there, and it often refuses GitHub's machines (403).

| Switch | Unset | In daily.yml | What it does |
|---|---|---|---|
| `SFC_BAJA_NASA` | off | `1` | Baja's temperature map comes from NASA: fetch.py leaves it in `in/baja_mur.npz` (baja_nasa.py), baja.py draws from it. NOAA's Geo-Polar stands in only when that copy was downloaded over 48 hours ago or its day is over 74 hours old |
| `SFC_AQUA` | `1`, asked | `0` | Aqua's water color isn't asked for |
| `SFC_MUR_QUIET` | off | `1` | The main blend: NOAA isn't asked while the copy in hand is under 54 hours old. Past that it is the last resort: asked once for a newest day, again after 6 hours (`AGAIN_H` in fetch.py), and every build once the copy has 24 hours of use left. The same goes for NASA's map when it is late or short |
| `SFC_NASA_WAY` | `service` | `service`, or `files` if NASA says no | `files`: the boxes are cut out of NASA's archive files over byte ranges (nasa_files.py) for all three maps, and its cutting service isn't used |
| `SFC_GOES_AWS` | off | `1` | GOES-West's hourly looks for the cloud gaps come from NOAA's files on Amazon (goes_aws.py). This server is asked only for a day to compare with, when none is in hand |

## The release
1. In `.github/workflows/daily.yml` (done), step "Build the water data", with the other switches:

       SFC_BAJA_NASA: ${{ vars.SFC_BAJA_NASA || '1' }}
       SFC_AQUA: ${{ vars.SFC_AQUA || '0' }}
       SFC_MUR_QUIET: ${{ vars.SFC_MUR_QUIET || '1' }}
       SFC_NASA_WAY: ${{ vars.SFC_NASA_WAY || 'service' }}
       SFC_GOES_AWS: ${{ vars.SFC_GOES_AWS || '1' }}

   The step that runs baja.py has the `SFC_BAJA_NASA` line, the "Heads up" step (heads.py) the `SFC_AQUA` line. Undo: the repository variable with
   the other value; the next full build follows.
2. Before `SFC_NASA_WAY` becomes `files`: `python3 nasa_files.py --probe DIR` once where the login is. It gets the blend's newest day both ways and
   says whether every cell is the same, with requests, MB and seconds. It has never run against NASA's real archive.
3. After it: the build log's "NOAA requests this build" line shows no coastwatch.pfeg.noaa.gov from baja.py, and none from fetch.py.
   The first build says "GOES-West on Amazon beside the old source: used" with the middle difference (`middle_C`, limit 0.4) and the share of the old
   looks also seen (`seen`, at least 0.4, counted over every hour the old source had; a day that lost so many hours on the way that this can't be judged is tried again; a "no" takes every old day in hand). "NOT used" with `same: False`: Amazon's looks leave the map by themselves; set the variable SFC_GOES_AWS to 0 (the old source again) and look into it. 0 also takes Amazon's saved days out at once. Taking the code back without setting it to 0 first leaves them in: set it to 0, let one build run, then go back.
   Amazon's looks are never used without a comparison that passed. While there is none and no old day is left to compare, the old source is asked for one
   closed day a build (goes_aws.py, `old_wanted`), so a lost cache costs a few requests and not the cloud gap fill.
   The answer is kept (in/goes_aws.json) and not asked again; after a fix, raise `PROOF` in goes_aws.py to have it decided anew.
4. `web/licenses.html` still credits Aqua: leave it while saved days may show it.
5. May or June: with Aqua off, look at the water color under the marine layer. Bring Aqua back if over 2% of the water has no reading or its average age passes 4 days.

## What still asks that server
- goes.py, until `SFC_GOES_AWS` is `1`. Its requirement in the spec: "GOES-West from NOAA's files on Amazon".
- past_days.py: the Log book's past days, once a day (.github/workflows/past.yml).
