---
on:
  schedule: daily
  workflow_dispatch:
strict: false
features:
  dangerously-disable-sandbox-agent: true
sandbox:
  agent: false
permissions:
  contents: read
  actions: read
engine:
  id: gemini
  model: gemini-3.5-flash-lite
tools:
  edit:
  bash: ["python3", "curl", "safeoutputs", "git"]
  web-fetch:
safe-outputs:
  threat-detection: false
  create-pull-request:
    title-prefix: "[concierge-ai] "
    draft: false
---

# Daily Cairo Concierge Update

Update `www/data/daily-live.json` for guests at Holiday Inn Cairo Citystars (Nasr City, Cairo).

## Rules
- **Do NOT call `report_incomplete`** if some websites block requests or time out. Simply skip any unreachable site and use the sources that respond.
- **Never add, edit or remove anything in `matches`.** Football fixtures come from a separate job. Leave that key exactly as it is.
- **Never add, edit or remove anything in `cinema`.** Do not publish showtimes or ticket prices for films. Leave that key exactly as it is.
- **Never invent an event, date, time, price, link or photo.** Add an event only if you opened that event's own page in this run and the page shows the same date you are writing. A homepage, category page or search page is not enough.
- `url` must be that event's own page. `img` must be a photo taken from that same page; if it has none, leave `img` out. Never reuse another event's photo.
- If the page does not show a price or a time, leave that field out.
- If you cannot verify any new event, change nothing and say so. An empty update is better than a wrong one.

## Tasks
1. Read `www/data/daily-live.json` to match its exact JSON schema.
2. Look for upcoming Cairo events on: `tazkarti.com`, `cairoopera.org`, `culturewheel.com`, `ticketsmarche.com`, `kairooo.com` (`https://www.kairooo.com/` for parties/music and `https://www.kairooo.com/?categories=theatre` for plays/dance/comedy) and `moc.gov.eg` (using `web-fetch` or `curl -sL --max-time 15`). Include theatre, **singers and bands performing live** (`"kind": "live"`), **parties** (`"kind": "party"`) and **New Year's Eve parties and hotel galas** (`"kind": "nye"`).
3. Put verified events in the `theatres` array, each with a unique `id`, `kind`, `title_ar`, `title_en`, `eventDate`, `url`, and, when the page shows them, `eventTime`, `price` and `img`. Do not add an event that is already in the file. Update `updated_cairo`.
4. Validate JSON with `python3 -m json.tool www/data/daily-live.json > /dev/null`, then create the pull request via `create-pull-request`. In the pull request description, list each added event with its date and source link.
