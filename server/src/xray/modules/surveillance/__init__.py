"""Daily surveillance (directive 04, uzex_daily_surveillance_engine): enterprise-product price series, daily changes,
upward episodes, monitoring signals, the analysts' matrix, its Excel export and upload verification.

  engine.py       pure series, change and episode logic (no I/O)
  changepoint.py  PELT structural breaks (ruptures)
  detectors.py    monitoring signals from series, episodes, benchmarks, supply and auction prices
  rules.py        versioned rule defaults, legend conditions, loading and seeding ana.monitoring_rules
  data.py         reading obs.* from the snapshot (or an uploaded file loaded into DuckDB)
  service.py      matrix, datasets, enterprise series and the full computation used by runs and uploads
  store.py        persisted runs, episodes and signals (PostgreSQL)
  upload.py       price observation CSV v1 parsing and verification
  export.py       matrix.xlsx
  jobs.py, cli.py, router.py"""
