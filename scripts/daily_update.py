#!/usr/bin/env python3
"""Daily automated updater for Holiday Inn Cairo Citystars Concierge Guide.
Fetches live football fixtures (Africa/Cairo time) and Nasr City weather,
prunes past-day played matches, and writes www/data/daily-live.json.
"""
import json
import os
import re
import unicodedata
import time
import urllib.request
from difflib import SequenceMatcher
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    ("fra.1", "ligue1", "beIN SPORTS HD"),
    ("uefa.champions", "ucl", "beIN SPORTS HD"),
    ("uefa.europa.conf", "uecl", "beIN SPORTS HD"),
    ("fifa.cwc", "fifa_club_wc", "FIFA+"),
    ("fifa.ic", "fifa_intercontinental", "FIFA+"),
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
ESPN_SUCCESS_TOURNAMENTS = set()
TEAM_NAMES_AR = {
    "Al Ahly": "الأهلي",
    "Zamalek": "الزمالك",
    "Pyramids FC": "بيراميدز",
    "Smouha": "سموحة",
    "Al Masry": "المصري",
    "Ghazl El Mahalla": "غزل المحلة",
    "ENPPI": "إنبي",
    "Petrojet": "بتروجت",
    "Asyut Petroleum": "بترول أسيوط",
    "Tala'ea El Gaish": "طلائع الجيش",
    "El Gouna": "الجونة",
    "Wadi Degla": "وادي دجلة",
    "Al Ittihad Alexandria": "الاتحاد السكندري",
    "Al Mokawloon Al Arab": "المقاولون العرب",
    "Modern Sport FC": "مودرن سبورت",
    "National Bank": "البنك الأهلي",
    "Ceramica Cleopatra": "سيراميكا كليوباترا",
    "El Qanah": "القناة",
    "Abou Qir Fertilizers": "أبو قير للأسمدة",
    "Al Fateh": "الفتح",
    "Al Kholood": "الخلود",
    "Al Shabab": "الشباب",
    "Neom SC": "نيوم",
    "Al Nassr": "النصر",
    "Al Hilal": "الهلال",
    "Al Ittihad": "الاتحاد",
    "Al Riyadh": "الرياض",
    "Al Khaleej": "الخليج",
    "Al Taawoun": "التعاون",
    "Al Faisaly": "الفيصلي",
    "Liverpool": "ليفربول",
    "Manchester City": "مانشستر سيتي",
    "Arsenal": "أرسنال",
    "Chelsea": "تشيلسي",
    "Manchester United": "مانشستر يونايتد",
    "Tottenham": "توتنهام",
    "Newcastle United": "نيوكاسل يونايتد",
    "Aston Villa": "أستون فيلا",
    "Fulham": "فولهام",
    "Brentford": "برينتفورد",
    "Crystal Palace": "كريستال بالاس",
    "Bournemouth": "بورنموث",
    "Leeds United": "ليدز يونايتد",
    "Barcelona": "برشلونة",
    "Real Madrid": "ريال مدريد",
    "Atlético Madrid": "أتلتيكو مدريد",
    "Real Betis": "ريال بيتيس",
    "Valencia": "فالنسيا",
    "Celta Vigo": "سيلتا فيجو",
    "AC Milan": "ميلان",
    "Inter Milan": "إنتر ميلان",
    "Juventus": "يوفنتوس",
    "Napoli": "نابولي",
    "AS Roma": "روما",
    "Lazio": "لاتسيو",
    "Bayern Munich": "بايرن ميونخ",
    "Borussia Dortmund": "بوروسيا دورتموند",
    "Bayer Leverkusen": "باير ليفركوزن",
    "RB Leipzig": "لايبزيغ",
    "Werder Bremen": "فيردر بريمن",
    "Galatasaray": "غلطة سراي",
    "Fenerbahçe": "فنربخشة",
    "Beşiktaş": "بشكتاش",
    "Trabzonspor": "طرابزون سبور",
    "Raja Casablanca": "الرجاء الرياضي",
    "CR Belouizdad": "شباب بلوزداد"
}


def team_name_ar(name):
    return TEAM_NAMES_AR.get(name, name)


def fetch_event_goals(espn_code, event_id, home_id, away_id):
    """Fetch scorer and minute from ESPN event summary when available."""
    try:
        summary = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/summary?event={event_id}", timeout=10)
        goals = []
        for play in summary.get("scoringPlays") or []:
            participants = play.get("participants") or []
            athlete = (participants[0].get("athlete") or {}) if participants else {}
            scorer = athlete.get("displayName") or athlete.get("fullName") or ""
            team_id = str((play.get("team") or {}).get("id") or "")
            minute = (play.get("clock") or {}).get("displayValue") or ""
            if not minute:
                period = (play.get("period") or {}).get("number")
                minute = f"{period}'" if period else ""
            if scorer:
                goals.append({"scorer": scorer, "scorer_en": scorer, "scorer_ar": scorer, "minute": minute, "teamLabel": "home" if team_id == str(home_id) else ("away" if team_id == str(away_id) else "")})
        return goals
    except Exception as exc:
        print(f"Goal details unavailable for {event_id}: {exc}")
        return []


def fetch_matches():
    global ESPN_OK
    matches = []
    # Rolling two-week window for upcoming fixtures of major clubs.
    date_tokens = [(NOW_CAIRO + timedelta(days=d)).strftime("%Y%m%d") for d in range(0, 61)]
    seen = set()

    for espn_code, tour_id, default_channel in LEAGUES:
        events = []
        # ESPN date-range requests have returned HTTP 400, so fetch each day concurrently.
        def load_day(day):
            url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/scoreboard?dates={day}"
            return day, fetch_json(url).get("events", [])
        with ThreadPoolExecutor(max_workers=12) as pool:
            futures = {pool.submit(load_day, day): day for day in date_tokens}
            successful_days = 0
            for future in as_completed(futures):
                day = futures[future]
                try:
                    _, day_events = future.result()
                    events.extend(day_events)
                    ESPN_OK += 1
                    successful_days += 1
                except Exception as exc:
                    print(f"Skip {espn_code} {day}: {exc}")
        if successful_days == len(date_tokens):
            ESPN_SUCCESS_TOURNAMENTS.add(tour_id)
        if successful_days < len(date_tokens):
            print(f"WARNING: {tour_id}: {successful_days}/{len(date_tokens)} date requests succeeded")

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

            home_team = home.get("team", {})
            away_team = away.get("team", {})
            goals = fetch_event_goals(espn_code, ev.get("id"), home_team.get("id"), away_team.get("id")) if state_str in ("in", "post") else []
            matches.append({
                "id": ev_id,
                "t": tour_id,
                "status": status,
                "date": match_date,
                "time": time_str,
                "home_ar": team_name_ar(home_name),
                "home_en": home_name,
                "home_logo": home_team.get("logo") or ((home_team.get("logos") or [{}])[0].get("href")),
                "away_ar": team_name_ar(away_name),
                "away_en": away_name,
                "away_logo": away_team.get("logo") or ((away_team.get("logos") or [{}])[0].get("href")),
                "score": score,
                "goals": goals,
                "round_ar": dt_cairo.strftime("%d %b"),
                "round_en": dt_cairo.strftime("%b %d"),
                "channel": default_channel,
                "commentator_ar": "حسب القناة الناقلة",
                "commentator_en": "Per Broadcaster",
            })

    matches.sort(key=lambda m: (m["date"], m["time"]))
    return matches


EGYPT_OK = False
EGYPT_COMPETITION_ID = 552  # Egyptian Premier League on 365Scores


def fetch_365_day(day, lang_id):
    d = day.strftime("%d/%m/%Y")
    url = (
        "https://webws.365scores.com/web/games/allscores/"
        f"?appTypeId=5&langId={lang_id}&timezoneName=Africa/Cairo&userCountryId=131&sports=1"
        f"&startDate={d}&endDate={d}"
    )
    games = fetch_json(url, timeout=20).get("games") or []
    return [g for g in games if g.get("competitionId") == EGYPT_COMPETITION_ID]


def fetch_egyptian_league():
    """Egyptian Premier League from 365Scores (ESPN rejects egy.1)."""
    global EGYPT_OK
    matches = {}
    successful_days = 0
    for offset in range(0, 61):
        day = NOW_CAIRO + timedelta(days=offset)
        try:
            games = fetch_365_day(day, 1)
            successful_days += 1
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
                    "t": "egyptian_pl",
                    "status": status,
                    "date": dt.strftime("%Y-%m-%d"),
                    "time": time_str,
                    "home_ar": ar["homeCompetitor"].get("name") or home["name"],
                    "home_en": home["name"],
                    "away_ar": ar["awayCompetitor"].get("name") or away["name"],
                    "away_en": away["name"],
                    "score": score,
                    "round_ar": f"الجولة {rnd}" if rnd else "",
                    "round_en": f"Round {rnd}" if rnd else "",
                    "channel": "ON Sport",
                    "commentator_ar": "حسب القناة الناقلة",
                    "commentator_en": "Per Broadcaster",
                }
            except Exception as exc:
                print("Skip one Egyptian game:", exc)
    EGYPT_OK = successful_days == 61
    print(f"365Scores coverage: {successful_days}/61 days")
    return list(matches.values())


def _club_key(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    words = [w for w in re.split(r"[^a-z0-9]+", s) if w and w not in {"fc", "sc", "cf", "club", "al", "el", "sk", "fk", "ac", "as"}]
    return "".join(words)


def _club_score(a, b):
    a, b = _club_key(a), _club_key(b)
    if not a or not b:
        return 0
    if a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a)):
        return 1
    return SequenceMatcher(None, a, b).ratio()


def _logo_365(team):
    return (
        "https://imagecache.365scores.com/image/upload/f_png,w_96,h_96,c_limit,q_auto:eco,"
        f"d_Competitors:default1.png/v{team.get('imageVersion') or 1}/Competitors/{team['id']}"
    )


def enrich_from_365(matches):
    """Add Arabic club names, logos, real kickoff times and the live-score id from 365Scores."""
    def load(day, lang):
        d = datetime.strptime(day, "%Y-%m-%d").strftime("%d/%m/%Y")
        url = ("https://webws.365scores.com/web/games/allscores/"
               f"?appTypeId=5&langId={lang}&timezoneName=Africa/Cairo&userCountryId=131&sports=1&startDate={d}&endDate={d}")
        return fetch_json(url, timeout=20).get("games") or []

    def one_day(day):
        try:
            return day, load(day, 1), {g["id"]: g for g in load(day, 27)}
        except Exception as exc:
            print(f"365Scores names/logos unavailable {day}: {exc}")
            return day, [], {}

    days = sorted({m["date"] for m in matches if m.get("date", "") >= TODAY_STR})
    matched = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        for day, games, arabic in pool.map(one_day, days):
            for m in matches:
                if m.get("date") != day:
                    continue
                best, best_score = None, 0
                for g in games:
                    if m.get("id") == f"live_365_{g['id']}":
                        best, best_score = g, 9
                        break
                    h = _club_score(m.get("home_en"), g["homeCompetitor"].get("name"))
                    a = _club_score(m.get("away_en"), g["awayCompetitor"].get("name"))
                    if min(h, a) < 0.5 or max(h, a) < 0.8:
                        continue
                    if re.search(r"U\d\d|Women|\(W\)", g["homeCompetitor"].get("name", "")):
                        continue
                    if h + a > best_score:
                        best, best_score = g, h + a
                if not best:
                    continue
                matched += 1
                ar = arabic.get(best["id"], {})
                m["sid"] = f"live_365_{best['id']}"
                for side in ("home", "away"):
                    team = best[f"{side}Competitor"]
                    name_ar = (ar.get(f"{side}Competitor") or {}).get("name")
                    if name_ar:
                        m[f"{side}_ar"] = name_ar
                    if team.get("id"):
                        m[f"{side}_logo"] = _logo_365(team)
                if m.get("status") == "upcoming" and best.get("statusGroup") == 2:
                    m["time"] = datetime.fromisoformat(best["startTime"]).astimezone(CAIRO_TZ).strftime("%H:%M")
    print(f"365Scores names/logos: matched {matched} of {len(matches)} matches")


# The only teams shown on the site: every match they play, in any competition.
# 365Scores team id -> (English name, Arabic name). To add a team, add one line here and in TEAMS in www/index.html.
TEAMS_365 = {
    8200: ("Al Ahly", "الأهلي"),
    8201: ("Zamalek", "الزمالك"),
    22143: ("Pyramids FC", "بيراميدز"),
    5100: ("Egypt", "منتخب مصر"),
    131: ("Real Madrid", "ريال مدريد"),
    132: ("Barcelona", "برشلونة"),
    480: ("Paris Saint-Germain", "باريس سان جيرمان"),
    110: ("Manchester City", "مانشستر سيتي"),
    106: ("Chelsea", "تشيلسي"),
    104: ("Arsenal", "أرسنال"),
    5457: ("Al-Hilal", "الهلال"),
    7549: ("Al-Nassr", "النصر"),
    8593: ("Al-Ittihad", "الاتحاد"),
    8946: ("Al-Ahli", "الأهلي السعودي"),
}
# Teams shown only in one competition (365Scores competition id). 649 = Saudi Pro League
ONLY_IN_365 = {5457: 649, 7549: 649, 8593: 649, 8946: 649}
COMP_365 = {
    649: ("saudi_pl", "ثمانية (Thmanyah)"),
    552: ("egyptian_pl", "ON Sport"),
    553: ("egypt_cup", "ON Sport"),
    7808: ("capital_cup", "ON Sport"),
    624: ("caf_cl", "beIN SPORTS"),
    627: ("caf_cc", "beIN SPORTS"),
    7: ("epl", "beIN SPORTS"),
    11: ("laliga", "beIN SPORTS"),
    35: ("ligue1", "beIN SPORTS"),
    572: ("ucl", "beIN SPORTS"),
    573: ("uel", "beIN SPORTS"),
}


def _team_games(team_id, kind, lang):
    url = (f"https://webws.365scores.com/web/games/{kind}/?competitors={team_id}"
           f"&appTypeId=5&langId={lang}&timezoneName=Africa/Cairo&userCountryId=131")
    for attempt in (1, 2, 3):
        try:
            return fetch_json(url, timeout=20).get("games") or []
        except Exception:
            if attempt == 3:
                raise
            time.sleep(3 * attempt)


def fetch_team_matches():
    """All matches of the chosen teams, any competition. None if any request fails."""
    out = {}
    for team_id in TEAMS_365:
        for kind in ("results", "fixtures"):  # results: today's finished games
            try:
                games = _team_games(team_id, kind, 1)
                arabic = {g["id"]: g for g in _team_games(team_id, kind, 27)}
            except Exception as exc:
                print(f"365Scores {kind} failed for {TEAMS_365[team_id][0]}: {exc}")
                return None
            for g in games:
                dt = datetime.fromisoformat(g["startTime"]).astimezone(CAIRO_TZ)
                date = dt.strftime("%Y-%m-%d")
                if date < TODAY_STR:
                    continue
                home, away = g["homeCompetitor"], g["awayCompetitor"]
                if team_id not in (home.get("id"), away.get("id")):
                    continue
                if ONLY_IN_365.get(team_id, g.get("competitionId")) != g.get("competitionId"):
                    continue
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
                tour, channel = COMP_365.get(g.get("competitionId"), ("other_cups", "—"))
                if 5100 in (home.get("id"), away.get("id")):
                    tour = "egypt_nt"
                m = {
                    "id": f"live_365_{g['id']}", "sid": f"live_365_{g['id']}",
                    "t": tour, "status": status, "date": date, "time": time_str, "score": score,
                    "comp_en": (g.get("competitionDisplayName") or "").strip(),
                    "comp_ar": (ar.get("competitionDisplayName") or g.get("competitionDisplayName") or "").strip(),
                    "round_en": "", "round_ar": "", "channel": channel,
                    "commentator_ar": "حسب القناة الناقلة", "commentator_en": "Per Broadcaster",
                }
                for side, team in (("home", home), ("away", away)):
                    known = TEAMS_365.get(team.get("id"))
                    m[f"{side}_en"] = known[0] if known else team["name"]
                    m[f"{side}_ar"] = known[1] if known else (ar[f"{side}Competitor"].get("name") or team["name"])
                    m[f"{side}_logo"] = _logo_365(team)
                out[g["id"]] = m
    return sorted(out.values(), key=lambda m: (m["date"], m["time"]))


def write_outputs(ok):
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"espn_ok=true\negypt_ok={'true' if ok else 'false'}\n")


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
    team_matches = fetch_team_matches()
    if team_matches or payload.get("team_fixtures"):
        if team_matches:
            payload["matches"] = team_matches
            payload["team_fixtures"] = True
            for old in ("fixtures_window_days", "fixture_sources"):
                payload.pop(old, None)
        else:  # keep the last good list rather than bringing back every league
            payload["matches"] = [m for m in payload.get("matches", []) if m.get("date", "") >= TODAY_STR]
        write_outputs(bool(team_matches))
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Updated {out_path}: {len(payload['matches'])} matches for {TODAY_STR}+ (source ok: {bool(team_matches)})")
        return
    matches = fetch_matches()
    egyptian = fetch_egyptian_league()
    print(f"Egyptian league: {len(egyptian)} matches (source answered: {EGYPT_OK})")
    if not EGYPT_OK:  # keep existing Egyptian fixtures if the 365Scores source is unavailable
        egyptian = [m for m in payload.get("matches", [])
                    if m.get("t") == "egyptian_pl" and m.get("date", "") >= TODAY_STR] + egyptian
    # Keep competitions without an active feed, and preserve old data for any feed that failed.
    refreshed_tournaments = set(ESPN_SUCCESS_TOURNAMENTS)
    if EGYPT_OK:
        refreshed_tournaments.add("egyptian_pl")
    preserved = [
        m for m in payload.get("matches", [])
        if m.get("date", "") >= TODAY_STR and m.get("t") not in refreshed_tournaments
    ]
    unique = {}
    for match in preserved + matches + egyptian:
        key = (match.get("date", ""), match.get("t", ""), match.get("home_en", "").strip().casefold(), match.get("away_en", "").strip().casefold())
        if key not in unique:
            unique[key] = match
        else:
            # Prefer non-empty new source fields, but never erase an existing score or goal list with blanks.
            unique[key].update({k: v for k, v in match.items() if v not in (None, "", [], "vs")})
    matches = sorted(unique.values(), key=lambda m: (m["date"], m["time"]))
    enrich_from_365(matches)
    payload["matches"] = matches
    payload["fixtures_window_days"] = 60
    payload["fixture_sources"] = {
        "espn_tournaments_refreshed": sorted(ESPN_SUCCESS_TOURNAMENTS),
        "egyptian_premier_league_refreshed": bool(EGYPT_OK),
        "note": "Competitions without a confirmed automatic feed retain existing fixtures; verify their schedules manually."
    }
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"espn_ok={'true' if ESPN_OK else 'false'}\n")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"egypt_ok={'true' if EGYPT_OK else 'false'}\n")
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated {out_path}: {len(payload.get('matches', []))} matches for {TODAY_STR}+")


if __name__ == "__main__":
    main()
