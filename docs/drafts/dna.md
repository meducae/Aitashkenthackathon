# xray-dna drafts for the F2 merge (2026-12-04)

For the supervisor to merge into `docs/architecture/CONTRACTS.md` and the known-limitations list. This file edits
neither.

## Contract change (additive): `DnaParameterOut` (`server/src/xray/contracts/dna.py`)

| Field | Type | Meaning |
|---|---|---|
| `min_n` | `int \| null` | The method's required sample for this parameter (directive 14 §11), from `market_dna/estimate.py` `MIN_SAMPLE`. Null for counts and coverage, which need none. |
| `min_n_basis` | `string \| null` | What `min_n` counts, in Uzbek (e.g. «yaroqli ketma-ket interval», «narx o‘zgarishi», «model qatori»). |

Filled on every read by `market_dna/service._parameter`, so stored profiles carry it without a migration. The thresholds
belong to the model version (`market_dna/1.1.0`).

## Known limitation (directive 14 §12, next stage): collinear drivers

The price explanation estimates its macro drivers (USD/UZS, wholesale price) jointly, so their sum is never double
counted, and seasonality and the common shock are fitted on what the drivers leave. When two drivers move together,
their individual shares are not identified. The model does not yet measure this (no VIF check), so a run whose drivers
beat drift shows them separately. Next stage: a VIF check on the training design that withholds the split, with its
reason, above a stated threshold.
