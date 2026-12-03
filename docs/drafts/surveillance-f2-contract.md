# Draft: surveillance contract changes for F2 (directive 12 §5 items 1–3)

Status: approved by the supervisor (2026-12-03, about 23:45) and agreed with web and hypweb. Every addition is
optional for existing clients: no field is removed or renamed.

## 1. Scope

A new query parameter on `GET /surveillance/signals`, `GET /surveillance/price-episodes` and the new endpoints below:

- `scope = all | social_basket`, default `all`.
- `social_basket` keeps the products in registry B: `obs.monitored_products.registry_id = 'essential_goods'`, the
  socially important products of the VMQ-716 regulation, annex 1. These are the same products as the matrix's
  «Reyestr» filter.
- `all` keeps every daily series of the dataset. On uzex_monitoring that is every contract in the open window.

`Page[...]` stays as it is: it does not echo the scope. The summary below states the scope and the counting unit.

## 2. Summary: `GET /surveillance/summary?dataset_id=&scope=`

`SurveillanceSummary`:

| Field | Meaning |
|---|---|
| `dataset_id`, `data_class`, `snapshot_id`, `run_id` | as elsewhere |
| `as_of` | the latest observed date of the dataset |
| `scope`, `scope_label` | `all` «Barcha birja shartnomalari», or `social_basket` «Ijtimoiy savat» |
| `scope_basis` | one sentence on what the scope holds, for example «VMQ-716 Nizomiga 1-ilova: ijtimoiy ahamiyatga ega mahsulotlar» |
| `products`, `series` | the products and series in scope |
| `counts` | a list of `{key, label, unit, value}`, where `unit` is `event` or `row` |

The count keys:
- `events_open`: events with at least one open rule signal (unit `event`).
- `signals_open`: open rule signals, without insufficient_data (unit `row`).
- `episodes_ongoing`: ongoing episodes (unit `row`).
- `events_ongoing`: ongoing events (unit `event`).
- `data_limits`: open insufficient_data signals, «Ma’lumot cheklovlari» (unit `row`).

The 510 shown today is the total of `/signals` with no filter: 14 rule signals plus 496 insufficient_data rows. It
never appears as a filtered or event count again: the client reads the count with its own unit and scope.

## 3. Events: `GET /surveillance/events?dataset_id=&scope=&status=&limit=&offset=`

One event per contract and window.
- The min and max episodes (`range_min`, `range_max`) belong to one event when they share the dataset, seller,
  product key, unit, market and contract type, and their windows overlap or touch.
- The event's window is the union of the members' windows.
- On uzex.uz a product key without a stated unit is one contract («· shartnoma N»). With a unit it is the
  seller's specification, and the event lists every contract id seen in the window.

`SurveillanceEvent`:

| Field | Meaning |
|---|---|
| `event_key` | stable: dataset, the series key without its price type, and the window start |
| `dataset_id`, `data_class`, `entity_id`, `entity_label`, `product_key`, `product_label`, `unit_label` | |
| `contract_ids` | from the stored observations in the window |
| `start_date`, `end_date`, `status` | `status` is `ongoing` when any member is ongoing |
| `open` | at least one open rule signal (state new, reviewing or escalated) |
| `members` | `[{price_type, price_type_label, episode_key, before_date, before_price, end_price, cumulative_pct, increases, status}]` |
| `signals` | every signal of the member series whose period overlaps the window: `{signal_id, signal_key, kind, kind_label, rule_id, rule_version, price_type, title, priority_tier, state, start_date, end_date}`. Nothing is merged or dropped. |
| `priority_tier` | the highest tier among the signals, or `none` |
| `source_pages` | `[{contract_id, url}]`, see §5 |

`status = open` keeps events with an open rule signal; `ongoing` keeps events with an ongoing member. Sorting:
priority tier, then the largest member R, then the latest end date.

## 4. Movers on one comparable window: `GET /surveillance/movers?dataset_id=&scope=&limit=`

- The window is the dataset's last two trading days that have observations: `from` is the previous trading day and
  `to` is `as_of`. The response states it: `window {from, to, basis: «oxirgi ikki savdo kuni»}`.
- Only series observed on both days rank. The response gives the number ranked and the number left out (no
  observation on one of the two days).
- Each row carries `entity_label`, `product_label`, `contract_ids`, `price_type` with its label, `unit_label`
  («lot narxi, birlik e’lon qilinmagan» where the source states no unit), `from_price`, `to_price` and `pct`.
- It returns the rises and the falls, at most `limit` (default 5) each.

Web decides whether the Monitoring movers strip uses this for exchange contracts. Data's market-watch rows stay
data's.

## 5. Evidence deep link

- `Episode`, `EpisodeContext` and `SurveillanceEvent` gain `source_pages: [{contract_id, url}]`.
- The url is the observation's stored `obs.observation_evidence.source_url` (uzex.uz
  `/home/monitoring?contractid=…`) with `start` set to the episode's `before_date` and `end` to the day after its
  `end_date`. The page's end date is exclusive, as the fetcher treats it (`sources/fetch.py`).
- Nothing is hard-coded: the host and contract come from the stored row. A dataset without a stored page URL gives `[]`.
- Regression: contract 424896, max 16→17 Nov (before 13 Nov), gives `contractid=424896&start=2026-11-13&end=2026-11-18`.

## 6. Reason-code labels

Done in F1 (67fb65a) on the web: `FLAG_LABEL` in `features/uzex/present.ts` is typed on the API's flag union and uses
the legend's own names; `SIGNAL_FIELD_LABEL` and `SIGNAL_KIND_LABEL` cover the signal card. If hypweb prefers labels
from the server, the series response can carry the matrix's `legend` (the same `LegendItem` list). That is optional.

## 7. Speed

Measured on the local snapshot (read-only):
- uzex_monitoring: 100 events, 52 of them pairing min and max, in 0.03 s.
- uzex_registry_sample: 85,016 events in 5.4 s for a cold build.

The built list is cached per run, scope and signal_states fingerprint (8 entries), and source pages are resolved only
for the events a page returns.
