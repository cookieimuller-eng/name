import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

app = FastAPI(title="Google-Based Multilingual Weather App")

SERPAPI_KEY = os.getenv("SERPAPI_KEY", "").strip()
BASE_DIR = Path(__file__).parent

# WMO Weather Code translations (Persian, English, Arabic) + icons for fallback mode
WMO_MAP = {
    0:  {"fa": "صاف و آفتابی",       "en": "Clear sky",             "ar": "سماء صافية",            "icon": "☀️"},
    1:  {"fa": "عمدتاً صاف",          "en": "Mainly clear",          "ar": "صافٍ غالباً",           "icon": "🌤️"},
    2:  {"fa": "نیمه‌ابری",           "en": "Partly cloudy",         "ar": "غائم جزئياً",          "icon": "⛅"},
    3:  {"fa": "ابری",                "en": "Overcast",              "ar": "غائم",                 "icon": "☁️"},
    45: {"fa": "مه‌آلود",             "en": "Fog",                   "ar": "ضباب",                 "icon": "🌫️"},
    48: {"fa": "مه یخ‌زده",           "en": "Depositing rime fog",   "ar": "ضباب متجمد",           "icon": "🌫️"},
    51: {"fa": "نم‌نم باران خفیف",    "en": "Light drizzle",         "ar": "رذاذ خفيف",            "icon": "🌦️"},
    53: {"fa": "نم‌نم باران متوسط",   "en": "Moderate drizzle",      "ar": "رذاذ معتدل",           "icon": "🌦️"},
    55: {"fa": "نم‌نم باران شدید",    "en": "Dense drizzle",         "ar": "رذاذ كثيف",            "icon": "🌧️"},
    61: {"fa": "باران خفیف",          "en": "Slight rain",           "ar": "مطر خفيف",             "icon": "🌦️"},
    63: {"fa": "باران متوسط",         "en": "Moderate rain",         "ar": "مطر معتدل",            "icon": "🌧️"},
    65: {"fa": "باران شدید",          "en": "Heavy rain",            "ar": "مطر غزير",             "icon": "⛈️"},
    71: {"fa": "برف خفیف",            "en": "Slight snow",           "ar": "ثلج خفيف",             "icon": "🌨️"},
    73: {"fa": "برف متوسط",           "en": "Moderate snow",         "ar": "ثلج معتدل",            "icon": "❄️"},
    75: {"fa": "برف سنگین",           "en": "Heavy snow",            "ar": "ثلج كثيف",             "icon": "❄️"},
    80: {"fa": "رگبار باران خفیف",    "en": "Slight rain showers",   "ar": "زخات مطر خفيفة",       "icon": "🌦️"},
    81: {"fa": "رگبار باران",         "en": "Moderate rain showers", "ar": "زخات مطر معتدلة",      "icon": "🌧️"},
    82: {"fa": "رگبار شدید",          "en": "Violent rain showers",  "ar": "زخات مطر عنيفة",       "icon": "⛈️"},
    95: {"fa": "رعدوبرق",             "en": "Thunderstorm",          "ar": "عاصفة رعدية",          "icon": "⛈️"},
    96: {"fa": "رعدوبرق همراه با تگرگ", "en": "Thunderstorm with hail", "ar": "عاصفة رعدية مع برد", "icon": "⛈️"},
}

WEEKDAYS = {
    "fa": ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه", "شنبه", "یک‌شنبه"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "ar": ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"],
}


def c_to_f(val: Optional[float]) -> Optional[int]:
    if val is None:
        return None
    return round((val * 9 / 5) + 32)


def f_to_c(val: Optional[float]) -> Optional[int]:
    if val is None:
        return None
    return round((val - 32) * 5 / 9)


def parse_number(text: object) -> Optional[float]:
    if text is None:
        return None
    s = "".join(ch for ch in str(text) if ch.isdigit() or ch in ".-")
    try:
        return float(s) if s else None
    except ValueError:
        return None


@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    html_path = BASE_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/search")
async def search_locations(
    q: str = Query(..., min_length=1),
    lang: str = Query("fa", pattern="^(fa|en|ar)$"),
):
    """
    Search cities, towns, and villages worldwide (including all of Iran)
    using multilingual geocoding (supports Persian, English, and Arabic queries).
    """
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": q, "count": 10, "language": lang, "format": "json"}

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, params=params)
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail="Geocoding service error")
        data = resp.json()

    results = []
    for item in data.get("results", []):
        results.append({
            "name": item.get("name"),
            "admin1": item.get("admin1", ""),
            "country": item.get("country", ""),
            "country_code": item.get("country_code", ""),
            "lat": item.get("latitude"),
            "lon": item.get("longitude"),
        })
    return {"results": results}


async def fetch_from_google_web(city: str, lang: str, unit: str) -> Optional[dict]:
    """
    Retrieves the live Google Search web weather widget ('answer_box' -> 'weather_result')
    via SerpApi with hl=fa|en|ar. Works for Iranian cities/towns and worldwide.
    """
    if not SERPAPI_KEY:
        return None

    query_prefix = {"fa": "آب و هوای", "en": "weather", "ar": "الطقس في"}.get(lang, "weather")
    params = {
        "engine": "google",
        "q": f"{query_prefix} {city}",
        "hl": lang,
        "google_domain": "google.com",
        "api_key": SERPAPI_KEY,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get("https://serpapi.com/search.json", params=params)
        if resp.status_code != 200:
            return None
        payload = resp.json()

    box = payload.get("answer_box")
    if not box or box.get("type") != "weather_result":
        return None

    raw_unit = str(box.get("unit", "Celsius")).lower()
    is_raw_f = "fahrenheit" in raw_unit

    def convert_temp(val: object) -> Optional[int]:
        num = parse_number(val)
        if num is None:
            return None
        if unit == "F":
            return round(num) if is_raw_f else c_to_f(num)
        return f_to_c(num) if is_raw_f else round(num)

    daily = []
    for item in box.get("forecast", []):
        t_obj = item.get("temperature", {})
        daily.append({
            "day": item.get("day", ""),
            "condition": item.get("weather", ""),
            "high": convert_temp(t_obj.get("high")),
            "low": convert_temp(t_obj.get("low")),
            "thumbnail": item.get("thumbnail"),
            "precipitation": item.get("precipitation"),
            "humidity": item.get("humidity"),
            "wind": item.get("wind"),
        })

    hourly = []
    for h in box.get("hourly_forecast", []):
        hourly.append({
            "time": h.get("time", ""),
            "temp": convert_temp(h.get("temperature")),
            "condition": h.get("weather", ""),
            "thumbnail": h.get("thumbnail"),
            "precipitation": h.get("precipitation"),
        })

    return {
        "source": "google_web",
        "location": box.get("location") or city,
        "date": box.get("date", ""),
        "temp": convert_temp(box.get("temperature")),
        "feels_like": None,
        "unit": unit,
        "condition": box.get("weather", ""),
        "thumbnail": box.get("thumbnail"),
        "precipitation": box.get("precipitation", "—"),
        "humidity": box.get("humidity", "—"),
        "wind": box.get("wind", "—"),
        "hourly": hourly,
        "daily": daily,
        "google_web_url": f"https://www.google.com/search?q=weather+{city}&hl={lang}",
    }


async def fetch_from_fallback(
    city: str, lat: float, lon: float, lang: str, unit: str
) -> dict:
    """
    Free, global coordinate-based fallback covering every town and city in Iran
    and worldwide when SERPAPI_KEY is not configured.
    """
    temp_unit = "fahrenheit" if unit == "F" else "celsius"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m",
        "hourly": "temperature_2m,precipitation_probability,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max",
        "temperature_unit": temp_unit,
        "wind_speed_unit": "kmh",
        "timezone": "auto",
        "forecast_days": 10,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get("https://api.open-meteo.com/v1/forecast", params=params)
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail="Weather fallback provider error")
        data = resp.json()

    cur = data.get("current", {})
    cur_code = int(cur.get("weather_code", 0))
    cur_info = WMO_MAP.get(cur_code, WMO_MAP[0])

    hourly_data = data.get("hourly", {})
    h_times = hourly_data.get("time", [])
    h_temps = hourly_data.get("temperature_2m", [])
    h_codes = hourly_data.get("weather_code", [])
    h_prec = hourly_data.get("precipitation_probability", [])

    # Start hourly slice from current hour
    now_iso = cur.get("time", "")[:13]
    start_idx = 0
    for idx, t in enumerate(h_times):
        if t[:13] >= now_iso:
            start_idx = idx
            break

    hourly = []
    for i in range(start_idx, min(start_idx + 24, len(h_times))):
        code = int(h_codes[i])
        info = WMO_MAP.get(code, WMO_MAP[0])
        hourly.append({
            "time": h_times[i][-5:],
            "temp": round(h_temps[i]),
            "condition": info[lang],
            "icon": info["icon"],
            "precipitation": f"{h_prec[i]}%" if i < len(h_prec) and h_prec[i] is not None else "0%",
        })

    daily_data = data.get("daily", {})
    d_dates = daily_data.get("time", [])
    d_codes = daily_data.get("weather_code", [])
    d_max = daily_data.get("temperature_2m_max", [])
    d_min = daily_data.get("temperature_2m_min", [])
    d_prec = daily_data.get("precipitation_probability_max", [])

    daily = []
    for i, d_str in enumerate(d_dates):
        dt = datetime.strptime(d_str, "%Y-%m-%d")
        day_name = WEEKDAYS[lang][dt.weekday()]
        code = int(d_codes[i])
        info = WMO_MAP.get(code, WMO_MAP[0])
        daily.append({
            "day": day_name,
            "date": d_str,
            "condition": info[lang],
            "icon": info["icon"],
            "high": round(d_max[i]),
            "low": round(d_min[i]),
            "precipitation": f"{d_prec[i]}%" if d_prec[i] is not None else "0%",
        })

    return {
        "source": "open_meteo_fallback",
        "location": city,
        "date": cur.get("time", "").replace("T", " "),
        "temp": round(cur.get("temperature_2m", 0)),
        "feels_like": round(cur.get("apparent_temperature", 0)),
        "is_day": bool(cur.get("is_day", 1)),
        "unit": unit,
        "condition": cur_info[lang],
        "icon": cur_info["icon"],
        "precipitation": f"{daily[0]['precipitation'] if daily else '0%'}",
        "humidity": f"{cur.get('relative_humidity_2m', 0)}%",
        "wind": f"{round(cur.get('wind_speed_10m', 0))} km/h",
        "hourly": hourly,
        "daily": daily,
        "google_web_url": f"https://www.google.com/search?q=weather+{city}&hl={lang}",
    }


@app.get("/api/weather")
async def get_weather(
    city: str = Query(...),
    lat: Optional[float] = Query(None),
    lon: Optional[float] = Query(None),
    lang: str = Query("fa", pattern="^(fa|en|ar)$"),
    unit: str = Query("C", pattern="^(C|F)$"),
):
    # 1. Try retrieving directly from Google's web search weather box
    google_result = await fetch_from_google_web(city=city, lang=lang, unit=unit)
    if google_result:
        return google_result

    # 2. If coordinates weren't supplied, geocode the city/town first
    if lat is None or lon is None:
        geo = await search_locations(q=city, lang=lang)
        if not geo["results"]:
            raise HTTPException(status_code=404, detail="Location not found")
        top = geo["results"][0]
        lat, lon = top["lat"], top["lon"]
        display_name = f"{top['name']}, {top['country']}" if top.get("country") else top["name"]
    else:
        display_name = city

    # 3. Return seamless global/Iran fallback
    return await fetch_from_fallback(city=display_name, lat=lat, lon=lon, lang=lang, unit=unit)