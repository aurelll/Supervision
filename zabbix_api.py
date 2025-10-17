import requests

# URL de l'API Zabbix
ZABBIX_API_URL = "http://sv-nan-0108.one.vossloh.com:9696/api_jsonrpc.php"

# Token d'authentification (à sécuriser si possible)
ZABBIX_TOKEN = "1bfb6f7ed05be51920f8906a180171d21770ea3e613c40cb826d7765f6448c41"


def zabbix_request(method, params):
    """
    Envoie une requête JSON-RPC à l'API Zabbix.

    :param method: Méthode Zabbix (ex: host.get)
    :param params: Paramètres de la méthode
    :return: Résultat brut de l'API (ou liste vide en cas d'erreur)
    """
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {ZABBIX_TOKEN}"
    }

    payload = {
        "jsonrpc": "2.0",
        "method": method,
        "params": params,
        "id": 1
    }

    try:
        response = requests.post(ZABBIX_API_URL, json=payload, headers=headers)
        response.raise_for_status()
        return response.json().get("result", [])
    except Exception as e:
        print(f"[ZABBIX_API_ERROR] {method} failed: {e}")
        return []
