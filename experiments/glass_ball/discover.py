import datetime as dt, json, re, urllib.parse, urllib.request
catalog = "https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services"
def get(url, **params):
    assert url.startswith(catalog), "non-city source blocked"
    request = urllib.request.Request(url + "?" + urllib.parse.urlencode({"f": "json", **params}), headers={"User-Agent": "Brain-GB2-public-data-smoke/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        assert response.geturl().startswith(catalog), "unexpected redirect"
        raw = response.read(1000001)
    assert len(raw) <= 1000000, "response cap exceeded"
    data = json.loads(raw)
    if "error" in data:
        raise RuntimeError(data["error"])
    return data
# Start with public source catalog, not a preselected service/layer URL.
services = get(catalog)["services"]
matches = [s for s in services if s.get("type") == "FeatureServer" and s.get("name", "").lower().endswith("building_permits")]
assert len(matches) == 1, "ambiguous or missing permit source"
name = matches[0]["name"]
assert re.fullmatch(r"[A-Za-z0-9_]+", name), "unsafe name"
service = catalog + "/" + name + "/FeatureServer"
layers = get(service)["layers"]
candidates = [l for l in layers if "permit" in l.get("name", "").lower()]
assert len(candidates) == 1, "ambiguous or missing permit layer"
layer = service + "/" + str(int(candidates[0]["id"]))
meta = get(layer)
fields = {f["name"] for f in meta["fields"]}
required = {"issued_date", "amt_estimated_contractor_cost", "permit_type", "proposed_use_type"}
assert required <= fields, "required schema absent"
today = dt.datetime.now(dt.timezone.utc).date()
cutoff = today - dt.timedelta(days=30)
# Local work at a deliberately bounded project-cost scale; exclude private
# names, street addresses, geometry, and descriptions from the response.
where = f"issued_date >= DATE '{cutoff}' AND issued_date <= DATE '{today}' AND amt_estimated_contractor_cost BETWEEN 1000 AND 100000"
params = dict(where=where, outFields="issued_date,permit_type,proposed_use_type,amt_estimated_contractor_cost", orderByFields="issued_date DESC", resultRecordCount=5, returnGeometry="false")
query_url = layer + "/query?" + urllib.parse.urlencode({"f":"json", **params})
data = get(layer + "/query", **params)
rows = [item["attributes"] for item in data["features"]]
assert 0 < len(rows) <= 5, "no bounded live permit sample"
for row in rows:
    assert set(row) == required, "unexpected returned fields"
    assert 1000 <= row["amt_estimated_contractor_cost"] <= 100000, "project cost outside target band"
    issued = row["issued_date"]
    date = dt.datetime.fromtimestamp(issued/1000,dt.timezone.utc).date() if isinstance(issued,(int,float)) else dt.date.fromisoformat(issued[:10])
    assert cutoff <= date <= today, "stale permit"
print(json.dumps({"catalog": catalog, "catalog_entries": len(services), "discovered_source": layer, "query_url": query_url, "data_last_edit_ms": meta.get("editingInfo", {}).get("lastEditDate"), "query": where, "samples": rows, "retrieved_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "limitations": "Permits are market activity signals, not open contracts or guaranteed buyer intent. Cost is an estimate, not obtainable revenue."}, sort_keys=True))
