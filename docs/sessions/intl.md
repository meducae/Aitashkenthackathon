# Session intl: international benchmark intelligence (directive 09 §6.7)

Read `docs/sessions/_common.md` first (gate, lock, quality standard, verification, shared files), then
`docs/directives/09-master-optimization.md` in full (§6.7 is yours; §3, §5, §18 and §21 bind it), and README decisions
13, 27, 40, 41, 48 and 52 in `docs/directives/README.md`.

## Goal

Price benchmarking of Uzbekistan's essential goods against comparable markets (Kazakhstan, Kyrgyzstan and other
economically relevant countries), built in full (the user's decision 52: nothing deferred), with directive 09's honesty
rules intact:

- never classify a domestic price as excessive because a foreign price is lower (decision 48): a comparison is context,
  never a finding;
- never introduce a comparison without defensible product matching and accessible, verified data;
- never fabricate or fill in a foreign price.

Where verified data does not exist, the capability still ships, tested on fixtures, with the honest state
"tasdiqlangan ma'lumot yo'q" and the documented search.

## Work, in order

1. **Source search, before any adapter.** Official statistics first: Kazakhstan's Bureau of National Statistics
   (stat.gov.kz), Kyrgyzstan's National Statistical Committee (stat.gov.kg), and others with published average prices of
   consumer goods (Tajikistan, Russia's Rosstat, Turkmenistan if published). For each: what is published (goods,
   units, frequency, regions, retail or wholesale), the format (API, CSV, XLSX), robots.txt, the terms of use, licence,
   attribution. Record each in `data/reference/SOURCES.md` (URL, fetch date, sha256, quoted terms) and in
   `docs/research/international-benchmark.md`. No login, captcha or paywall bypass; a generic User-Agent; at most one
   request per second; backoff. One-off downloads of verified, permitted files are fine; a recurring collector is
   enabled only after the user confirms it through the lead and the supervisor.
2. **Contract (additive, the lead reviews at merge):** `server/src/xray/contracts/intl.py`, schema `intl.*` with
   migration **0012** (down_revision "0011"; check the head on platform/v1 before writing it): foreign observation,
   comparison, adjustment steps, limitations.
3. **Engine** in `server/src/xray/modules/intl/**`:
   - product matching to the one product catalogue (session data's), with the specification and package normalized to
     a comparable unit; ambiguous matches go to review, never auto-matched by name similarity;
   - currency conversion at the observation date from official rates (the Central Bank of Uzbekistan publishes KZT,
     KGS, RUB and others; ask session data to store the currencies you need, with lineage);
   - VAT treatment per country with its stated rate and source; wholesale never compared with retail;
   - logistics and quality as stated caveats, or as adjustments only with data; purchasing power parity only from a
     published source (for example the World Bank ICP), stated as such;
   - each comparison is a stepwise, reproducible adjustment table with its sources and limitations.
4. **Ingestion path:** adapters for the verified sources (file import first), with lineage like every other source, and
   a builder hook (`xray.modules.intl.snapshot`) that session data wires into the snapshot build.
5. **API:** `GET /intl/benchmarks` (product, period) with `market.read`; typed results, never a probability or a verdict.
6. **Web:** a lazily loaded panel component in `web/src/features/intl/**` (`IntlBenchmarkPanel`) that session web
   places on the product page, with the honest empty state. Never in the first-load chunk.
7. **Analyst:** describe the endpoint for session analyst, which adds the tool.
8. **Acceptance:** tests on fixtures (matching, currency at the date, VAT, the never-excessive rule, the empty state)
   and, with verified data, one real comparison checked by hand from the source rows.

## Files

Yours: `server/src/xray/modules/intl/**`, `server/tests/intl/**`, `web/src/features/intl/**`, the research doc, your
SOURCES.md entries. Through the lead: the contract, the migration, `app_modules.py`, the CLI export and gen-api names.
