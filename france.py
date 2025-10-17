# france.py
import re
import json
from collections import defaultdict
from typing import Tuple, Set, Dict, Any, List, Callable

# ─────────────────────────────
# Seuils de couleur pour la carte
# ─────────────────────────────
SEVERITY_RED_MIN = 4      # High/Disaster
SEVERITY_ORANGE_MIN = 3   # Average

def severity_color(p: int) -> str:
    if p >= SEVERITY_RED_MIN:
        return "#FF0000"
    if p >= SEVERITY_ORANGE_MIN:
        return "#FFA500"
    return "#00FF00"

# ─────────────────────────────
# Règles de détection "France"
# ─────────────────────────────

HOSTNAME_FRANCE = re.compile(r"\b(FR|PARIS|LYON|NAN|STRAS|REI|MAR|LIL|NCE|TLS)\b", re.IGNORECASE)
GROUP_FRANCE = re.compile(r"\b(france|french|paris|lyon|strasbourg|nantes|reims|toulouse|marseille)\b", re.IGNORECASE)

def host_is_france(inv: Dict[str, Any], host_name: str = "", groups: List[Dict[str, Any]] = None) -> bool:
    groups = groups or []
    inv = inv or {}

    country = str(inv.get("country", "")).strip().lower()
    code    = str(inv.get("country_code", "")).strip().lower()
    loc     = str(inv.get("location", "")).strip().lower()

    # Recherche par inventaire
    if (
        country in {"france", "république française"}
        or code in {"fr", "fra"}
        or any(city in loc for city in [
            "paris", "lyon", "marseille", "nantes", "reims", "strasbourg",
            "lille", "toulouse", "nice", "montpellier"
        ])
    ):
        return True

    # Recherche dans le nom d’hôte
    if HOSTNAME_FRANCE.search(host_name or ""):
        return True

    # Recherche dans les groupes
    for g in groups:
        gname = (g.get("name") or "").strip()
        if GROUP_FRANCE.search(gname):
            return True

    return False


def get_france_host_ids(zabbix_request: Callable) -> Set[int]:
    """Retourne la liste des hostid FR"""
    hosts = zabbix_request("host.get", {
        "output": ["hostid", "name"],
        "selectInventory": ["country", "country_code", "location", "location_lat", "location_lon"],
        "selectGroups": ["groupid", "name"],
        "filter": {"status": 0}
    })

    france: Set[int] = set()
    for h in hosts:
        inv    = h.get("inventory", {}) or {}
        name   = h.get("name", "")
        groups = h.get("groups", []) or []
        if host_is_france(inv, name, groups):
            try:
                france.add(int(h["hostid"]))
            except Exception:
                continue
    return france


def extract_map_host_ids(zbx_map: Dict[str, Any]) -> Tuple[Set[int], Dict[str, int]]:
    all_ids: Set[int] = set()
    selem_map: Dict[str, int] = {}
    for el in zbx_map.get("selements", []):
        sid = el["selementid"]
        for e in el.get("elements", []):
            hid = e.get("hostid")
            if hid:
                hid = int(hid)
                all_ids.add(hid)
                selem_map[sid] = hid
                break
    return all_ids, selem_map


def build_filtered_map_payload(
    map_id: int,
    get_map_details: Callable,
    zabbix_request: Callable,
    fallback_to_unfiltered: bool = True
) -> Dict[str, str]:
    zbx_map = get_map_details(map_id)
    all_ids_all, selem_map = extract_map_host_ids(zbx_map)

    france_ids = get_france_host_ids(zabbix_request)
    use_ids = set(all_ids_all).intersection(france_ids)

    if not use_ids and fallback_to_unfiltered:
        use_ids = set(all_ids_all)

    # Ajout forcé du serveur Zabbix central
    ZABBIX_HOSTID = 10084  # adapte à ton vrai hostid Zabbix
    use_ids.add(ZABBIX_HOSTID)

    france_bounds = {"min_lat": 41.0, "max_lat": 51.3, "min_lng": -5.5, "max_lng": 9.8}

    if not use_ids:
        return {
            "locations_json": json.dumps([]),
            "bounds_json": json.dumps(france_bounds),
            "lines_json": json.dumps([]),
            "host_names_json": json.dumps({}),
            "host_coords_json": json.dumps({}),
        }

    # Sévérité
    triggers = zabbix_request("trigger.get", {
        "output": ["triggerid", "priority"],
        "only_true": 1,
        "filter": {"value": 1},
        "selectHosts": ["hostid"],
        "hostids": list(use_ids)
    })
    severity: Dict[int, int] = {}
    for t in triggers:
        for h in t.get("hosts", []):
            hid = int(h["hostid"])
            pr = int(t.get("priority", 0))
            severity[hid] = max(severity.get(hid, 0), pr)

    # Coordonnées
    hosts = zabbix_request("host.get", {
        "output": ["hostid", "name"],
        "selectInventory": ["location_lat", "location_lon"],
        "hostids": list(use_ids)
    })
    grouped = defaultdict(lambda: {"lat": None, "lng": None, "count": 0, "max_sev": 0})
    coords: Dict[int, Dict[str, float]] = {}
    names: Dict[int, str] = {}
    offset = defaultdict(int)

    CLUSTER_PREC = 4
    for h in hosts:
        hid = int(h["hostid"])
        names[hid] = h.get("name") or str(hid)
        inv = h.get("inventory", {})

        try:
            lat = float(inv.get("location_lat"))
            lng = float(inv.get("location_lon"))
        except (TypeError, ValueError):
            if hid == ZABBIX_HOSTID:
                lat, lng = 48.894302, 2.175452  # Paris
            else:
                continue

        key = f"{lat:.{CLUSTER_PREC}f},{lng:.{CLUSTER_PREC}f}"
        off = offset[key] * 0.0001
        offset[key] += 1
        lat += off; lng += off

        p = severity.get(hid, 0)

        coords[hid] = {"lat": lat, "lng": lng}
        grouped[key]["lat"] = lat
        grouped[key]["lng"] = lng
        grouped[key]["count"] += 1
        grouped[key]["max_sev"] = max(grouped[key]["max_sev"], p)

    if coords:
        lats = [c["lat"] for c in coords.values()]
        lngs = [c["lng"] for c in coords.values()]
        bounds = {"min_lat": min(lats), "max_lat": max(lats), "min_lng": min(lngs), "max_lng": max(lngs)}
    else:
        bounds = france_bounds

    # Lignes
    lines = []
    zbx_lat, zbx_lng = 48.894302, 2.175452
    for hid, c in coords.items():
        p = severity.get(hid, 0)
        col = severity_color(p)
        prio = 2 if p >= SEVERITY_RED_MIN else (1 if p >= SEVERITY_ORANGE_MIN else 0)
        lines.append({"from": {"lat": zbx_lat, "lng": zbx_lng}, "to": c, "color": col, "weight": 2, "prio": prio})

    for l in zbx_map.get("links", []):
        f = selem_map.get(l["selementid1"])
        t = selem_map.get(l["selementid2"])
        if not f or not t or f not in use_ids or t not in use_ids:
            continue
        c1, c2 = coords.get(f), coords.get(t)
        if not c1 or not c2:
            continue
        if c1 == c2:
            c2 = {"lat": c2["lat"] + 0.00015, "lng": c2["lng"] + 0.00015}
        pmax = max(severity.get(f, 0), severity.get(t, 0))
        col = severity_color(pmax)
        prio = 2 if pmax >= SEVERITY_RED_MIN else (1 if pmax >= SEVERITY_ORANGE_MIN else 0)
        lines.append({"from": c1, "to": c2, "color": col, "weight": 2, "prio": prio})

    return {
        "locations_json":   json.dumps(list(grouped.values())),
        "bounds_json":      json.dumps(bounds),
        "lines_json":       json.dumps(lines),
        "host_names_json":  json.dumps(names),
        "host_coords_json": json.dumps(coords),
    }
