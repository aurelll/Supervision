import json

with open("static/geojson/custom.geo.json", encoding="utf-8") as f:
    data = json.load(f)

all_keys = set()
for feat in data["features"]:
    all_keys.update(feat.get("properties", {}).keys())

print("Clés trouvées dans properties:")
for k in sorted(all_keys):
    print("-", k)
