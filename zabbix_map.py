import requests

ZABBIX_API_URL = "http://sv-nan-0108.one.vossloh.com:9696/api_jsonrpc.php"
ZABBIX_TOKEN = "1bfb6f7ed05be51920f8906a180171d21770ea3e613c40cb826d7765f6448c41"

def get_zabbix_maps():
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {ZABBIX_TOKEN}"
    }

    payload = {
        "jsonrpc": "2.0",
        "method": "map.get",
        "params": {
            "output": "extend"
        },
        "id": 1
    }

    try:
        response = requests.post(ZABBIX_API_URL, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data.get("result", [])
    except Exception as e:
        print(f"[ERROR] get_zabbix_maps failed: {e}")
        return []

def get_map_details(sysmapid):
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {ZABBIX_TOKEN}"
    }

    payload = {
        "jsonrpc": "2.0",
        "method": "map.get",
        "params": {
            "output": "extend",
            "sysmapids": [sysmapid],
            "selectSelements": "extend",
            "selectLinks": "extend"
        },
        "id": 1
    }

    try:
        response = requests.post(ZABBIX_API_URL, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

        if not data.get("result"):
            print(f"[❌] Aucun résultat trouvé pour la carte ID {sysmapid}. Elle est peut-être vide ou n'existe pas.")
            return {
                "sysmapid": sysmapid,
                "name": "Carte vide ou introuvable",
                "selements": [],
                "links": [],
                "backgroundid": "0"
            }

        return data["result"][0]
    except Exception as e:
        print(f"[ERROR] get_map_details failed: {e}")
        return {
            "sysmapid": sysmapid,
            "name": "Carte inaccessible",
            "selements": [],
            "links": [],
            "backgroundid": "0"
        }
