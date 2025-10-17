from fastapi import FastAPI, Request, Path
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

import json
from collections import defaultdict
from datetime import datetime

from zabbix_map import get_map_details
from zabbix_api import zabbix_request

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# IDs des maps Zabbix à faire défiler
MAP_IDS = [3, 10, 11, 12, 13, 14, 15, 16, 18, 32]


# ──────────────────────────────────────────────────────────────────────────────
# Helpers ajoutés : filtrage pays "Serbie"
# ──────────────────────────────────────────────────────────────────────────────
SERBIA_NAMES = {"serbia", "république de serbie", "serbie"}
SERBIA_CODES = {"rs", "sr"}

def host_is_serbia(inv: dict) -> bool:
    """Retourne True si l'inventaire ressemble à de la Serbie."""
    if not isinstance(inv, dict):
        return False
    country = str(inv.get("country", "")).strip().lower()
    code    = str(inv.get("country_code", "")).strip().lower()
    loc     = str(inv.get("location", "")).strip().lower()
    fields  = {country, code, loc}
    return (
        any(x in SERBIA_NAMES for x in fields)
        or any(x in SERBIA_CODES for x in fields)
        or "belgrade" in loc or "beograd" in loc or "serbia" in loc or "serbie" in loc
    )

def get_serbia_host_ids() -> set[int]:
    """Collecte les hostids dont l'inventaire pointe vers la Serbie."""
    hosts = zabbix_request("host.get", {
        "output": ["hostid", "name"],
        "selectInventory": ["country", "country_code", "location", "location_lat", "location_lon"],
        "filter": {"status": 0}  # actifs
    })
    serbia = set()
    for h in hosts:
        inv = h.get("inventory", {}) or {}
        if host_is_serbia(inv):
            try:
                serbia.add(int(h["hostid"]))
            except Exception:
                continue
    return serbia


# —————————————
# Routes de debug (inchangées)
# —————————————
@app.get("/test/list_some", response_class=HTMLResponse)
async def test_list_some(request: Request):
    data = zabbix_request("item.get", {
        "output": ["itemid", "hostid", "key_"],
        "limit": 50
    })
    lines = [f"Host {i['hostid']} → {i['key_']}" for i in data]
    return HTMLResponse("<pre>" + "\n".join(lines) + "</pre>")


@app.get("/test/agent_pused", response_class=HTMLResponse)
async def test_agent_pused(request: Request):
    data = zabbix_request("item.get", {
        "output": ["hostid", "itemid", "key_"],
        "search": {"key_": "*pused*"},
        "searchByAny": True,
        "searchWildcardsEnabled": True,
        "limit": 1000
    })
    lines = [f"Host {i['hostid']} → {i['key_']}" for i in data]
    return HTMLResponse("<pre>" + "\n".join(lines) + "</pre>")


@app.get("/test/fs_items/{hostid}", response_class=HTMLResponse)
async def test_fs_items(request: Request, hostid: int):
    data = zabbix_request("item.get", {
        "hostids": [hostid],
        "output": ["hostid", "itemid", "key_", "lastvalue"],
        "search": {"key_": "vfs.fs.dependent.size"},
        "searchByAny": True,
        "searchWildcardsEnabled": True,
        "limit": 200
    })
    if not data:
        return HTMLResponse(f"<pre>Aucun item LLD 'vfs.fs.dependent.size' trouvé pour l'hôte {hostid}.</pre>")
    lines = [
        f"{i['hostid']} | {i['itemid']} | {i['key_']} | {i.get('lastvalue','')}"
        for i in data
    ]
    return HTMLResponse("<pre>" + "\n".join(lines) + "</pre>")


# —————————————
# Affichage cartes Google Maps (Zabbix)
# —————————————
@app.get("/map/google/rotate", response_class=HTMLResponse)
async def rotate_google_maps(request: Request):
    return templates.TemplateResponse("rotate_maps.html", {
        "request": request,
        "map_ids": MAP_IDS
    })


@app.get("/map/google/{map_id}", response_class=HTMLResponse)
async def show_google_map(request: Request, map_id: int = Path(...)):
    # AJOUT: filtre optionnel par pays via ?country=RS
    country = (request.query_params.get("country") or "").strip().lower()
    zbx_map = get_map_details(map_id)

    serbia_ids = get_serbia_host_ids() if country in {"rs", "serbia", "serbie"} else None

    grouped = defaultdict(lambda: {"lat": None, "lng": None, "count": 0})
    all_ids = set()
    selem_map = {}
    for el in zbx_map.get("selements", []):
        sid = el["selementid"]
        for e in el.get("elements", []):
            hid = e.get("hostid")
            if hid:
                hid = int(hid)
                if serbia_ids is None or hid in serbia_ids:
                    all_ids.add(hid)
                    selem_map[sid] = hid
                break

    triggers = zabbix_request("trigger.get", {
        "output": ["triggerid", "priority"],
        "only_true": 1,
        "filter": {"value": 1},
        "selectHosts": ["hostid"],
        "hostids": list(all_ids)
    })
    severity = {}
    for t in triggers:
        for h in t.get("hosts", []):
            hid = int(h["hostid"])
            pr  = int(t.get("priority", 0))
            severity[hid] = max(severity.get(hid, 0), pr)

    hosts = zabbix_request("host.get", {
        "output": ["hostid", "name"],
        "selectInventory": ["location_lat", "location_lon"],
        "hostids": list(all_ids)
    })
    coords = {}
    names  = {}
    offset = defaultdict(int)
    for h in hosts:
        hid = int(h["hostid"])
        names[hid] = h.get("name") or str(hid)
        inv = h.get("inventory", {})
        try:
            lat = float(inv.get("location_lat"))
            lng = float(inv.get("location_lon"))
        except (TypeError, ValueError):
            continue

        key = f"{lat:.6f},{lng:.6f}"
        off = offset[key] * 0.0001
        offset[key] += 1
        lat += off; lng += off

        coords[hid] = {"lat": lat, "lng": lng}
        grouped[key]["lat"]   = lat
        grouped[key]["lng"]   = lng
        grouped[key]["count"] += 1

    if coords:
        lats = [c["lat"] for c in coords.values()]
        lngs = [c["lng"] for c in coords.values()]
        bounds = {
            "min_lat": min(lats), "max_lat": max(lats),
            "min_lng": min(lngs), "max_lng": max(lngs)
        }
    else:
        bounds = {
            "min_lat":  90.0, "max_lat": -90.0,
            "min_lng": 180.0, "max_lng": -180.0
        }

    lines = []
    zbx_lat, zbx_lng = 48.894302, 2.175452
    for hid, c in coords.items():
        p   = severity.get(hid, 0)
        col = "#FF0000" if p == 5 else ("#FFA500" if p == 4 else "#00FF00")
        lines.append({"from": {"lat": zbx_lat, "lng": zbx_lng}, "to": c, "color": col})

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
        p1, p2 = severity.get(f, 0), severity.get(t, 0)
        col = "#FF0000" if p1 == 5 or p2 == 5 else ("#FFA500" if p1 == 4 or p2 == 4 else "#00FF00")
        lines.append({"from": c1, "to": c2, "color": col})

    return templates.TemplateResponse("map_zabbix.html", {
        "request":          request,
        "locations_json":   json.dumps(list(grouped.values())),
        "bounds_json":      json.dumps(bounds),
        "lines_json":       json.dumps(lines),
        "host_names_json":  json.dumps(names),
        "host_coords_json": json.dumps(coords),
    })


# AJOUT: alias propre pour la Serbie (redirige vers ?country=RS)
@app.get("/map/google/serbia/{map_id}", response_class=HTMLResponse)
async def show_google_map_serbia(request: Request, map_id: int = Path(...)):
    return RedirectResponse(url=f"/map/google/{map_id}?country=RS", status_code=307)


# —————————————
# Disques résumé VM + ESX + RAM Top 10
# —————————————
@app.get("/disks/summary", response_class=HTMLResponse)
async def disks_summary(request: Request):
    raw = zabbix_request("item.get", {
        "output": ["hostid", "name", "lastvalue", "key_"],
        "search": {"key_": "*pused*"},
        "searchByAny": True,
        "searchWildcardsEnabled": True,
        "limit": 1000
    })

    # — Top20 VM disque
    fs = [i for i in raw if i["key_"].endswith(",pused]")]
    fs.sort(key=lambda x: float(x.get("lastvalue", 0)), reverse=True)
    vm_top   = fs[:20]
    vm_hids  = list({int(i["hostid"]) for i in vm_top})
    vm_hosts = zabbix_request("host.get", {"output": ["hostid", "name"], "hostids": vm_hids})
    vm_names = {int(h["hostid"]): h["name"] for h in vm_hosts}

    vm_disks = []
    for i in vm_top:
        v   = float(i["lastvalue"] or 0)
        lvl = "critical" if v >= 90 else ("warning" if v >= 70 else "OK")
        vm_disks.append({
            "label": f"{vm_names.get(int(i['hostid']), 'Inconnu')} – {i['name']}",
            "value": round(v, 1),
            "level": lvl
        })

    # — ESX disque
    tpl = zabbix_request("template.get", {
        "filter": {"host": ["vCenter_SNMP-VMWARE_VCSA_6.7"]},
        "output": ["templateid"]
    })
    hyper_ids, esx_names = [], {}
    if tpl:
        tpl_id = tpl[0]["templateid"]
        hosts_h = zabbix_request("host.get", {
            "templateids": [tpl_id],
            "output": ["hostid", "name"]
        })
        for h in hosts_h:
            hid = int(h["hostid"])
            hyper_ids.append(hid)
            esx_names[hid] = h["name"]
    snmp_if = zabbix_request("hostinterface.get", {
        "hostids": hyper_ids,
        "filter": {"type": 2, "status": 0},
        "output": ["hostid"]
    })
    enabled = {int(x["hostid"]) for x in snmp_if}
    hyper_ids = [hid for hid in hyper_ids if hid in enabled]

    esx_disks, grad, cur = [], [], 0.0
    for hid in hyper_ids:
        pct_items = zabbix_request("item.get", {
            "hostids": [hid],
            "search": {"key_": "File-System-Space-Used-Percentage"},
            "searchByAny": True,
            "searchWildcardsEnabled": True,
            "output": ["lastvalue"],
            "limit": 1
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
                "searchByAny": True,
                "searchWildcardsEnabled": True,
                "output": ["lastvalue"],
                "limit": 1000
            })
            used = zabbix_request("item.get", {
                "hostids": [hid],
                "search": {"key_": "*SNMP-File-System-Space-Used*"},
                "searchByAny": True,
                "searchWildcardsEnabled": True,
                "output": ["lastvalue"],
                "limit": 1000
            })
            total = sum(float(i["lastvalue"]) for i in alloc if i.get("lastvalue")) if alloc else 0.0
            usedv = sum(float(i["lastvalue"]) for i in used if i.get("lastvalue")) if used else 0.0
            pct = round(100 * usedv / total, 1) if total > 0 else 0.0

        esx_disks.append({
            "label": esx_names.get(hid, str(hid)),
            "value": pct
        })
        col = "#e53935" if pct >= 90 else ("#fb8c00" if pct >= 70 else "#43a047")
        grad.append(f"{col} {cur}% {cur + pct}%")
        cur += pct

    esx_disks.sort(key=lambda d: d["value"], reverse=True)
    esx_top10 = esx_disks[:10]

    # — Quadrant 3 : Top 10 RAM VM
    vm_memory = []
    for hid in vm_hids:
        # on cherche d’abord total
        total_items = zabbix_request("item.get", {
            "hostids": [hid],
            "search": {"key_": "vm.memory.size[total]"},
            "searchByAny": True,
            "searchWildcardsEnabled": True,
            "output": ["lastvalue"],
            "limit": 1
        })
        # puis used
        used_items = zabbix_request("item.get", {
            "hostids": [hid],
            "search": {"key_": "vm.memory.size[used]"},
            "searchByAny": True,
            "searchWildcardsEnabled": True,
            "output": ["lastvalue"],
            "limit": 1
        })
        if total_items and used_items and total_items[0].get("lastvalue") and used_items[0].get("lastvalue"):
            try:
                total_m = float(total_items[0]["lastvalue"])
                used_m  = float(used_items[0]["lastvalue"])
                pct_m   = round(100 * used_m / total_m, 1) if total_m else 0.0
            except ValueError:
                pct_m = 0.0
            vm_memory.append({"label": vm_names.get(hid, str(hid)), "value": pct_m})
    # tri et slice
    vm_memory.sort(key=lambda x: x["value"], reverse=True)
    vm_memory = vm_memory[:10]

    # — Quadrant 3 : Top 10 RAM ESX
    esx_memory = []
    for hid in hyper_ids:
        # total et used en pourcent (items HOST-RESOURCES-MIB)
        total_items = zabbix_request("item.get", {
            "hostids": [hid],
            "search": {"key_": "hrMemorySize"},
            "searchByAny": True,
            "searchWildcardsEnabled": True,
            "output": ["lastvalue"],
            "limit": 1
        })
        used_items = zabbix_request("item.get", {
            "hostids": [hid],
            "search": {"key_": "hrMemoryUsed"},
            "searchByAny": True,
            "searchWildcardsEnabled": True,
            "output": ["lastvalue"],
            "limit": 1
        })
        if total_items and used_items:
            try:
                total_m = float(total_items[0]["lastvalue"])
                used_m  = float(used_items[0]["lastvalue"])
                pct_m   = round(100 * used_m / total_m, 1) if total_m else 0.0
            except ValueError:
                pct_m = 0.0
            esx_memory.append({
                "label": esx_names.get(hid, str(hid)),
                "value": pct_m
            })
    esx_memory.sort(key=lambda x: x["value"], reverse=True)
    esx_memory = esx_memory[:10]

    # — Alertes actives
    triggers_actives = zabbix_request("trigger.get", {
        "output": ["priority"],
        "filter": {"value": 1},
        "only_true": 1
    })
    counts = {i: 0 for i in range(6)}
    for t in triggers_actives:
        pr = int(t.get("priority", 0))
        counts[pr] += 1
    alert_labels = [
        "Not classified","Information","Warning",
        "Average","High","Disaster"
    ]
    alert_values = [counts[i] for i in range(6)]

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return templates.TemplateResponse("disks_summary.html", {
        "request":        request,
        "vm_disks":       vm_disks,
        "esx_disks":      esx_disks,
        "esx_top10":      esx_top10,
        "esx_avg":        round(sum(d["value"] for d in esx_disks)/len(esx_disks), 1) if esx_disks else 0,
        "vm_memory":      vm_memory,
        "esx_memory":     esx_memory,
        "alert_labels":   alert_labels,
        "alert_values":   alert_values,
        "now":            now,
    })


# —————————————
# Rotation finale : cartes Zabbix puis résumé disques
# —————————————
@app.get("/rotation/full", response_class=HTMLResponse)
async def rotation_full(request: Request):
    return templates.TemplateResponse("rotation_full.html", {
        "request": request,
        "map_ids": MAP_IDS
    })


# ──────────────────────────────────────────────────────────────────────────────
# AJOUT: Vue problèmes “Serbie only” (simple HTML inline)
# ──────────────────────────────────────────────────────────────────────────────
@app.get("/problems/serbia", response_class=HTMLResponse)
async def problems_serbia(request: Request):
    host_ids = list(get_serbia_host_ids())
    if not host_ids:
        html = """
        <div style="font-family:system-ui;padding:24px">
          <h2>Problèmes — Serbie</h2>
          <p>Aucun hôte identifié comme “Serbie”. Vérifie l’inventaire Zabbix (country/country_code/location).</p>
        </div>
        """
        return HTMLResponse(html)

    triggers = zabbix_request("trigger.get", {
        "output": ["triggerid","description","priority","lastchange","value"],
        "only_true": 1,
        "filter": {"value": 1},
        "expandDescription": 1,
        "selectHosts": ["hostid","name"],
        "hostids": host_ids,
        "sortfield": ["priority","lastchange"],
        "sortorder": "DESC"
    })

    rows = []
    for t in triggers:
        pr = int(t.get("priority", 0))
        lvl = {5:"Disaster",4:"High",3:"Average",2:"Warning",1:"Info",0:"N/C"}.get(pr,"?")
        ts  = int(t.get("lastchange", 0))
        dt  = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else ""
        host = (t.get("hosts") or [{}])[0]
        rows.append({
            "host": host.get("name",""),
            "severity": lvl,
            "priority": pr,
            "when": dt,
            "desc": t.get("description","").replace("{HOST.NAME}", host.get("name",""))
        })

    rows.sort(key=lambda x: (x["priority"], x["when"]), reverse=True)

    html_rows = "\n".join([
        f"""<tr>
              <td style="padding:8px;border-bottom:1px solid #eee">{r['host']}</td>
              <td style="padding:8px;border-bottom:1px solid #eee"><span class="sev sev-{r['priority']}">{r['severity']}</span></td>
              <td style="padding:8px;border-bottom:1px solid #eee">{r['when']}</td>
              <td style="padding:8px;border-bottom:1px solid #eee">{r['desc']}</td>
            </tr>"""
        for r in rows
    ])

    html = f"""
    <link rel="stylesheet" href="/static/style.css">
    <div class="container" style="font-family:system-ui;padding:16px 24px">
      <h2 style="margin:0 0 12px">Problèmes — Serbie <span style="opacity:.6;font-weight:500">({len(rows)})</span></h2>
      <div style="margin:8px 0 16px">
        <a href="/problems/serbia" class="btn">Serbia</a>
        <a href="/map/google/3?country=RS" class="btn">Carte Serbie</a>
      </div>
      <table style="width:100%;border-collapse:collapse">
        <thead>
          <tr>
            <th style="text-align:left;padding:8px;border-bottom:1px solid #ddd">Hôte</th>
            <th style="text-align:left;padding:8px;border-bottom:1px solid #ddd">Gravité</th>
            <th style="text-align:left;padding:8px;border-bottom:1px solid #ddd">Dernier changement</th>
            <th style="text-align:left;padding:8px;border-bottom:1px solid #ddd">Problème</th>
          </tr>
        </thead>
        <tbody>
          {html_rows if html_rows else '<tr><td colspan="4" style="padding:10px;color:#666">Aucune alerte active en Serbie.</td></tr>'}
        </tbody>
      </table>
    </div>
    <style>
      .btn {{ display:inline-block;padding:6px 10px;border:1px solid #ddd;border-radius:6px;text-decoration:none;margin-right:8px }}
      .sev {{ padding:2px 8px;border-radius:999px;color:#fff;font-size:12px }}
      .sev-5 {{ background:#d32f2f }}
      .sev-4 {{ background:#f57c00 }}
      .sev-3 {{ background:#fbc02d;color:#111 }}
      .sev-2 {{ background:#1976d2 }}
      .sev-1 {{ background:#7b1fa2 }}
      .sev-0 {{ background:#9e9e9e }}
    </style>
    """
    return HTMLResponse(html)
