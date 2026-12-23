# The predicted days' file

What the app reads for predicted water temperatures (spec: "Prediction map, next 3 days" and "Next 2 days of water at a spot"). It holds finished numbers only.
How they are made is not described here, and must not be: not in this repository, its pull requests, comments or logs.

**State:** built, switched off (`CFG.ahead` in web/app.js). Nothing is downloaded while `url` is empty. `map` shows the Predicted row on the Temps button; `line` shows
the one line on a spot. Each turns on by itself, and only after Kyle's yes.

## Shape

One JSON file, replaced once a day. Only the newest is kept online.

| Key | What it is |
|---|---|
| `v` | 1 |
| `made` | When it was made, UTC: `"2026-12-24T00:45:00Z"`. Every new file has a later time than the last; the app ignores one that isn't newer |
| `why` | `null`. `"cloud"` only when `maps` is empty because there was no clear satellite reading |
| `start` | `{ "am": day, "pm": day }`: the day of the newest clear reading each time of day starts from, given even when `maps` is empty. `null` if there is none |
| `held` | Optional `[n, m]`: "at least n times in m". Left out, the app says nothing about it |
| `grid` | `{ lat0, lon0, res, nx, ny }` in degrees. Rows run south to north and columns west to east, as in app.json. About 0.02° |
| `maps` | Up to six of `{ day, part, t, w }` |
| `spots` | `{ "r209": { "am": { day, f }, "pm": { day, f } } }`: for a spot by its id, the day and °F of the clear reading it starts from |

- Days are Pacific calendar dates. `part` is `"am"` (midnight to 8 AM) or `"pm"` (noon to 4 PM), Pacific.
- `t`: `"t16:"` and base64, one byte a cell: °F = 45 + 0.16 × byte; 255 is blank.
- `w`: `"u8:"` and base64, one byte a cell: how far off it may be either way, in tenths of a °F; 0 is blank.
- The maker carries values at least two cells onto land, so the coast isn't striped. The app cuts the land out.
- A day or time that isn't good enough is left out of `maps`. Today's map is never repeated under a later date.
- A place that isn't good enough is blank. So is a spot in `spots` whose own reading is missing or more than two days before `made`, so the spot's line and the map agree.
- If making it fails for any other reason, no file is sent. The app then says how long ago the last one came.

## What the app refuses

The whole file, keeping the last good one: another version; a missing, unreadable or far-future `made`; a grid outside the chart's area or too large; a map whose size doesn't
match the grid; the same day and time twice; a day before `made` or more than four days after; a `start` after `made`; no maps without the reason `"cloud"`, or maps with one.
Single cells outside 46 to 82°F, or with no width or one over 10°F, are blank.

## Saved copy

The app keeps the last good file on the phone and shows it first, whatever address it came from. Each map goes away when its hours have passed.

Tests: tools/test_ahead_map.py, with made-up numbers only.
