# Forecasting surface currents: what the radar's own record says (Dec 7, 2026)

The study script was removed in v0.18.3 (it's in the repository's history): its wind runs read Open-Meteo's free API, which is for
non-commercial use only, so a rerun for the paid app would need Open-Meteo's commercial plan or NOAA's own forecast archive.

Ran as: `python3 pipeline/research/current_forecast_study.py DATA_DIR` (62 days of hourly HF radar, Oct 6 to Dec 7, 2026; tide and
wind response fitted on the 30 days before each forecast, forecasts started every 3 hours over the last 28 days, each scored
against the radar's 3-hour average 1 to 72 hours later).

## Methods
- **now3**: the newest 3-hour reading held still (what the app does today when it plans tomorrow).
- **day25**: the 25-hour average held still.
- **month**: the 30-day average. **tideonly**: 30-day average + steady tide.
- **tide+bg96**: steady tide (M2, S2, N2, K1, O1 fitted per radar cell) + the background (25 hours with the tide taken out),
  fading toward the 30-day average with a 96-hour time constant.
- **blend6**: tide+bg96 + what the water is doing right now beyond those two, fading with a 6-hour time constant.
- **wind(perfect)**, **wind+blend6**: the same with each cell's answer to the wind (last 6 h and last 24 h, nearest buoy or shore
  station) and the wind that really blew at the forecast hour. A perfect wind forecast: the most wind could add.

## Right way along the coast (uphill or downhill), % of cells running 3 cm/s or more
| hours ahead | 1 | 6 | 12 | 24 | 48 | 72 |
|---|---|---|---|---|---|---|
| Near shore (2 km radar, 294 cells): now3 | 97.9 | 87.6 | 85.3 | 90.3 | 84.7 | 79.9 |
| day25 | 93.9 | 91.9 | 90.1 | 87.4 | 83.2 | 78.3 |
| **blend6** | 98.4 | 94.3 | 92.6 | 89.7 | 85.4 | 80.8 |
| wind+blend6 (perfect wind) | 98.2 | 93.4 | 91.1 | 88.6 | 85.1 | 81.1 |
| month | 73.3 | 73.0 | 72.8 | 72.3 | 71.9 | 71.4 |
| Outer waters (6 km radar past the near-shore grid, 217 cells): now3 | 93.8 | 68.0 | 66.3 | 78.5 | 71.7 | 69.3 |
| day25 | 82.2 | 76.7 | 73.7 | 70.7 | 71.6 | 66.3 |
| **blend6** | 95.3 | 82.2 | 80.3 | 77.7 | 76.9 | 74.5 |
| wind+blend6 (perfect wind) | 95.5 | 87.1 | 87.6 | 86.2 | 84.1 | 82.9 |
| month | 68.7 | 68.1 | 67.5 | 66.3 | 65.0 | 64.5 |

## Vector error, cm/s
| hours ahead | 1 | 6 | 12 | 24 | 48 | 72 |
|---|---|---|---|---|---|---|
| Near shore: now3 | 7.0 | 13.7 | 14.4 | 13.1 | 15.3 | 17.0 |
| blend6 | 6.4 | 10.5 | 11.4 | 12.4 | 13.7 | 14.8 |
| wind+blend6 (perfect wind) | 6.6 | 11.1 | 12.3 | 13.4 | 14.5 | 15.7 |
| Outer waters: now3 | 11.2 | 23.0 | 22.4 | 18.2 | 20.6 | 21.8 |
| blend6 | 9.9 | 16.0 | 16.2 | 16.9 | 17.2 | 17.5 |
| wind+blend6 (perfect wind) | 9.8 | 15.1 | 14.9 | 15.3 | 16.2 | 16.5 |

## What it means
- The steady tide is 12% of the variance near shore and 26% in the outer waters; the slow background is 54% and 32%.
- **blend6 beats holding today's reading at every range.** Near shore it calls the way the water runs 12 hours out 93% of the
  time (85% for today's reading held) and 85% two days out. In the outer waters, where the tide and the daily swing are a bigger
  share, holding today's reading is right only 66% of the time 12 hours out; blend6 is right 80%.
- **Wind:** a perfect wind forecast adds nothing near shore (it's slightly worse: the response fitted from one shore station is
  noise there). In the outer waters it adds 7 to 9 points on the way the water runs from 12 hours on, and takes about 1 cm/s off
  the error. A real wind forecast would add less. So wind belongs in the outer-waters forecast only, and only if it keeps beating
  the windless forecast in the daily score.
- NOAA's ocean model (WCOFS) was tested earlier (see model_currents.py): its next-day forecast lost to today's radar held still.
- Strength class (light, medium, strong) is right about 2 times in 3 a day out, so the app should say "about".

## Wind forecasts as they were really issued (same study, third and fourth runs)
A perfect wind forecast is the ceiling. For the real thing the study used Open-Meteo's archive of past model runs (the forecast
made one, two and three days earlier for each hour) at the four offshore buoys, scaled to the buoys' own wind speeds.

| Outer waters, hours ahead | 6 | 12 | 24 | 36 | 48 | 72 |
|---|---|---|---|---|---|---|
| right way, %: blend6 (no wind) | 82.2 | 80.3 | 77.7 | 75.7 | 76.9 | 74.5 |
| wind forecast as issued | 85.0 | 86.0 | 84.8 | 82.7 | 81.9 | 80.3 |
| **leaned 30% back to the wind blowing now** | 85.6 | 85.9 | 85.7 | 81.4 | 81.0 | 79.8 |
| perfect wind | 87.1 | 87.6 | 86.2 | 85.0 | 84.1 | 82.9 |
| vector error, cm/s: blend6 (no wind) | 16.0 | 16.2 | 16.9 | 17.4 | 17.2 | 17.4 |
| wind forecast as issued | 16.7 | 16.6 | 16.9 | 17.3 | 17.6 | 17.5 |
| **leaned 30% back** | 15.8 | 15.7 | 15.4 | 16.9 | 16.9 | 17.0 |

- Taken whole, a real wind forecast gets the way the water runs right more often but its errors cost as much speed accuracy as
  they gain. Leaning it part of the way back to the wind now (a forecast is never perfect, so don't follow it all the way) keeps
  the gain on direction (4 to 8 points) and lowers the error too. That is what the daily build does, outer waters only.
- Near shore every wind version raised the error, so the near-shore forecast has no wind in it.
- The daily build saves each NWS wind forecast it uses, so after about two weeks its own score for the outer waters is made with
  forecasts as issued; if the wind part falls a point behind the windless forecast it switches itself off.

## Papers behind the method
- Kim, Cornuelle, Terrill (2010), JGR: decomposing HF radar surface currents off San Diego by what drives them (wind-coherent
  part about 30% of the variance; diurnal and semidiurnal peaks on a red spectrum).
- Kim et al. (2011), JGR: mapping the U.S. West Coast surface circulation from HF radar (variance by frequency band).
- Kachelein, Gille, Mazloff, Cornuelle (2024): much of the tidal current energy off California isn't phase-locked, so a
  harmonic tide forecast catches only part of it.
- Solabarrieta et al. (2021), Ocean Science; Frolov et al. (2012): short-term prediction from HF radar history, judged against
  persistence.
