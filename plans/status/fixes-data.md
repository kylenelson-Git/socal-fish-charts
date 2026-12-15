# Data honesty fixes, branch fixes-data (from origin/map-cells-320)

Source: the lead's Dec 14 data-accuracy list (items 1-6, 11, 13). Owner's principle: the most accurate data possible, honest about
age and uncertainty; never claim more than the data supports. Existing words and age styles only (the `old` class, "N h old").

## Rules chosen
1. **Currents' age.** currents.json is rebuilt every hour (daily.yml), and NOAA posts the HF radar a few hours late: in the pinned
   data the newest radar hour (nowEnd) is 2.6 h old at build time and 3.25 h old at the pinned clock, so 2-4 h is normal. Rule:
   a current reading is **old past 6 h** (CUR_OLD_H in app.js, the wind map's own 6 h line), measured from nowEnd of the grid the
   reading came from (a grid kept from the live site, "reused", keeps its old nowEnd, so it ages the same way). Not 1.5 h like the
   buoys: that would mark every normal reading old. Home's Current cell then shows "N h old" in the old style (Plans page Current card
   too) and its spoken line adds the age. Nothing is dropped: an old current stays shown, marked. Baja's Navy model drift is a
   forecast for this hour and is not aged. The plan's note says "Water temperatures are today's readings" and adds "The currents
   are older: the radar's newest reading is N hours old (from ...)" instead of "Water and currents are today's readings".
2. **"As of" by grid.** curWhen/curAgo take the reading: the time is the nowEnd of the grid it came from (2 km, 6 km or the model),
   the 2 km grid's only for lines about the radar as a whole. A reading not from today names its day.
3. **Refresh toast.** Only what loaded this time is "checked just now"; what failed is "Couldn't check ... just now". loadAlerts
   (alertsAt), loadForecast and loadWind now record when they last succeeded. The build time names its day when it isn't today.
4. **Spot forecasts and the wind map's age.** Past 6 h (the harbor line's rule), each spot's forecast is marked old: its line says
   "the wind map's, N hours old"; a calm first spot is never called calm (a caution: "the wind map's forecast at X is N hours old");
   a rough one is still flagged, with its age said.
5. **Rounding.** spotWx and the plan's spot flags test Math.round(hi) >= 20 and Math.round(seas) >= 8, the numbers printed (as the
   harbor line does). The steep-seas test is unchanged (same as the harbor's).
6. **Mexico's forecast copy.** Saved with at = made = the wind map's build time (no Date.now()); Home's next-morning line and the
   Plans page wind card check made (else at), so a stale wind map is not a fresh forecast.
11. **Home's wind word** is chosen on the rounded knots shown (15 KN is Fresh).
13. **Today's plan** says "Forecast, now to sunset" when it starts after sunrise; other days keep "sunrise to sunset".

## Tests first (both files already in the gate)
- tools/test_home.py: fixes_data_1_a_current_reading_9_hours_old_shows_its_age_in_the_old_style,
  fixes_data_1_a_current_reading_3_hours_old_is_the_radars_usual_lag_and_not_marked_old (guard),
  fixes_data_2_the_current_off_marina_del_rey_is_as_of_the_6_km_grids_hour,
  fixes_data_3_refresh_never_says_it_checked_warnings_or_forecasts_that_failed, fixes_data_3_refresh_names_the_day_of_a_build_from_another_day,
  fixes_data_6_control_a_fresh_wind_map_gives_ensenada_its_next_morning_line (guard), fixes_data_6_a_wind_map_20_hours_old_is_not_a_fresh_forecast_for_ensenada,
  fixes_data_11_wind_of_14_6_kn_shows_15_kn_and_is_called_fresh
- tools/test_plan_words.py: fixes_data_13_todays_plan_says_now_to_sunset, fixes_data_13_tomorrows_plan_still_says_sunrise_to_sunset (guard),
  fixes_data_1_control_todays_plan_with_currents_3_hours_old_calls_them_todays_readings (guard),
  fixes_data_1_currents_15_hours_old_are_not_called_todays_readings_and_their_age_is_said,
  fixes_data_5_a_spot_at_19_6_kn_reads_20_kn_and_is_flagged_at_the_20_kn_level, fixes_data_5_a_spot_with_7_6_ft_seas_reads_8_ft_and_is_flagged_at_the_8_ft_level,
  fixes_data_5_19_4_kn_and_7_4_ft_read_19_and_7_and_are_not_flagged (guard),
  fixes_data_4_a_wind_map_20_hours_old_never_makes_the_first_spot_read_calm, fixes_data_4_each_spots_forecast_line_says_the_wind_maps_age,
  fixes_data_4_an_old_rough_spot_forecast_is_still_flagged_and_says_its_age, fixes_data_no_page_errors_* (three)

## Log
- Tests written and committed before the fix; not run here (no browser tests on this PC): the lead runs them.
- Fix: web/app.js (curGrid/curEndMs/curAgeH/CUR_OLD_H, curWhen/curAgo take the reading, renderCurrent, the readout, a catch's saved
  current time, Refresh's toast with fcOkAt/windOkAt, Mexico's copy saved at the wind map's time, planWeather's fromNow, rounded spot
  flags, old spot forecasts in planVerdict and renderPlan, the plan's currents note), web/home.js (Current cell age, wind word, next
  morning checks made), web/pages.js (Current card's old style, wind card checks made).
- Knock-on: tools/test_v184_part5.py "a 1-hour-old calm forecast reads Good" runs at Dec 12 16:00 UTC, when the pinned wind map is
  20 h old, so its spots now get the old-forecast caution. The check is about the harbor forecast's age, so it now serves the wind map
  with a build time 1 h before its clock (the 46-hour case is unchanged). Other gate tests at a later clock (2027 closed seasons,
  test_plan_biting's Dec 23 page) may now show the wind map's age at the spots: their checks read words and closures, not "good".
