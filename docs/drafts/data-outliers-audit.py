"""§7 outlier audit over one snapshot: every check prints its query result; nothing is judged here."""
import json, sys
import duckdb
from xray.contracts.observations import MarketWatchRequest
from xray.modules.observations.market_watch import market_watch

con = duckdb.connect(sys.argv[1], read_only=True)
sid = con.execute("SELECT snapshot_id FROM meta.snapshot").fetchone()[0]
q = lambda sql, *p: con.execute(sql, list(p)).fetchall()
REAL = "('observed_public','observed_authorized','aggregated_observations')"
print("snapshot", sid)

print("\n## A. findings by rule")
for r in q("SELECT rule_id, dataset_id, count(*), count(*) FILTER (WHERE decision IS NULL), string_agg(DISTINCT resulting_state, ',') FROM meta.quality_findings GROUP BY 1,2 ORDER BY 1,2"):
    print(r)
for r in q("SELECT rule_id, dataset_id, record_id, detail FROM meta.quality_findings WHERE rule_id IN ('audit20.power_of_ten','price_data_guard.scale_break','audit20.stated_currency','conflicting_price') ORDER BY 1,2,3"):
    print("  ", r)

print("\n## B. market-watch changes |pct| >= 50 or scale-step guarded")
for origin in ("observed", "synthetic"):
    out = market_watch(con, sid, MarketWatchRequest(origin=origin, include_demo=False))
    for g in out.groups:
        for row in g.rows:
            for c in row.changes:
                big = c.pct_change is not None and abs(c.pct_change) >= 50
                if big or (c.reason or "").startswith("Manba qiymatida"):
                    print(origin, row.dataset_id, row.product_key, (row.spec_label or row.product_label or "")[:50], c.interval, c.from_period, c.to_period,
                          c.from_value, c.to_value, c.pct_change, c.comparable, (c.reason or "")[:40], "missing", c.missing_periods)

print("\n## C. zero, negative or missing prices")
print(q(f"SELECT dataset_id, count(*) FILTER (WHERE price <= 0), count(*) FILTER (WHERE price IS NULL) FROM obs.price_observations GROUP BY 1 ORDER BY 1"))
print("ref missing cells", q("SELECT s.dataset_id, count(*) FROM ref.observations o JOIN ref.series s USING (series_id) WHERE o.is_missing GROUP BY 1"))

print("\n## D. duplicates: same entity, key, price type and day")
print(q(f"""SELECT dataset_id, count(*), count(*) FILTER (WHERE n_prices > 1) FROM (
  SELECT dataset_id, entity_id, product_key, price_type, obs_date, count(*) n, count(DISTINCT price) n_prices
  FROM obs.price_observations WHERE eligible GROUP BY ALL HAVING count(*) > 1) GROUP BY 1"""))
for r in q(f"""SELECT dataset_id, entity_id, product_key, price_type, obs_date, list(price ORDER BY price) FROM obs.price_observations
  WHERE eligible AND data_class IN {REAL} GROUP BY ALL HAVING count(DISTINCT price) > 1 LIMIT 8"""):
    print("  ", r)

print("\n## E. kg against t: per product, median normalized price per dataset (real data)")
rows = q(f"""SELECT product_id, dataset_id, any_value(price_unit_label), median(price_value), count(*) FROM obs.price_observations
  WHERE eligible AND data_class IN {REAL} AND product_id IS NOT NULL AND unit <> 'unknown' GROUP BY 1,2 ORDER BY 1,2""")
by = {}
for pid, ds, lab, med, n in rows: by.setdefault(pid, []).append((ds, lab, med, n))
for pid, vals in by.items():
    if len(vals) > 1:
        meds = [v[2] for v in vals if v[2]]
        ratio = max(meds) / min(meds) if meds and min(meds) > 0 else None
        flag = "  <== check" if ratio and ratio >= 5 else ""
        print(pid, [(d, l, round(m, 2), n) for d, l, m, n in vals], "ratio", round(ratio, 2) if ratio else None, flag)

print("\n## F. pack sizes: keys whose source text names a count or pack")
for r in q(r"""SELECT dataset_id, product_id, any_value(spec_label), unit, price_unit_label, round(median(price_value),2), count(*) FROM obs.price_observations
  WHERE regexp_matches(spec_label, '\d+\s*(dona|donasi|шт|штук|kg|кг|l\b|litr|литр|qop|мешк|qadoq|упак)', 'i') GROUP BY dataset_id, product_id, product_key, unit, price_unit_label ORDER BY 1,2 LIMIT 40"""):
    print("  ", r)

print("\n## G. currency")
print(q("SELECT dataset_id, currency, count(*) FROM obs.price_observations GROUP BY 1,2 ORDER BY 1,2"))

print("\n## H. minimum above maximum on the same entity, key and day")
print(q("""SELECT a.dataset_id, count(*) FROM obs.price_observations a JOIN obs.price_observations b
  ON a.dataset_id=b.dataset_id AND a.entity_id=b.entity_id AND a.product_key=b.product_key AND a.obs_date=b.obs_date
  WHERE a.price_type='range_min' AND b.price_type='range_max' AND a.price > b.price GROUP BY 1"""))

print("\n## I. one product key with several units or unit labels")
print(q("SELECT dataset_id, product_key, list(DISTINCT unit), list(DISTINCT price_unit_label), count(*) FROM obs.price_observations GROUP BY 1,2 HAVING count(DISTINCT price_unit_label) > 1 LIMIT 10"))

print("\n## J. registry sample: initial against executed price types per key")
print(q("SELECT price_type, count(*), round(median(price_value),0) FROM obs.price_observations WHERE dataset_id='uzex_registry_sample' GROUP BY 1"))

print("\n## K. enterprise grouping: uzex_monitoring seller labels that look like product text")
print(q(r"""SELECT entity_id, display_label FROM obs.entities WHERE dataset_id='uzex_monitoring' AND real_identity
  AND (regexp_matches(display_label, '^[0-9%(),.]') OR regexp_matches(display_label, '(азота|марка|класс|сорт|мешк)', 'i'))"""))
print("labels shared by several entity ids", q("SELECT display_label, count(*) FROM obs.entities WHERE dataset_id='uzex_monitoring' GROUP BY 1 HAVING count(*) > 1 LIMIT 10"))

print("\n## L. class contamination: a dataset with several classes, demo rows outside demo datasets")
print(q("SELECT dataset_id, count(DISTINCT data_class) FROM obs.price_observations GROUP BY 1 HAVING count(DISTINCT data_class) > 1"))
print(q("SELECT d.dataset_id, d.provenance FROM meta.datasets d WHERE d.dataset_id IN (SELECT dataset_id FROM meta.dataset_demo)"))
