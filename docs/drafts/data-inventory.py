"""Directive 14 §4 inventory, generated from the live snapshot's own endpoints (read-only GETs, judge analyst).
Usage: python inventory.py BASE_URL OUT.md"""
import json, sys, time, urllib.request, http.cookiejar
from collections import Counter

base, out_path = sys.argv[1].rstrip("/"), sys.argv[2]
jar = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
op.addheaders = [("User-Agent", "Mozilla/5.0")]
op.open(urllib.request.Request(base + "/api/v1/auth/judge-sign-in", data=json.dumps({"role": "analyst"}).encode(),
                                headers={"Content-Type": "application/json"}), timeout=30)
def get(path):
    time.sleep(1)
    return json.load(op.open(base + "/api/v1" + path, timeout=90))
datasets = get("/sources/datasets")
obs = {d["dataset_id"]: d for d in get("/observations/datasets")}
fresh = get("/sources/data-freshness")
sources = {s["id"]: s for s in get("/sources")}
fr = {d["dataset_id"]: d for d in fresh["datasets"]}

CLASS = {"observed_public": "kuzatilgan ochiq", "observed_authorized": "ruxsatli kuzatuv",
         "aggregated_observations": "kuzatilgan (agregat)", "synthetic_evaluation": "sintetik baholash"}
def klass(d, f):
    c = CLASS.get(d["data_class"], d["data_class"])
    if d["dataset_id"] == "uzex_registry_sample":
        return c + ": tashkilotchi namunasi (o‘ylab topilgan bitimlar)"
    if f.get("demo"):
        return c + ": generatsiya qilingan namuna («Namuna ma’lumot»)"
    return c
TYPE = {"range": "minimal–maksimal (narx oralig‘i)", "range_min": "minimal", "range_max": "maksimal",
        "exchange_quote": "birja kotirovkasi", "average_market": "statistik o‘rtacha", "district_average": "statistik o‘rtacha (tuman)",
        "executed": "bitim narxi", "initial_offered": "boshlang‘ich (taklif)", "shelf": "javon narxi"}
FACTORS = {"exchange_rates": "valyuta kursi", "interest_rates": "foiz stavkasi"}
OTHER = {"intl_price_observations": "xalqaro taqqoslash namunasi (narx)", "retail_observations": "chakana javon narxi",
         "district_retail_prices": "chakana; agregat (tuman); statistik o‘rtacha"}
def kinds(o, d):
    k = d["observation_kind"]
    if k in FACTORS:
        return f"iqtisodiy ko‘rsatkich: {FACTORS[k]} (izohlovchi omil, tovar narxi emas)"
    if o is None:
        return OTHER.get(k, k) + ("" if d["rows"] else " (bu snapshotda qator yo‘q)")
    k = []
    k.append({"exchange": "birja", "wholesale": "ulgurji", "retail": "chakana"}.get(o["market_type"], o["market_type"]))
    k.append({"seller": "korxona darajasi", "product": "agregat (bozor yoki hudud)"}.get(o["entity_level"], o["entity_level"]))
    k += [TYPE.get(p["price_type"], p["price_type"]) + (" (asosiy)" if p["primary"] else "") for p in o["price_types"]]
    return "; ".join(k)

lines = [f"# Data: multi-source inventory (draft, xray-data; generated)", "",
         f"Directive 14 §4. Generated from the live snapshot `{fresh['snapshot_id']}` (contract {fresh['contract_version']}, built "
         f"{fresh['built_at'][:16].replace('T', ' ')} UTC) by `docs/drafts/data-inventory.py`, from `GET /sources/datasets`, "
         "`/observations/datasets`, `/sources/data-freshness` and `/sources`. Nothing is typed by hand; rerun it after a rebuild.", "",
         "Data classes are never mixed: each row is one dataset with one class. An exchange rate is an explanatory factor, "
         "never a commodity price; a regional or city average is an aggregate, never an enterprise observation.", "",
         "| Dataset | Source | Class | Price kind | Frequency | Geography | Unit | Coverage | Rows | Freshness | Provenance |",
         "|---|---|---|---|---|---|---|---|---:|---|---|"]
for d in sorted(datasets, key=lambda x: (x["data_class"] != "observed_public", x["data_class"], x["dataset_id"])):
    o, f, s = obs.get(d["dataset_id"]), fr.get(d["dataset_id"], {}), sources.get(d["source_id"], {})
    freq = (o or {}).get("freq") or f.get("freq") or "—"
    geo = (o or {}).get("geography") or "—"
    unit = (o or {}).get("price_unit_label") or {"exchange_rates": "so‘m / 1 USD", "interest_rates": "foiz"}.get(d["observation_kind"], "—")
    cov = f"{d['coverage_start'] or '—'} → {d['coverage_end'] or '—'}"
    keys = f", {len(o['product_keys'])} mahsulot kaliti" if o else ""
    status = f"{f.get('age_days', '—')} kun" if f.get("newest_obs_date") else "kuzatuv yo‘q"
    prov = (s.get("homepage_url") or "—") + (f"; {d['files'] and len(d['files'])} fayl" if d.get("files") else "")
    lines.append(f"| `{d['dataset_id']}` | {s.get('name', d['source_id'])} | {klass(d, f)} | "
                 f"{kinds(o, d)} | {freq} | {geo} | {unit} | {cov} | {d['rows']:,}{keys} | {status} | {prov} |".replace(",", " ", 0))
if "intl_demo" in {d["dataset_id"] for d in datasets}:
    lines += ["", "`intl_demo` leaves at the next snapshot build: its generator was removed in F1 (6b3a746)."]
lines += ["", "`cbu_base_rate` is a daily step series expanded from the CBU's rate decisions (`GET /regulatory/reference-rates`), "
          "not one observation per day."]
lines += ["", "Class totals (`/sources/data-freshness` → `classes`), never added together:", ""]
for c in fresh["classes"]:
    lines.append(f"- {CLASS.get(c['data_class'], c['data_class'])}: {c['datasets']} to‘plam, {c['rows']:,} qator, eng yangi kuzatuv {c['newest_obs_date']}.")
lines += ["", "Sources registered without rows in this snapshot (`GET /sources`):", ""]
have = {d["source_id"] for d in datasets if d["rows"]}
for sid, s in sorted(sources.items()):
    if sid not in have:
        lines.append(f"- `{sid}` ({s['name']}): {s['integration_state']}" + (f", {s['integration_note']}" if s.get("integration_note") else ""))
open(out_path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print(len(datasets), "datasets", fresh["snapshot_id"])
