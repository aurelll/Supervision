# -*- coding: cp1252 -*-
#!/usr/bin/env python3
# test_esx_snmp.py

from zabbix_api import zabbix_request

def main():
    # 1) Récupère l'ID du template VMware Hypervisor
    tpl = zabbix_request("template.get", {
        "filter": {"host": ["VMware Hypervisor"]},
        "output": ["templateid"]
    })
    if not tpl:
        print("? Template 'VMware Hypervisor' introuvable.")
        return

    tpl_id = tpl[0]["templateid"]

    # 2) Liste tous les hosts liés à ce template
    hosts_h = zabbix_request("host.get", {
        "templateids": [tpl_id],
        "output": ["hostid", "name"]
    })
    if not hosts_h:
        print("? Aucun hôte lié à ce template.")
        return

    # 3) Filtre ceux dont l’interface SNMP (type=2) est activée (status=0)
    hostids = [h["hostid"] for h in hosts_h]
    snmp_if = zabbix_request("hostinterface.get", {
        "hostids": hostids,
        "filter": {"type": 2, "status": 0},
        "output": ["hostid"]
    })
    ok_ids = {int(i["hostid"]) for i in snmp_if}

    # 4) Affiche le résultat
    print("? ESX avec SNMP activé :")
    for h in hosts_h:
        hid = int(h["hostid"])
        if hid in ok_ids:
            print(f"   • {h['name']} ({hid})")
    if not ok_ids:
        print("   (aucun)")

if __name__ == "__main__":
    main()
