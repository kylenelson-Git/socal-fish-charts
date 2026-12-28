# Leaving NOAA's West Coast server (coastwatch.pfeg.noaa.gov, upwell.pfeg.noaa.gov)

The requirement is in the spec: "Stop asking NOAA's West Coast server: the requirement" (Dec 27, 2026). Built Dec 28, 2026, everything off.
Its robots.txt bars programs from the downloads we make there, and it often refuses GitHub's machines (403).

| Switch | Unset (today) | At the release | What it does |
|---|---|---|---|
| `SFC_BAJA_NASA` | off | `1` | Baja's temperature map comes from NASA: fetch.py leaves it in `in/baja_mur.npz` (baja_nasa.py), baja.py draws from it. NOAA's Geo-Polar stands in only when that copy was downloaded over 48 hours ago or its day is over 84 hours old |
| `SFC_AQUA` | `1`, asked | `0` | Aqua's water color isn't asked for |
| `SFC_MUR_QUIET` | off | `1` | The main blend: NOAA isn't asked while the copy in hand is under 54 hours old. Past that it is the last resort |
| `SFC_NASA_WAY` | `service` | `service`, or `files` if NASA says no | `files`: the boxes are cut out of NASA's archive files over byte ranges (nasa_files.py) for all three maps, and its cutting service isn't used |

## The release
1. `.github/workflows/daily.yml`, step "Build the water data", with the other switches:

       SFC_BAJA_NASA: ${{ vars.SFC_BAJA_NASA || '1' }}
       SFC_AQUA: ${{ vars.SFC_AQUA || '0' }}
       SFC_MUR_QUIET: ${{ vars.SFC_MUR_QUIET || '1' }}
       SFC_NASA_WAY: ${{ vars.SFC_NASA_WAY || 'service' }}

   The step that runs baja.py needs the `SFC_BAJA_NASA` line, the "Heads up" step (heads.py) the `SFC_AQUA` line. Undo: the repository variable with
   the other value; the next full build follows.
2. Before `SFC_NASA_WAY` becomes `files`: `python3 nasa_files.py --probe DIR` once where the login is. It gets the blend's newest day both ways and
   says whether every cell is the same, with requests, MB and seconds. It has never run against NASA's real archive.
3. After it: the build log's "NOAA requests this build" line shows no coastwatch.pfeg.noaa.gov from baja.py, and from fetch.py only on a day GOES-West is fetched.
4. `web/licenses.html` still credits Aqua: leave it while saved days may show it.
5. May or June: with Aqua off, look at the water color under the marine layer. Bring Aqua back if over 2% of the water has no reading or its average age passes 4 days.

## What still asks that server
- goes.py: GOES-West's hourly looks for the cloud gaps, one new day a day. No other ERDDAP has them; NOAA's own bucket on Amazon does. Its own job.
- past_days.py: the Log book's past days, once a day (.github/workflows/past.yml).
