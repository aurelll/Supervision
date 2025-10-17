import requests

# --- CONFIGURATION ---
ZBX_URL   = "http://sv-nan-0108.one.vossloh.com:9696/api_jsonrpc.php"
ZBX_TOKEN = "1bfb6f7ed05be51920f8906a180171d21770ea3e613c40cb826d7765f6448c41"
GROUP_ID  = "1"  # généralement 1 = Templates group, sinon adaptez

headers = {"Content-Type": "application/json-rpc"}

def zabbix_request(method, params):
    payload = {
        "jsonrpc": "2.0",
        "method":  method,
        "params":  params,
        "auth":    ZBX_TOKEN,
        "id":      1
    }
    r = requests.post(ZBX_URL, json=payload, headers=headers, verify=False)
    r.raise_for_status()
    return r.json()["result"]

# 1) Création du template vide
tpl = zabbix_request("template.create", {
    "host":  "Template ESXi SNMP RAM",
    "name":  "Template ESXi SNMP RAM",
    "groups": [{"groupid": GROUP_ID}]
})
tpl_id = tpl["templateids"][0]
print("Template créé, ID =", tpl_id)

# 2) Création de la discovery rule
disc = zabbix_request("discoveryrule.create", {
    "name":       "ESXi RAM discovery",
    "key_":       'snmp.discovery[.1.3.6.1.2.1.25.2.3.1]',
    "type":       2,      # SNMP agent
    "delay":      "3600",
    "templateid": tpl_id,
    "filter": {
        "evaltype": 0,
        "conditions": [{
            "macro":          "{#SNMPVALUE}",
            "value":          ".1.3.6.1.2.1.25.2.1.2",
            "conditiontype":  8
        }]
    }
})
drule_id = disc["discoveryruleids"][0]
print("Discovery rule créée, ID =", drule_id)

# 3) Prototypes d'items
protos = [
    # SNMP items
    {"name":"{#SNMPINDEX}: Allocation unit", "key_":'snmp.get[.1.3.6.1.2.1.25.2.3.1.4.{#SNMPINDEX}]', "type":4,"delay":"30s","history":"7d","units":"B"},
    {"name":"{#SNMPINDEX}: Size",             "key_":'snmp.get[.1.3.6.1.2.1.25.2.3.1.5.{#SNMPINDEX}]', "type":4,"delay":"30s","history":"7d"},
    {"name":"{#SNMPINDEX}: Used",             "key_":'snmp.get[.1.3.6.1.2.1.25.2.3.1.6.{#SNMPINDEX}]', "type":4,"delay":"30s","history":"7d"},
    # Calculated items
    {"name":"Total RAM (B)",  "key_":"esx.ram.total[{#SNMPINDEX}]", "type":19,"delay":"30s","history":"7d","units":"B",
     "formula":'last("snmp.get[.1.3.6.1.2.1.25.2.3.1.4.{#SNMPINDEX}]")*last("snmp.get[.1.3.6.1.2.1.25.2.3.1.5.{#SNMPINDEX}]")'},
    {"name":"Used RAM (B)",   "key_":"esx.ram.used[{#SNMPINDEX}]",  "type":19,"delay":"30s","history":"7d","units":"B",
     "formula":'last("snmp.get[.1.3.6.1.2.1.25.2.3.1.4.{#SNMPINDEX}]")*last("snmp.get[.1.3.6.1.2.1.25.2.3.1.6.{#SNMPINDEX}]")'},
    {"name":"Memory used %",  "key_":"esx.ram.pct[{#SNMPINDEX}]",   "type":19,"delay":"30s","history":"7d","units":"%",
     "formula":'last("esx.ram.used[{#SNMPINDEX}]")*100/last("esx.ram.total[{#SNMPINDEX}]")'}
]

items = zabbix_request("itemprototype.create", [
    {**p, "discoveryruleid": drule_id, "templateid": tpl_id} for p in protos
])
print("Item prototypes créés.")
