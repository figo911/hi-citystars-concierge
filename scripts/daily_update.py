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
    ("egy.1", "egyptian_pl", "ON Time Sports 1"),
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
    matches = fetch_matches()
    if matches:
        payload["matches"] = matches
    else:
        payload["matches"] = [m for m in payload.get("matches", []) if m.get("date", "") >= TODAY_STR]
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"espn_ok={'true' if ESPN_OK else 'false'}\n")
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {out_path}: {len(payload.get('matches', []))} matches for {TODAY_STR}+")


if __name__ == "__main__":
    main()
