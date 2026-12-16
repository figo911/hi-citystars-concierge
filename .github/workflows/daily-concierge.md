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
- Never invent dates, prices, or links. Keep both Arabic and English fields accurate.
- Always finish by calling `create-pull-request` with your updated `www/data/daily-live.json`.

## Tasks
1. Read `www/data/daily-live.json` to match its exact JSON schema.
2. 2. Fetch upcoming Cairo events, concerts, football (Al Ahly & Egyptian League), theatre, and cinema from: `filgoal.com`, `tazkarti.com`, `cairoopera.org`, `culturewheel.com`, `ticketsmarche.com`, `kairooo.com` (`https://www.kairooo.com/` for parties/music and `https://www.kairooo.com/?categories=theatre` for plays/dance/comedy), `egypt.voxcinemas.com`, and `moc.gov.eg` (using `web-fetch` or `curl -sL --max-time 15`). For every event in `theatres`, include its verified poster URL in `img` (e.g., `data.kairooo.com/event-pictures/...`, `cairoopera.org/media/...`, or `d3vzzcunewy153.cloudfront.net/...`) along with `eventDate`, `eventTime`, `price`, and `url`.
   - Also search the same sources for **singers and bands performing live** (`"kind": "live"`), **parties** (`"kind": "party"`) and **New Year's Eve parties and hotel galas** (`"kind": "nye"`, `"eventDate": "2026-12-31"` when that is the confirmed date). Put all of them in the `theatres` array, each with a unique `id`, `kind`, `title_ar`, `title_en`, `eventDate`, `eventTime`, `price` and `url`. Skip any event whose date or link you cannot verify, and do not add an event that is already in the file.
3. Update `www/data/daily-live.json` with verified updates from the sites that responded, and update its timestamp.
4. Validate JSON with `python3 -m json.tool www/data/daily-live.json > /dev/null`, then create the pull request via `create-pull-request`.
