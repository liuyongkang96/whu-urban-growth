"""Bounded Baidu Place search for the citizen map; the AK stays server-side."""

import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

CATEGORIES = {"景点", "博物馆", "公园", "美食", "购物", "咖啡"}
FACILITIES = {"学校", "医院", "公园"}
ACTIVITY_AREAS = ("江汉路步行街", "楚河汉街", "光谷广场")
CACHE = {}
COUNT_CACHE = {}
ANCILLARY_TERMS = ("停车场", "食堂", "宿舍", "学生公寓", "教学楼", "家属区")


def is_ancillary_place(name):
    """Discard obvious sub-POIs that are not independent public facilities."""
    return any(term in name for term in ANCILLARY_TERMS) or bool(
        re.search(r"(?:[-－](?:[东西南北正侧]|\d)+门|出入口|入口|出口)$", name))


def api_key():
    if os.getenv("BAIDU_MAP_AK"):
        return os.environ["BAIDU_MAP_AK"]
    path = Path(__file__).with_name(".env.local")
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("BAIDU_MAP_AK="):
                return line.partition("=")[2].strip()
    return ""


def _transform_lat(x, y):
    return (-100 + 2*x + 3*y + .2*y*y + .1*x*y + .2*math.sqrt(abs(x))
            + (20*math.sin(6*x*math.pi)+20*math.sin(2*x*math.pi))*2/3
            + (20*math.sin(y*math.pi)+40*math.sin(y/3*math.pi))*2/3
            + (160*math.sin(y/12*math.pi)+320*math.sin(y*math.pi/30))*2/3)


def _transform_lon(x, y):
    return (300 + x + 2*y + .1*x*x + .1*x*y + .1*math.sqrt(abs(x))
            + (20*math.sin(6*x*math.pi)+20*math.sin(2*x*math.pi))*2/3
            + (20*math.sin(x*math.pi)+40*math.sin(x/3*math.pi))*2/3
            + (150*math.sin(x/12*math.pi)+300*math.sin(x/30*math.pi))*2/3)


def gcj_to_wgs(lon, lat):
    """Approximate inverse of GCJ-02 for the existing WGS84/OSM map."""
    x, y = lon-105, lat-35
    dlat = _transform_lat(x, y)
    dlon = _transform_lon(x, y)
    rad = lat/180*math.pi
    magic = 1-.00669342162296594323*math.sin(rad)**2
    dlat = dlat*180/((6335552.717000426/(magic*math.sqrt(magic)))*math.pi)
    dlon = dlon*180/((6378245/math.sqrt(magic))*math.cos(rad)*math.pi)
    return round(lon-dlon, 6), round(lat-dlat, 6)


def search_places(category, page=0):
    if category not in CATEGORIES or not 0 <= page <= 3:
        raise ValueError("地点类别或页码无效")
    key = api_key()
    if not key:
        raise RuntimeError("尚未配置百度地点检索 AK")
    cache_key = (category, page)
    if cache_key in CACHE and time.time()-CACHE[cache_key][0] < 900:
        return CACHE[cache_key][1]
    params = urllib.parse.urlencode({"query": category, "region": "武汉", "region_limit": "true",
        "page_size": 20, "page_num": page, "output": "json", "ret_coordtype": "gcj02ll", "ak": key})
    request = urllib.request.Request("https://api.map.baidu.com/place/v3/region?"+params,
                                     headers={"User-Agent": "WHU-Urban-Growth-Course-Project/1.0"})
    with urllib.request.urlopen(request, timeout=15) as response:
        result = json.load(response)
    if result.get("status") != 0:
        raise RuntimeError(f"百度地点服务返回状态 {result.get('status')}")
    places = []
    for item in result.get("results", []):
        loc = item.get("location") or {}
        if not isinstance(loc.get("lng"), (float, int)) or not isinstance(loc.get("lat"), (float, int)):
            continue
        lon, lat = gcj_to_wgs(loc["lng"], loc["lat"])
        places.append({"id": str(item.get("uid", "")), "name": item.get("name", ""),
                       "address": item.get("address", ""), "lon": lon, "lat": lat,
                       "category": category})
    data = {"category": category, "page": page, "total": result.get("total", 0),
            "places": places, "source": "百度地图地点检索", "retrieved_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    CACHE[cache_key] = (time.time(), data)
    return data


def nearby_facilities(lon, lat, radius):
    """Return bounded POI search results around a candidate site in Wuhan."""
    if not (113.5 <= lon <= 115.2 and 29.9 <= lat <= 31.4) or radius not in (1000, 2000):
        raise ValueError("候选位置或查询半径无效")
    key = api_key()
    if not key:
        raise RuntimeError("尚未配置百度地点检索 AK")
    cache_key = (round(lon, 5), round(lat, 5), radius)
    if cache_key in CACHE and time.time()-CACHE[cache_key][0] < 900:
        return CACHE[cache_key][1]
    groups = []
    for category in sorted(FACILITIES):
        params = urllib.parse.urlencode({"query": category, "location": f"{lat},{lon}",
            "coord_type": 1, "radius": radius, "radius_limit": "true", "page_size": 20,
            "page_num": 0, "output": "json", "ret_coordtype": "gcj02ll", "ak": key})
        request = urllib.request.Request("https://api.map.baidu.com/place/v3/around?"+params,
                                         headers={"User-Agent": "WHU-Urban-Growth-Course-Project/1.0"})
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.load(response)
        if result.get("status") != 0:
            raise RuntimeError(f"百度地点服务返回状态 {result.get('status')}")
        places = []
        for item in result.get("results", []):
            if is_ancillary_place(item.get("name") or ""):
                continue
            loc = item.get("location") or {}
            if not isinstance(loc.get("lng"), (int, float)) or not isinstance(loc.get("lat"), (int, float)):
                continue
            point_lon, point_lat = gcj_to_wgs(loc["lng"], loc["lat"])
            places.append({"name": item.get("name", ""), "address": item.get("address", ""),
                           "lon": point_lon, "lat": point_lat})
        groups.append({"category": category, "returned": len(places), "places": places})
    data = {"center": {"lon": lon, "lat": lat}, "radius": radius, "groups": groups,
            "source": "百度地图周边地点检索", "retrieved_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    CACHE[cache_key] = (time.time(), data)
    return data


def nearby_count(lon, lat, category, radius):
    """Bounded current POI indicator for one forecast candidate."""
    if category not in {"美食", "购物", "学校", "医院"} or radius != 1500:
        raise ValueError("POI 检索参数无效")
    if not (113.5 <= lon <= 115.2 and 29.9 <= lat <= 31.4):
        raise ValueError("候选网格不在武汉范围")
    key = api_key()
    if not key:
        raise RuntimeError("尚未配置百度地点检索 AK")
    cache_key = (round(lon, 5), round(lat, 5), category, radius)
    if cache_key in COUNT_CACHE and time.time()-COUNT_CACHE[cache_key][0] < 900:
        return COUNT_CACHE[cache_key][1]
    params = urllib.parse.urlencode({"query": category, "location": f"{lat},{lon}",
        "coord_type": 1, "radius": radius, "radius_limit": "true", "page_size": 20,
        "page_num": 0, "output": "json", "ak": key})
    request = urllib.request.Request("https://api.map.baidu.com/place/v3/around?"+params,
                                     headers={"User-Agent": "WHU-Urban-Growth-Course-Project/1.0"})
    with urllib.request.urlopen(request, timeout=10) as response:
        result = json.load(response)
    if result.get("status") != 0:
        raise RuntimeError(f"百度地点服务返回状态 {result.get('status')}: {result.get('message', '')}")
    if category in {"学校", "医院"}:
        count = sum(not is_ancillary_place(item.get("name") or "") for item in result.get("results", []))
    else:
        count = int(result.get("total", 0))
    COUNT_CACHE[cache_key] = (time.time(), count)
    return count


def compare_activity_areas():
    """Compare the same POI search around three named Wuhan centers."""
    key = api_key()
    if not key:
        raise RuntimeError("尚未配置百度地点检索 AK")
    if "activity" in CACHE and time.time()-CACHE["activity"][0] < 900:
        return CACHE["activity"][1]
    areas = []
    for name in ACTIVITY_AREAS:
        params = urllib.parse.urlencode({"query": name, "region": "武汉", "region_limit": "true",
            "page_size": 5, "page_num": 0, "output": "json", "ret_coordtype": "gcj02ll", "ak": key})
        with urllib.request.urlopen("https://api.map.baidu.com/place/v3/region?"+params, timeout=15) as response:
            found = json.load(response)
        if found.get("status") != 0:
            raise RuntimeError("商圈位置查询失败")
        match = next((item for item in found.get("results", []) if item.get("name") == name and item.get("location")), None)
        if not match:
            raise RuntimeError("未找到指定商圈")
        center = match["location"]
        lon, lat = gcj_to_wgs(center["lng"], center["lat"])
        nearby = urllib.parse.urlencode({"query": "美食", "location": f"{lat},{lon}",
            "coord_type": 1, "radius": 1000, "radius_limit": "true", "page_size": 1,
            "page_num": 0, "output": "json", "ak": key})
        with urllib.request.urlopen("https://api.map.baidu.com/place/v3/around?"+nearby, timeout=15) as response:
            result = json.load(response)
        if result.get("status") != 0:
            raise RuntimeError("商圈餐饮查询失败")
        areas.append({"name": name, "lon": lon, "lat": lat, "food_results": int(result.get("total", 0))})
    areas.sort(key=lambda item: item["food_results"], reverse=True)
    data = {"areas": areas, "radius": 1000, "metric": "美食地点检索匹配数",
            "source": "百度地图地点检索", "retrieved_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    CACHE["activity"] = (time.time(), data)
    return data
