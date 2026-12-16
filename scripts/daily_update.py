#!/usr/bin/env python3
"""Daily automated updater for Holiday Inn Cairo Citystars Concierge Guide.
Fetches live football fixtures (Africa/Cairo time) and Nasr City weather,
prunes past-day played matches, and writes www/data/daily-live.json.
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

CAIRO_TZ = ZoneInfo("Africa/Cairo")
NOW_CAIRO = datetime.now(CAIRO_TZ)
TODAY_STR = NOW_CAIRO.strftime("%Y-%m-%d")

LEAGUES = [
    ("ksa.1", "saudi_pl", "ثمانية (Thmanyah)"),
    ("caf.champions", "caf_cl", "beIN SPORTS HD 6"),
    ("caf.confed", "caf_cc", "beIN SPORTS HD 6"),
    ("eng.1", "epl", "beIN SPORTS HD 1"),
    ("esp.1", "laliga", "beIN SPORTS HD 3"),
    ("ita.1", "seriea", "stc tv / STARZPLAY"),
    ("tur.1", "superlig", "beIN SPORTS TR"),
    ("ger.1", "bundesliga", "beIN SPORTS HD"),
    ("uefa.champions", "ucl", "beIN SPORTS HD"),
    ("uefa.europa", "uel", "beIN SPORTS HD"),
]


def fetch_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_weather():
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=30.0626&longitude=31.3456"
        "&current=temperature_2m,weather_code"
        "&daily=precipitation_probability_max"
        "&timezone=Africa%2FCairo&forecast_days=1"
    )
    try:
        data = fetch_json(url)
        temp = round(data["current"]["temperature_2m"])
        rain = data.get("daily", {}).get("precipitation_probability_max", [0])[0] or 0
        return {
            "ar": f"مدينة نصر: {temp}°م · فرصة أمطار {rain}%",
            "en": f"Nasr City: {temp}°C · {rain}% rain chance",
        }
    except Exception as exc:
        print("Weather fetch skipped:", exc)
        return None


ESPN_OK = 0


def fetch_matches():
    global ESPN_OK
    matches = []
    # Check today + next 3 days
    date_tokens = [(NOW_CAIRO + timedelta(days=d)).strftime("%Y%m%d") for d in range(0, 4)]
    seen = set()

    for espn_code, tour_id, default_channel in LEAGUES:
        events = []
        # One request per day: ESPN answered 400 Bad Request to the date-range form
        for day in date_tokens:
            url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/scoreboard?dates={day}"
            try:
                events.extend(fetch_json(url).get("events", []))
                ESPN_OK += 1
            except Exception as exc:
                print(f"Skip {espn_code} {day}: {exc}")

        for ev in events:
            ev_id = f"live_{espn_code}_{ev.get('id')}"
            if ev_id in seen:
                continue
            seen.add(ev_id)

            raw_date = ev.get("date", "")
            try:
                dt_utc = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                dt_cairo = dt_utc.astimezone(CAIRO_TZ)
            except Exception:
                continue

            match_date = dt_cairo.strftime("%Y-%m-%d")
            # Remove played matches from previous Cairo days
            if match_date < TODAY_STR:
                continue

            comp = (ev.get("competitions") or [{}])[0]
            competitors = comp.get("competitors") or []
            if len(competitors) < 2:
                continue

            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            home_name = home.get("team", {}).get("shortDisplayName") or home.get("team", {}).get("displayName", "")
            away_name = away.get("team", {}).get("shortDisplayName") or away.get("team", {}).get("displayName", "")

            status_type = comp.get("status", {}).get("type", {})
            state_str = status_type.get("state", "pre")
            completed = bool(status_type.get("completed", False))

            if completed or state_str == "post":
                status = "result"
                time_str = "FT"
                score = f"{home.get('score', '0')} - {away.get('score', '0')}"
            elif state_str == "in":
                status = "upcoming"
                time_str = dt_cairo.strftime("%H:%M")
                score = f"{home.get('score', '0')} - {away.get('score', '0')} (LIVE)"
            else:
                status = "upcoming"
                time_str = dt_cairo.strftime("%H:%M")
                score = "vs"

            # Keep only today's results or non-expired upcoming matches
            if status == "upcoming" and dt_cairo + timedelta(hours=2.5) < NOW_CAIRO:
                continue

            matches.append({
                "id": ev_id,
                "t": tour_id,
                "status": status,
                "date": match_date,
                "time": time_str,
                "home_ar": home_name,
                "home_en": home_name,
                "away_ar": away_name,
                "away_en": away_name,
                "score": score,
                "round_ar": dt_cairo.strftime("%d %b"),
                "round_en": dt_cairo.strftime("%b %d"),
                "channel": default_channel,
                "commentator_ar": "حسب القناة الناقلة",
                "commentator_en": "Per Broadcaster",
            })

    matches.sort(key=lambda m: (m["date"], m["time"]))
    return matches


OK_365 = False
# 365Scores competition id -> (our tournament id, TV channel). It gives Arabic names and club logos.
COMPETITIONS_365 = {
    552: ("egyptian_pl", "ON Sport"),
    649: ("saudi_pl", "ثمانية (Thmanyah)"),
    624: ("caf_cl", "beIN SPORTS HD 6"),
    627: ("caf_cc", "beIN SPORTS HD 6"),
    7: ("epl", "beIN SPORTS HD 1"),
    11: ("laliga", "beIN SPORTS HD 3"),
    17: ("seriea", "stc tv / STARZPLAY"),
    78: ("superlig", "beIN SPORTS TR"),
    25: ("bundesliga", "beIN SPORTS HD"),
    572: ("ucl", "beIN SPORTS HD"),
    573: ("uel", "beIN SPORTS HD"),
}


def fetch_365_day(day, lang_id):
    d = day.strftime("%d/%m/%Y")
    url = (
        "https://webws.365scores.com/web/games/allscores/"
        f"?appTypeId=5&langId={lang_id}&timezoneName=Africa/Cairo&userCountryId=131&sports=1"
        f"&startDate={d}&endDate={d}"
    )
    games = fetch_json(url, timeout=20).get("games") or []
    return [g for g in games if g.get("competitionId") in COMPETITIONS_365]


def logo_365(team):
    if not team.get("id"):
        return ""
    return (
        "https://imagecache.365scores.com/image/upload/f_png,w_96,h_96,c_limit,q_auto:eco,"
        f"d_Competitors:default1.png/v{team.get('imageVersion') or 1}/Competitors/{team['id']}"
    )


def fetch_365_matches():
    """All our leagues from 365Scores: Arabic + English names, logos, real kickoff times."""
    global OK_365
    matches = {}
    for offset in range(0, 4):
        day = NOW_CAIRO + timedelta(days=offset)
        try:
            games = fetch_365_day(day, 1)
            OK_365 = True
        except Exception as exc:
            print(f"Skip 365Scores {day:%Y-%m-%d}: {exc}")
            continue
        arabic = {}
        if games:
            try:
                arabic = {g["id"]: g for g in fetch_365_day(day, 27)}
            except Exception as exc:
                print(f"Arabic names unavailable {day:%Y-%m-%d}: {exc}")
        for g in games:
            try:
                tour, channel = COMPETITIONS_365[g["competitionId"]]
                dt = datetime.fromisoformat(g["startTime"]).astimezone(CAIRO_TZ)
                home, away = g["homeCompetitor"], g["awayCompetitor"]
                ar = arabic.get(g["id"], g)
                group = g.get("statusGroup")
                hs, as_ = int(home.get("score", -1)), int(away.get("score", -1))
                status, time_str, score = "upcoming", dt.strftime("%H:%M"), "vs"
                if group == 4 and hs >= 0 and as_ >= 0:
                    status, time_str, score = "result", "FT", f"{hs} - {as_}"
                elif group == 3 and hs >= 0 and as_ >= 0:
                    score = f"{hs} - {as_} (LIVE)"
                elif group != 2:
                    continue  # postponed, cancelled or unknown
                rnd = g.get("roundNum")
                matches[g["id"]] = {
                    "id": f"live_365_{g['id']}",
                    "t": tour,
                    "status": status,
                    "date": dt.strftime("%Y-%m-%d"),
                    "time": time_str,
                    "home_ar": ar["homeCompetitor"].get("name") or home["name"],
                    "home_en": home["name"],
                    "away_ar": ar["awayCompetitor"].get("name") or away["name"],
                    "away_en": away["name"],
                    "home_logo": logo_365(home),
                    "away_logo": logo_365(away),
                    "score": score,
                    "round_ar": f"الجولة {rnd}" if rnd else "",
                    "round_en": f"Round {rnd}" if rnd else "",
                    "channel": channel,
                    "commentator_ar": "حسب القناة الناقلة",
                    "commentator_en": "Per Broadcaster",
                }
            except Exception as exc:
                print("Skip one game:", exc)
    return list(matches.values())


def main():
    out_path = Path("www/data/daily-live.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Start from the existing file so events, theatre, cinema etc. survive.
    # A broken file raises here on purpose, rather than being overwritten.
    payload = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    payload["updated_cairo"] = NOW_CAIRO.strftime("%Y-%m-%d %H:%M")
    payload["today_cairo"] = TODAY_STR
    weather = fetch_weather()
    if weather:
        payload["weather"] = weather
    matches = fetch_365_matches()
    print(f"365Scores: {len(matches)} matches (source answered: {OK_365})")
    espn_ok = True
    if not OK_365:
        # Backup: ESPN (English names only, no Egyptian league); keep the Egyptian games we already had
        matches = fetch_matches()
        espn_ok = bool(ESPN_OK)
        kept = [m for m in payload.get("matches", [])
                if m.get("date", "") >= TODAY_STR and (not matches or m.get("t") == "egyptian_pl")]
        matches += kept
    payload["matches"] = sorted(matches, key=lambda m: (m["date"], m["time"]))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"espn_ok={'true' if espn_ok else 'false'}\n")
            fh.write(f"egypt_ok={'true' if OK_365 else 'false'}\n")
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {out_path}: {len(payload.get('matches', []))} matches for {TODAY_STR}+")


if __name__ == "__main__":
    main()
