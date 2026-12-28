# The free app's last day

Requirement: "The free app's last screen" (Kyle's yes, Dec 28, 2026). Code: `END` and the lines that name it in `web/app.js`; `#endCard`, `#endS` and `#endGrp` in `web/index.html`;
the look at the end of `web/home.css`. Test: `tools/test_last_screen.py`. **No day is set**, so nothing of it shows or asks anything.

- **To set the day:** in `web/index.html`, `<meta name="sfc-end" content='{"last":"2027-04-01"}'>` (the date is only an example), as a normal release, out more than 30 days before it. To move it: the same line again.
  To take it back: `{}`. `"over": true` beside the date says it has ended, whatever a phone's clock says.
- **What follows from the day, all Pacific time:** the card on Home from 30 days before; the last day runs until 4 AM the next morning; then the screen at each opening, and ocean data "not included" without a request for it;
  groups and chat stop 30 days after the last day (leaving a group, deleting a post and stopping a shared location still go through).
- **What day it is** comes from our own site: one HEAD request for `data/stamps.json` at each opening, only while a day is set. Only the answer's time is read, so that file has to stay on the site afterwards.
  Without a signal, the phone's clock counts for 45 days after the last answer, put right by how far it was off then.
- **Another edition** (`sfc-site` with an edition) never shows any of it.
- The new app's address is `END_APP`.
