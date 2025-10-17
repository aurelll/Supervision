import requests
from bs4 import BeautifulSoup
import os

ZABBIX_URL = "http://sv-nan-0108.one.vossloh.com:9696"
ZABBIX_USER = "Admin"
ZABBIX_PASSWORD = "R@t12t9sMmD6zF"

def get_zabbix_image(image_id: str) -> str:
    session = requests.Session()

    login_url = f"{ZABBIX_URL}/index.php"
    payload = {
        "name": ZABBIX_USER,
        "password": ZABBIX_PASSWORD,
        "autologin": "1",
        "enter": "Sign in"
    }

    try:
        # POST direct sans chercher de "sid"
        resp = session.post(login_url, data=payload)
        resp.raise_for_status()

        if "zbx_session" not in session.cookies.get_dict():
            print("[❌] Authentification échouée : cookie 'zbx_session' manquant.")
            return None
        else:
            print("[✅] Authentification réussie.")

        # Télécharger l'image
        img_url = f"{ZABBIX_URL}/image.php?imageid={image_id}"
        local_filename = f"static/background_{image_id}.jpg"

        if os.path.exists(local_filename):
            print(f"[INFO] Image déjà présente localement : {local_filename}")
            return f"/static/background_{image_id}.jpg"

        img_resp = session.get(img_url)
        if img_resp.status_code == 200 and img_resp.headers.get("Content-Type", "").startswith("image/"):
            with open(local_filename, "wb") as f:
                f.write(img_resp.content)
            print("[✅] Image téléchargée et enregistrée.")
            return f"/static/background_{image_id}.jpg"
        else:
            print(f"[❌] Échec du téléchargement de l'image (status {img_resp.status_code})")
            return None

    except Exception as e:
        print(f"[❌] Erreur : {e}")
        return None
