---
on:
  schedule: daily
  workflow_dispatch:
permissions:
  contents: read
  actions: read
engine: gemini
network:
  allowed:
    - defaults
    - filgoal.com
    - ticketsmarche.com
    - tazkarti.com
    - cairoopera.org
    - culturewheel.com
    - egypt.voxcinemas.com
    - moc.gov.eg
tools:
  edit:
  bash: true
  web-fetch:
safe-outputs:
  create-pull-request:
    title-prefix: "[concierge-ai] "
    draft: true
---

# Daily Cairo Concierge Update

Update the live concierge data in `www/data/daily-live.json` for guests at Holiday Inn Cairo Citystars (Nasr City, Cairo).

## Tasks
1. Read the current `www/data/daily-live.json` to match its exact JSON schema.
2. Fetch current Cairo events, concerts, football fixtures (especially Al Ahly and Egyptian League via `filgoal.com` and `tazkarti.com`), Cairo Opera House (`cairoopera.org`), El Sawy Culturewheel (`culturewheel.com`), TicketsMarche (`ticketsmarche.com`), VOX Cinemas Egypt (`egypt.voxcinemas.com`), and Egyptian Ministry of Culture theatres (`moc.gov.eg`).
3. Update `www/data/daily-live.json` with verified upcoming items, keeping both Arabic and English fields accurate. Never invent dates, prices, or links.
4. Validate `www/data/daily-live.json` with `python3 -m json.tool www/data/daily-live.json > /dev/null` before finishing.
