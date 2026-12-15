# wcofs-cache: ask NOAA for WCOFS once, not every build (Dec 15, 2026)

## The problem
- model_currents.py and model_depth.py read NOAA's West Coast ocean model (WCOFS) through CO-OPS OPeNDAP on every full and
  hourly build: "is there a run?" probes, the grid, the surface hours, and 6 requests per 3-hourly depth file (the depth step
  even asks its "now" file twice: it is also one of the day's files). About 70 requests a build.
- WCOFS runs once a day: the 03z run (the only cycle the code asks for, wcofs.t03z). Its files don't change once posted, so
  almost every request repeats one an earlier build made.

## The rule
- Each OPeNDAP data answer (.ascii) of a run is kept in pipeline/in/wcofs/<run>/, keyed by its exact address. pipeline/in already
  rides from build to build (daily.yml's actions/cache step "Last good copies of the NOAA feeds", full and hourly lanes): the
  house pattern, nothing new in the workflow.
- A build asks NOAA only for answers the cache doesn't hold: the hours that slid into its window, and a newer run.
- Freshness is unchanged: the newest run is still looked for every build until NOAA has it. When the cache holds today's run
  (nothing newer can exist until tomorrow's 03z), the "is there a run?" request is skipped. Before 03z, yesterday's run is the
  newest possible; no request either.
- Same address, same bytes: a kept answer is used only for the identical address, so currents.json is byte-identical to a fresh
  download.
- A kept answer that is missing, cut short or changed on disk (sha256 checked) is asked again. An answer that isn't OPeNDAP data
  (an error page) is never kept. Only the newest run is kept; older runs' folders go when a newer run is found.
- SFC_WCOFS_CACHE=off turns it off (every build asks everything, as before).

## Tests (tools/test_wcofs_cache.py, gate list, args "none"; fake OPeNDAP server, no network)
- no request when the cache holds the newest run and the hours asked;
- a fetch when a newer run appears, and the old run's folder removed;
- recovery from corrupt, cut-short, empty and missing cache; an error page never kept;
- currents.json byte-identical to a fresh fetch at each step;
- requests per build and per day of hourly builds, with and without the cache (printed; the day's drop must pass 80%).
