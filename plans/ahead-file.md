# The predicted days' file

What the app reads for predicted water temperatures (spec: "Prediction map, next 3 days" and "Next 2 days of water at a spot"). It holds finished numbers only.
How they're made is private: never in this repository, its pull requests, comments or logs. Tests use made-up numbers and a made-up count.

**State:** built, switched off (`CFG.ahead` in web/app.js). Nothing is downloaded while `url` is empty. `map` shows the Predicted row on the Temps button; `line` is for
the one line on a spot, built separately. Each turns on by itself, and only after Kyle's yes.

**Address:** our own server, never this repository or another kylenelson-git.github.io page (there sw.js would answer with the copy from the last opening first). It must be listed
under `connect-src` in web/index.html, as the Friends server already is, and answer other sites' requests (CORS).

## Shape

One JSON file. Only the newest is kept online.

| Key | What it is |
|---|---|
| `v` | 1 |
| `made` | When it was made, UTC: `"2026-12-24T00:45:00Z"`. Always later than the file before; the app ignores one that isn't newer. Made before noon Pacific, it counts as the evening before's |
| `why` | `null`; when `maps` is empty, `"cloud"` for want of a clear reading, or `"paused"` when we stopped them |
| `start` | `{ "am": day, "pm": day }`: the day named after "Predicted from", given even when `maps` is empty. `null` if there is none |
| `held` | Optional `[n, m]`: shown as "at least n times in m". Left out, the app says nothing about it |
| `grid` | `{ lat0, lon0, res, nx, ny }` in degrees. Rows run south to north and columns west to east, as in app.json |
| `maps` | Up to six of `{ day, part, t, w }` |
| `spots` | `{ "<spot id>": { "am": { day, f }, "pm": { day, f } } }`: a spot's last clear reading. Always sent, however old, because the spot's line names its day |

- Days are Pacific calendar dates. `part` is `"am"` (midnight to 8 AM) or `"pm"` (noon to 4 PM), Pacific standard time.
- **To do before March 14, 2027:** in daylight time those hours read 1 to 9 AM and 1 to 5 PM on a phone. The app's words and the time a map goes away must follow, with the
  hours sent for each map. Until that's built, no file is sent for a day in daylight time.
- `t`: `"t16:"` and base64, one byte a cell: °F = 45 + 0.16 × byte; 255 is blank.
- `w`: `"u8:"` and base64, one byte a cell: how far off it may be either way, in tenths of a °F; 0 is blank.
- Values run at least two cells onto land, so the coast isn't striped. The app cuts the land out.
- A map that isn't there is left out, and a place that isn't known is blank. The app never fills either in.

## What the app refuses

The whole file, keeping the last good one: another version; a `made` that's missing, unreadable or over an hour ahead; a grid outside the chart's area or too large; a map
whose size doesn't match the grid; more than six maps, or the same day and time twice; a day before `made` or more than three days after; a day that isn't on the calendar;
a `start` after `made`; no maps without a reason, or maps with one.

Blank: cells outside 46 to 82°F, or with no width or one over 10°F; and the water around a listed spot whose reading is missing or more than two days old, so the map
and the spot's line agree.

## Saved copy

The app keeps the last good file on the phone, in one place whatever its address, and shows it first. While Go To's panel shows, predicted days wait for its Full map. Each map goes away when its hours have passed.

Tests: tools/test_ahead_map.py.
