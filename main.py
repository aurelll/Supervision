from fastapi import FastAPI, Request, Path
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

import os
import json
from collections import defaultdict
from datetime import datetime

from zabbix_map import get_map_details
from zabbix_api import zabbix_request

from rotation import router as rotation_router

from serbie import get_serbia_host_ids
from poland import get_poland_host_ids
from luxembourg import get_lux_host_ids
from france import get_france_host_ids

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")
app.include_router(rotation_router)

# IDs des maps Zabbix à faire défiler
MAP_IDS = [3, 10, 11, 12, 13, 14, 15, 16, 18, 32]

# ─────────────────────────────
# Hub Monde: config
# ─────────────────────────────
def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default

WORLDMAP_ID   = env_int("WORLDMAP_ID", 3)
SERBIA_MAP_ID = env_int("SERBIA_MAP_ID", 14)
POLAND_MAP_ID = env_int("POLAND_MAP_ID", 12)
LUX_MAP_ID    = env_int("LUX_MAP_ID", 11)
FR_MAP_ID     = env_int("FR_MAP_ID", 10)

# Tous les liens pays pointent vers la même map globale + ?country=
COUNTRY_TARGETS = {
    "serbia":      {"name": "Serbia",      "url": f"/map/google/{WORLDMAP_ID}?country=rs"},
    "poland":      {"name": "Poland",      "url": f"/map/google/{WORLDMAP_ID}?country=pl"},
    "luxembourg":  {"name": "Luxembourg",  "url": f"/map/google/{WORLDMAP_ID}?country=lu"},
    "france":      {"name": "France",      "url": f"/map/google/{WORLDMAP_ID}?country=fr"},
}

def get_gmaps_key() -> str:
    return (os.getenv("GMAPS_API_KEY") or "").strip()

# ─────────────────────────────
# Couleurs de sévérité
# ─────────────────────────────
SEVERITY_RED_MIN = 4      # High/Disaster
SEVERITY_ORANGE_MIN = 3   # Average

def severity_color(p: int) -> str:
    if p >= SEVERITY_RED_MIN:
        return "#FF0000"
    if p >= SEVERITY_ORANGE_MIN:
        return "#FFA500"
    return "#00FF00"

MANUAL_SEVERITY: dict[int, int] = {}  # hostid -> 0..5
def apply_manual_severity(hid: int, real: int) -> int:
    return MANUAL_SEVERITY.get(hid, real)

# ─────────────────────────────
# Bounds “fallback” par pays (si aucun point)
# ─────────────────────────────
COUNTRY_BOUNDS = {
    "rs": {"min_lat": 41.8, "max_lat": 46.4, "min_lng": 18.8, "max_lng": 23.1},  # Serbie
    "pl": {"min_lat": 48.8, "max_lat": 55.2, "min_lng": 14.0, "max_lng": 24.5},  # Pologne
    "lu": {"min_lat": 49.4, "max_lat": 50.3, "min_lng": 5.5,  "max_lng": 6.6},   # Luxembourg
    "fr": {"min_lat": 41.0, "max_lat": 51.5, "min_lng": -5.5, "max_lng": 9.8},   # France métropolitaine
    # fallback “Europe large” si pas de filtre
    "":   {"min_lat": 40.0, "max_lat": 55.0, "min_lng": -10.0, "max_lng": 30.0},
}

# ─────────────────────────────
# DEBUG
# ─────────────────────────────
@app.get("/debug/france_count", response_class=HTMLResponse)
async def debug_france_count(request: Request):
    from france import get_france_host_ids
    ids = get_france_host_ids(zabbix_request)
    return HTMLResponse(f"<pre>Hosts FR détectés: {len(ids)} → {sorted(ids)}</pre>")

@app.get("/debug/map_hosts/{map_id}", response_class=HTMLResponse)
async def debug_map_hosts(request: Request, map_id: int = Path(...)):
    zbx_map = get_map_details(map_id)
    all_ids, selem_map = set(), {}
    for el in zbx_map.get("selements", []):
        sid = el["selementid"]
        for e in el.get("elements", []):
            hid = e.get("hostid")
            if hid:
                hid = int(hid)
                all_ids.add(hid)
                selem_map[sid] = hid
                break
    if not all_ids:
        return HTMLResponse("<pre>La map ne contient aucun host.</pre>")

    hosts = zabbix_request("host.get", {"output": ["hostid", "name"], "hostids": list(all_ids)})
    names = {int(h["hostid"]): h.get("name", "") for h in hosts}
    lines = [f"{hid}  {names.get(hid, '(?)')}" for hid in sorted(all_ids)]
    return HTMLResponse(f"<pre>Hosts sur la map {map_id}:\n" + "\n".join(lines) + "</pre>")

@app.get("/debug/map_coords/{map_id}", response_class=HTMLResponse)
async def debug_map_coords(request: Request, map_id: int = Path(...)):
    zbx_map = get_map_details(map_id)
    all_ids = set()
    for el in zbx_map.get("selements", []):
        for e in el.get("elements", []):
            hid = e.get("hostid")
            if hid:
                all_ids.add(int(hid)); break
    if not all_ids:
        return HTMLResponse("<pre>Pas de host dans la map.</pre>")

    hosts = zabbix_request("host.get", {
        "output": ["hostid", "name"],
        "selectInventory": ["location_lat", "location_lon"],
        "hostids": list(all_ids)
    })
    rows = []
    for h in hosts:
        hid = int(h["hostid"])
        name = h.get("name", "")
        inv = h.get("inventory", {}) or {}
        lat, lon = inv.get("location_lat"), inv.get("location_lon")
        ok = "OK" if lat not in (None, "") and lon not in (None, "") else "MISSING"
        rows.append(f"{hid:>8}  {name}  lat={lat} lon={lon}  [{ok}]")
    rows.sort()
    return HTMLResponse(f"<pre>Coordonnées (map {map_id}):\n" + "\n".join(rows) + "</pre>")

# ─────────────────────────────
# Accueil: carte monde cliquable
# ─────────────────────────────
@app.get("/", response_class=HTMLResponse)
@app.get("/index", response_class=HTMLResponse)
async def world_index(request: Request):
    return templates.TemplateResponse("world_index.html", {
        "request": request,
        "gmaps_key": get_gmaps_key(),
        "countries": COUNTRY_TARGETS,
        "world_url": f"/map/google/{WORLDMAP_ID}",
    })

# Redirection simple /map/{country}
@app.get("/map/{country}", response_class=HTMLResponse)
async def country_redirect(request: Request, country: str = Path(..., min_length=2)):
    slug = country.lower()
    target = COUNTRY_TARGETS.get(slug, {}).get("url")
    if not target:
        return RedirectResponse(url="/", status_code=302)
    return RedirectResponse(url=target, status_code=302)

# ─────────────────────────────
# Google Maps
# ─────────────────────────────
@app.get("/map/google/rotate", response_class=HTMLResponse)
async def rotate_google_maps(request: Request):
    resp = templates.TemplateResponse("rotate_maps.html", {"request": request, "map_ids": MAP_IDS})
    resp.headers["Cache-Control"] = "no-store"
    return resp

# Carte Google Maps (filtrable via ?country=rs|pl|lu|fr ...)
@app.get("/map/google/{map_id}", response_class=HTMLResponse)
async def show_google_map(request: Request, map_id: int = Path(...)):
    country = (request.query_params.get("country") or "").strip().lower()
    zbx_map = get_map_details(map_id)

    # 1) HostIDs par pays (si filtré)
    country_filters = {
        "rs": lambda: set(get_serbia_host_ids(zabbix_request)),
        "serbia": lambda: set(get_serbia_host_ids(zabbix_request)),
        "serbie": lambda: set(get_serbia_host_ids(zabbix_request)),

        "pl": lambda: set(get_poland_host_ids(zabbix_request)),
        "poland": lambda: set(get_poland_host_ids(zabbix_request)),
        "pologne": lambda: set(get_poland_host_ids(zabbix_request)),

        "lu": lambda: set(get_lux_host_ids(zabbix_request)),
        "lux": lambda: set(get_lux_host_ids(zabbix_request)),
        "luxembourg": lambda: set(get_lux_host_ids(zabbix_request)),

        "fr": lambda: set(get_france_host_ids(zabbix_request)),
        "france": lambda: set(get_france_host_ids(zabbix_request)),
    }
    allowed_ids = country_filters.get(country)() if country in country_filters else None

    # 2) HostIDs présents comme selements de la Zabbix map (uniquement utile pour les liens locaux)
    map_host_ids = set()
    selem_map = {}
    for el in zbx_map.get("selements", []):
        sid = el["selementid"]
        for e in el.get("elements", []):
            hid = e.get("hostid")
            if hid:
                hid = int(hid)
                map_host_ids.add(hid)
                selem_map[sid] = hid
                break

    # 3) Jeu d'IDs à utiliser pour les coordonnées + lignes Paris→hôte
    if allowed_ids is not None:
        all_ids = set(allowed_ids)  # 🔴 clé : on ne dépend plus des selements pour afficher le pays
    else:
        all_ids = set(map_host_ids)

    # Fallback si rien à afficher
    fb_key = country if country in COUNTRY_BOUNDS else ""
    if not all_ids:
        resp = templates.TemplateResponse("map_zabbix.html", {
            "request": request,
            "locations_json": json.dumps([]),
            "bounds_json": json.dumps(COUNTRY_BOUNDS[fb_key]),
            "lines_json": json.dumps([]),
            "host_names_json": json.dumps({}),
            "host_coords_json": json.dumps({}),
            "gmaps_key": get_gmaps_key(),
        })
        resp.headers["Cache-Control"] = "no-store"
        return resp

    # 4) Sévérité
    triggers = zabbix_request("trigger.get", {
        "output": ["triggerid", "priority"],
        "only_true": 1,
        "filter": {"value": 1},
        "selectHosts": ["hostid"],
        "hostids": list(all_ids)
    })
    severity: dict[int, int] = {}
    for t in triggers:
        for h in t.get("hosts", []):
            hid = int(h["hostid"])
            pr = int(t.get("priority", 0))
            severity[hid] = max(severity.get(hid, 0), pr)

    # 5) Coordonnées (cluster léger)
    hosts = zabbix_request("host.get", {
        "output": ["hostid", "name"],
        "selectInventory": ["location_lat", "location_lon"],
        "hostids": list(all_ids)
    })

    coords: dict[int, dict] = {}
    names: dict[int, str] = {}
    grouped = defaultdict(lambda: {"lat": None, "lng": None, "count": 0, "max_sev": 0})
    CLUSTER_PREC = 3

    for h in hosts:
        hid = int(h["hostid"])
        names[hid] = h.get("name") or str(hid)
        inv = h.get("inventory", {}) or {}
        try:
            lat = float(inv.get("location_lat"))
            lng = float(inv.get("location_lon"))
        except (TypeError, ValueError):
            continue

        key = f"{lat:.{CLUSTER_PREC}f},{lng:.{CLUSTER_PREC}f}"
        coords[hid] = {"lat": lat, "lng": lng}

        grouped[key]["lat"] = lat
        grouped[key]["lng"] = lng
        grouped[key]["count"] += 1
        p = apply_manual_severity(hid, severity.get(hid, 0))
        grouped[key]["max_sev"] = max(grouped[key]["max_sev"], p)

    # 6) Origine (Zabbix Paris)
    zbx_lat, zbx_lng = 48.894302, 2.175452
    origin = {"lat": zbx_lat, "lng": zbx_lng, "count": 1, "max_sev": 0}

    # 7) Bounds (centrés sur les points; si filtre pays → on respire un peu)
    if coords:
        lats = [c["lat"] for c in coords.values()]
        lngs = [c["lng"] for c in coords.values()]
        bounds = {
            "min_lat": min(lats), "max_lat": max(lats),
            "min_lng": min(lngs), "max_lng": max(lngs)
        }
        if country in COUNTRY_BOUNDS:
            pad = 0.5
            bounds = {
                "min_lat": bounds["min_lat"] - pad,
                "max_lat": bounds["max_lat"] + pad,
                "min_lng": bounds["min_lng"] - pad,
                "max_lng": bounds["max_lng"] + pad,
            }
    else:
        bounds = COUNTRY_BOUNDS[fb_key]

    # 8) Lignes
    lines = []
    # Paris → chaque hôte
    for hid, c in coords.items():
        p = apply_manual_severity(hid, severity.get(hid, 0))
        col = severity_color(p)
        prio = 2 if p >= SEVERITY_RED_MIN else (1 if p >= SEVERITY_ORANGE_MIN else 0)
        lines.append({
            "from": {"lat": zbx_lat, "lng": zbx_lng},
            "to": c,
            "color": col,
            "weight": 2,
            "prio": prio
        })

    # Liens locaux présents sur la map (seulement si les 2 endpoints ont des coords)
    for l in zbx_map.get("links", []):
        f = selem_map.get(l["selementid1"])
        t = selem_map.get(l["selementid2"])
        if not f or not t:
            continue
        c1, c2 = coords.get(f), coords.get(t)
        if not c1 or not c2:
            continue
        if c1 == c2:
            c2 = {"lat": c2["lat"] + 0.00015, "lng": c2["lng"] + 0.00015}
        pmax = max(apply_manual_severity(f, severity.get(f, 0)),
                   apply_manual_severity(t, severity.get(t, 0)))
        col = severity_color(pmax)
        prio = 2 if pmax >= SEVERITY_RED_MIN else (1 if pmax >= SEVERITY_ORANGE_MIN else 0)
        lines.append({
            "from": c1,
            "to": c2,
            "color": col,
            "weight": 2,
            "prio": prio
        })

    # 9) Payload
    locations_payload = list(grouped.values()) + [origin]

    resp = templates.TemplateResponse("map_zabbix.html", {
        "request": request,
        "locations_json": json.dumps(locations_payload),
        "bounds_json": json.dumps(bounds),
        "lines_json": json.dumps(lines),
        "host_names_json": json.dumps(names),
        "host_coords_json": json.dumps(coords),
        "gmaps_key": get_gmaps_key(),
    })
    resp.headers["Cache-Control"] = "no-store"
    return resp

# ─────────────────────────────
# Disques résumé VM + ESX + RAM Top 10
# ─────────────────────────────
@app.get("/disks/summary", response_class=HTMLResponse)
@app.get("/disks/summary/", response_class=HTMLResponse)
async def disks_summary(request: Request):
    raw = zabbix_request("item.get", {
        "output": ["hostid", "name", "lastvalue", "key_"],
        "search": {"key_": "*pused*"},
        "searchByAny": True,
        "searchWildcardsEnabled": True,
        "limit": 1000
    })

    fs = [i for i in raw if i["key_"].endswith(",pused]")]
    fs.sort(key=lambda x: float(x.get("lastvalue", 0)), reverse=True)
    vm_top = fs[:20]
    vm_hids = list({int(i["hostid"]) for i in vm_top})
    vm_hosts = zabbix_request("host.get", {"output": ["hostid", "name"], "hostids": vm_hids})
    vm_names = {int(h["hostid"]): h["name"] for h in vm_hosts}

    vm_disks = []
    for i in vm_top:
        v = float(i["lastvalue"] or 0)
        lvl = "critical" if v >= 90 else ("warning" if v >= 70 else "OK")
        vm_disks.append({"label": f"{vm_names.get(int(i['hostid']), 'Inconnu')} – {i['name']}", "value": round(v, 1), "level": lvl})

    tpl = zabbix_request("template.get", {"filter": {"host": ["vCenter_SNMP-VMWARE_VCSA_6.7"]}, "output": ["templateid"]})
    hyper_ids, esx_names = [], {}
    if tpl:
        tpl_id = tpl[0]["templateid"]
        hosts_h = zabbix_request("host.get", {"templateids": [tpl_id], "output": ["hostid", "name"]})
        for h in hosts_h:
            hid = int(h["hostid"]); hyper_ids.append(hid); esx_names[hid] = h["name"]

    snmp_if = zabbix_request("hostinterface.get", {"hostids": hyper_ids, "filter": {"type": 2, "status": 0}, "output": ["hostid"]})
    enabled = {int(x["hostid"]) for x in snmp_if}
    hyper_ids = [hid for hid in hyper_ids if hid in enabled]

    esx_disks = []
    for hid in hyper_ids:
        pct_items = zabbix_request("item.get", {
            "hostids": [hid],
            "search": {"key_": "File-System-Space-Used-Percentage"},
            "searchByAny": True, "searchWildcardsEnabled": True,
            "output": ["lastvalue"], "limit": 1
        })
        if pct_items and pct_items[0].get("lastvalue"):
            try:
                pct = float(pct_items[0]["lastvalue"])
            except ValueError:
                pct = 0.0
        else:
            alloc = zabbix_request("item.get", {
                "hostids": [hid],
                "search": {"key_": "*SNMP-File-System-Space-Allocated*"},
                "searchByAny": True, "searchWildcardsEnabled": True,
                "output": ["lastvalue"], "limit": 1000
            })
            used = zabbix_request("item.get", {
                "hostids": [hid],
                "search": {"key_": "*SNMP-File-System-Space-Used*"},
                "searchByAny": True, "searchWildcardsEnabled": True,
                "output": ["lastvalue"], "limit": 1000
            })
            total = sum(float(i["lastvalue"]) for i in alloc if i.get("lastvalue")) if alloc else 0.0
            usedv = sum(float(i["lastvalue"]) for i in used if i.get("lastvalue")) if used else 0.0
            pct = round(100 * usedv / total, 1) if total > 0 else 0.0

        esx_disks.append({"label": esx_names.get(hid, str(hid)), "value": pct})

    esx_disks.sort(key=lambda d: d["value"], reverse=True)
    esx_top10 = esx_disks[:10]

    vm_memory = []
    for hid in vm_hids:
        total_items = zabbix_request("item.get", {"hostids": [hid], "search": {"key_": "vm.memory.size[total]"}, "searchByAny": True, "searchWildcardsEnabled": True, "output": ["lastvalue"], "limit": 1})
        used_items  = zabbix_request("item.get", {"hostids": [hid], "search": {"key_": "vm.memory.size[used]"},  "searchByAny": True, "searchWildcardsEnabled": True, "output": ["lastvalue"], "limit": 1})
        if total_items and used_items and total_items[0].get("lastvalue") and used_items[0].get("lastvalue"):
            try:
                total_m = float(total_items[0]["lastvalue"])
                used_m  = float(used_items[0]["lastvalue"])
                pct_m   = round(100 * used_m / total_m, 1) if total_m else 0.0
            except ValueError:
                pct_m = 0.0
            vm_memory.append({"label": vm_names.get(hid, str(hid)), "value": pct_m})
    vm_memory.sort(key=lambda x: x["value"], reverse=True)
    vm_memory = vm_memory[:10]

    esx_memory = []
    for hid in hyper_ids:
        total_items = zabbix_request("item.get", {"hostids": [hid], "search": {"key_": "hrMemorySize"}, "searchByAny": True, "searchWildcardsEnabled": True, "output": ["lastvalue"], "limit": 1})
        used_items  = zabbix_request("item.get", {"hostids": [hid], "search": {"key_": "hrMemoryUsed"}, "searchByAny": True, "searchWildcardsEnabled": True, "output": ["lastvalue"], "limit": 1})
        if total_items and used_items:
            try:
                total_m = float(total_items[0]["lastvalue"])
                used_m  = float(used_items[0]["lastvalue"])
                pct_m   = round(100 * used_m / total_m, 1) if total_m else 0.0
            except ValueError:
                pct_m = 0.0
            esx_memory.append({"label": esx_names.get(hid, str(hid)), "value": pct_m})
    esx_memory.sort(key=lambda x: x["value"], reverse=True)
    esx_memory = esx_memory[:10]

    triggers_actives = zabbix_request("trigger.get", {"output": ["priority"], "filter": {"value": 1}, "only_true": 1})
    counts = {i: 0 for i in range(6)}
    for t in triggers_actives:
        pr = int(t.get("priority", 0)); counts[pr] += 1
    alert_labels = ["Not classified", "Information", "Warning", "Average", "High", "Disaster"]
    alert_values = [counts[i] for i in range(6)]

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return templates.TemplateResponse("disks_summary.html", {
        "request": request,
        "vm_disks": vm_disks,
        "esx_disks": esx_disks,
        "esx_top10": esx_top10,
        "esx_avg": round(sum(d["value"] for d in esx_disks) / len(esx_disks), 1) if esx_disks else 0,
        "vm_memory": vm_memory,
        "esx_memory": esx_memory,
        "alert_labels": alert_labels,
        "alert_values": alert_values,
        "now": now,
    })
