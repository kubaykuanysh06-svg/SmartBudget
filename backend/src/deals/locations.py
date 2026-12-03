"""Retail locations from OSM-derived providers."""

import asyncio
import json
import math
import os
import re
from time import monotonic

import httpx
import redis.asyncio as aioredis
from redis.exceptions import RedisError

from src.core.config import settings

HEADERS = {"User-Agent": "SmartBudget/1.0 (interactive retail locator)"}
PHOTON = os.getenv("SMARTBUDGET_GEOCODER_URL", "https://photon.komoot.io/api/")
# Comma-separated; public Overpass servers are often at capacity, so try each in turn.
CUSTOM_OVERPASS = os.getenv("SMARTBUDGET_STORES_URL", "")
OVERPASS = [url.strip() for url in (CUSTOM_OVERPASS or (
    "https://overpass.private.coffee/api/interpreter,https://overpass-api.de/api/interpreter"
)).split(",") if url.strip()]
ASIA_OVERPASS = "https://ovp.dresel.systems/api-as/interpreter"
ROUTE_SERVICE = os.getenv("SMARTBUDGET_ROUTE_URL", "").rstrip("/")
CACHE: dict[tuple, tuple[float, object]] = {}
REQUEST_LIMIT = asyncio.Semaphore(2)
_redis_retry_after: float = 0.0


async def _redis_get(cache_key: str):
    global _redis_retry_after
    if monotonic() < _redis_retry_after:
        return None
    try:
        async with aioredis.from_url(
            settings.REDIS_URL, socket_connect_timeout=0.3, socket_timeout=0.5
        ) as client:
            raw = await client.get(cache_key)
            return json.loads(raw) if raw else None
    except (RedisError, OSError, ValueError):
        _redis_retry_after = monotonic() + 60.0
        return None


async def _redis_set(cache_key: str, ttl: int, body: object) -> None:
    global _redis_retry_after
    if monotonic() < _redis_retry_after:
        return
    try:
        async with aioredis.from_url(
            settings.REDIS_URL, socket_connect_timeout=0.3, socket_timeout=0.5
        ) as client:
            await client.setex(cache_key, ttl, json.dumps(body))
    except (RedisError, OSError, TypeError):
        _redis_retry_after = monotonic() + 60.0
CITIES = [
    ("Қызылорда", "Кызылорда", "Kyzylorda", 44.8488, 65.4823),
    ("Алматы", "Алматы", "Almaty", 43.2389, 76.8897),
    ("Астана", "Астана", "Astana", 51.1694, 71.4491),
    ("Шымкент", "Шымкент", "Shymkent", 42.3417, 69.5901),
    ("Ақтөбе", "Актобе", "Aktobe", 50.2839, 57.1669),
    ("Қарағанды", "Караганда", "Karaganda", 49.8060, 73.0850),
    ("Атырау", "Атырау", "Atyrau", 47.0945, 51.9238),
    ("Ақтау", "Актау", "Aktau", 43.6532, 51.1975),
]
DISTRICT_WORDS = frozenset(("аудан", "ауданы", "район", "district"))
ADDRESS_WORDS = DISTRICT_WORDS | frozenset("улица ул street проспект avenue даңғылы көшесі көше дом house".split())


def distance_km(lat: float, lon: float, to_lat: float, to_lon: float) -> float:
    scale = math.pi / 180
    a = math.sin((to_lat - lat) * scale / 2) ** 2
    a += math.cos(lat * scale) * math.cos(to_lat * scale) * math.sin((to_lon - lon) * scale / 2) ** 2
    return 12742 * math.asin(min(1.0, math.sqrt(a)))


def bounds(lat: float, lon: float, radius: float) -> str:
    span = radius / 110
    longitude_span = span / math.cos(math.radians(lat))
    return f"{lat - span:.4f},{lon - longitude_span:.4f},{lat + span:.4f},{lon + longitude_span:.4f}"


async def cached_json(key: tuple, ttl: int, method: str, url: str, **options):
    timeout = options.pop('timeout', 8)
    if not ttl:
        async with REQUEST_LIMIT, httpx.AsyncClient(headers=HEADERS, timeout=timeout) as client:
            response = await client.request(method, url, **options)
            response.raise_for_status()
            return response.json()
    cached = CACHE.get(key)
    if cached and monotonic() - cached[0] < ttl:
        return cached[1]
    redis_key = "sb:geo:" + ":".join(str(part) for part in key)
    persisted = await _redis_get(redis_key)
    if persisted is not None:
        return persisted
    async with REQUEST_LIMIT, httpx.AsyncClient(headers=HEADERS, timeout=timeout) as client:
        response = await client.request(method, url, **options)
        response.raise_for_status()
        body = response.json()
    if len(CACHE) >= 256:
        CACHE.pop(next(iter(CACHE)))
    CACHE[key] = monotonic(), body
    await _redis_set(redis_key, ttl, body)
    return body


async def places(query: str, lang: str) -> list[dict]:
    results = [
        {"name": {"kk": kk, "ru": ru, "en": en}[lang], "lat": lat, "lon": lon}
        for kk, ru, en, lat, lon in CITIES
        if any(query.casefold() in name.casefold() for name in (kk, ru, en))
    ]
    if any(query.casefold() == name.casefold() for city in CITIES for name in city[:3]):
        return results
    terms = re.findall(r"[^\W_]+", query.casefold())
    district_search = bool(DISTRICT_WORDS.intersection(terms))
    if district_search and (regional := await places_in_city(terms, lang)):
        return regional
    try:
        data = await cached_json(("places",), 0, "GET", PHOTON,
            params={"q": query, "limit": 7, "lang": lang if lang != "kk" else "en"})
        for feature in data.get("features", []):
            info = feature.get("properties", {})
            if str(info.get("countrycode", "")).upper() != "KZ":
                continue
            lon, lat = feature["geometry"]["coordinates"][:2]
            parts = dict.fromkeys(filter(None, (info.get("name"), info.get("street"), info.get("housenumber"), info.get("city"))))
            results.append({"name": ", ".join(parts), "lat": lat, "lon": lon})
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    if not results and not district_search:
        return await places_in_city(terms, lang)
    return results[:8]


async def places_in_city(terms: list[str], lang: str) -> list[dict]:
    for *names, lat, lon in CITIES:
        aliases = {name.casefold() for name in names}
        if not aliases.intersection(terms):
            continue
        house = next((word for word in terms if re.fullmatch(r"\d+[^\W\d_]?", word)), "")
        text = [word for word in terms if word not in aliases and word not in ADDRESS_WORDS and word != house]
        if not text:
            return []
        area = bounds(lat, lon, 18)
        match = json.dumps(".*".join(text[:4]), ensure_ascii=False)
        if house:
            house_tag = json.dumps(house, ensure_ascii=False)
            filters = f'nwr["addr:street"~{match},i]["addr:housenumber"={house_tag}]({area});'
        else:
            name_filter = f'[~"^name(:kk|:ru|:en)?$"~{match},i]'
            filters = (
                f'nwr{name_filter}["place"]({area});'
                f'relation{name_filter}["boundary"="administrative"]({area});'
            )
            if not DISTRICT_WORDS.intersection(terms):
                filters = f'way{name_filter}["highway"]({area});' + filters
        try:
            provider = OVERPASS[0] if CUSTOM_OVERPASS and OVERPASS else ASIA_OVERPASS
            data = await cached_json(("address",), 0, "GET", provider, timeout=8,
                params={"data": f"[out:json][timeout:6];({filters});out center 70;"})
        except (httpx.HTTPError, ValueError):
            return []
        places_by_name = {}
        for entry in data.get("elements", []):
            point, tags = entry.get("center", entry), entry.get("tags", {})
            if "lat" not in point or "lon" not in point:
                continue
            name = " ".join(filter(None, (tags.get("addr:street"), tags.get("addr:housenumber")))) if house else (tags.get(f"name:{lang}") or tags.get("name", ""))
            if name:
                places_by_name.setdefault(name, {"name": name, "lat": point["lat"], "lon": point["lon"]})
        qualifiers = ADDRESS_WORDS.intersection(terms)
        return sorted(places_by_name.values(), key=lambda place: (
            not qualifiers.intersection(re.findall(r"[^\W_]+", place["name"].casefold())),
            distance_km(lat, lon, place["lat"], place["lon"]),
        ))[:8]
    return []


async def nearby(lat: float, lon: float, radius: float) -> dict:
    lat_key, lon_key = round(lat, 3), round(lon, 3)
    near_kazakhstan = 40 <= lat <= 56 and 45 <= lon <= 90
    if near_kazakhstan:
        area = bounds(lat_key, lon_key, radius + 0.2)
    else:
        area = f"around:{round(radius * 1000 + 200)},{lat_key},{lon_key}"
    query = ('[out:json][timeout:6];nwr["shop"~"^(supermarket|convenience|grocery|discount|mall)$"]["name"]'
             f'({area});out center 400;')
    data = None
    sources = [ASIA_OVERPASS, *OVERPASS] if near_kazakhstan and not CUSTOM_OVERPASS else OVERPASS
    for url in sources:
        try:
            data = await cached_json(("stores", lat_key, lon_key, radius), 1800, "GET", url, timeout=7, params={"data": query})
            break
        except (httpx.HTTPError, ValueError):
            continue
    if data is None:
        return {"available": False, "branches": []}
    branches = []
    for entry in data.get("elements", []):
        point = entry.get("center") or entry
        tags = entry.get("tags") or {}
        if "lat" not in point or "lon" not in point:
            continue
        km = distance_km(lat, lon, point["lat"], point["lon"])
        if km > radius:
            continue
        address = " ".join(filter(None, [tags.get("addr:street"), tags.get("addr:housenumber")]))
        branches.append({
            "id": f'{entry["type"]}/{entry["id"]}', "name": tags["name"], "address": address,
            "lat": point["lat"], "lon": point["lon"], "distance_km": round(km, 2),
        })
    return {"available": True, "branches": sorted(branches, key=lambda row: row["distance_km"])[:100]}


async def route(lat: float, lon: float, to_lat: float, to_lon: float) -> dict | None:
    if not ROUTE_SERVICE:
        return None
    points = f"{lon:.5f},{lat:.5f};{to_lon:.5f},{to_lat:.5f}"
    try:
        data = await cached_json(("route",), 0, "GET",
            f"{ROUTE_SERVICE}/route/v1/driving/{points}", params={"overview": "false"})
        best = next(iter(data.get("routes", [])), None)
        if best:
            return {"distance_km": round(best["distance"] / 1000, 2), "minutes": round(best["duration"] / 60)}
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    return None
