/**
 * The unit rail of the Market DNA workspace: the dataset and product in view, the evaluation switch, and the units
 * with their own price rows (GET /market-dna/units), the open one marked. District, city and region averages are left
 * out and counted (a store's policy is never built from them).
 */
import { problemMessage } from '../../api/client'
import { Badge, DemoBadge, Link, Select, Skeleton, Switch } from '../../design-system/components'
import { Panel } from '../../design-system/layout'
import { formatDate, formatNumber } from '../../lib/format'
import { OBSERVED_FAMILY } from '../shared/dataClass'
import type { ObservationDatasetOut, ObservationProductKey, useUnits } from './api'
import { factValue, inDistrict, scopeHref, tableRecords, unitHref, type Mode, type Scope } from './model'
import styles from './DnaPage.module.css'

export function UnitRail({
  mode,
  dataset,
  product,
  unitsQ,
  selected,
  onScope,
  district = null,
}: {
  mode: Mode
  dataset: ObservationDatasetOut
  product: ObservationProductKey
  unitsQ: ReturnType<typeof useUnits>
  selected: string | null
  onScope: (scope: Scope) => void
  district?: string | null
}) {
  const units = inDistrict(tableRecords(unitsQ.data, 'units'), district)
  const left = Number(factValue(unitsQ.data, 'aggregates_left_out') ?? 0)
  const owners = OBSERVED_FAMILY.has(dataset.data_class) // sample and simulated sellers appear as codes alone
  return (
    <Panel
      level="secondary"
      title="Birliklar"
      meta={unitsQ.data ? `${formatNumber(units.length)} ta${left > 0 ? ` · ${formatNumber(left)} ta o‘rtacha qator kirmadi` : ''}` : undefined}
    >
      <div className={styles.railControls}>
        {dataset.demo && <DemoBadge />}
        {district && (
          <p className={styles.meta}>
            <span>Tuman: {district}</span>
            <Link href={scopeHref({ dataset: dataset.dataset_id, product: product.product_key, eval: mode.synthetic })}>
              Barcha tumanlar
            </Link>
          </p>
        )}
        <Switch
          isSelected={mode.synthetic}
          isDisabled={mode.demo}
          onChange={(on) => onScope({ dataset: null, product: null, eval: on })}
        >
          Sintetik baholash rejimi
        </Switch>
        <Select
          label="Maʼlumotlar to‘plami"
          options={mode.datasets.map((d) => ({ id: d.dataset_id, label: d.label }))}
          selectedKey={dataset.dataset_id}
          onSelectionChange={(key) => onScope({ dataset: String(key), product: null, eval: mode.synthetic })}
        />
        <Select
          label="Mahsulot"
          // The Uzbek Latin label; spec_label keeps the source's own text (Russian on uzex.uz), never shown as a name.
          options={dataset.product_keys.map((k) => ({ id: k.product_key, label: k.label }))}
          selectedKey={product.product_key}
          onSelectionChange={(key) => onScope({ dataset: dataset.dataset_id, product: String(key), eval: mode.synthetic })}
        />
      </div>
      {unitsQ.isPending ? (
        <Skeleton shape="block" height="10rem" />
      ) : unitsQ.isError ? (
        <p className={styles.muted}>Birliklar yuklanmadi: {problemMessage(unitsQ.error)}</p>
      ) : (
        <nav aria-label="Birliklar ro‘yxati">
          <ul className={styles.rail}>
            {units.map((u) => {
              const id = String(u.entity_id)
              const current = id === selected
              return (
                <li key={id} data-current={current || undefined}>
                  <Link
                    href={unitHref(id, dataset.dataset_id, product.product_key, mode.synthetic, district)}
                    aria-current={current ? 'page' : undefined}
                  >
                    {String(u.entity_label)}
                  </Link>
                  <span className={styles.railMeta}>
                    {formatNumber(Number(u.observations))} ta · {formatDate(String(u.last_date))}
                    {owners && u.owner_id ? ` · ${String(u.owner_id)}` : ''}
                    {!u.posted && (
                      <Badge size="sm" tone="warning">
                        e’lon qilingan narx emas
                      </Badge>
                    )}
                    {u.stale === true && (
                      <Badge size="sm" tone="warning">
                        eskirgan
                      </Badge>
                    )}
                  </span>
                </li>
              )
            })}
          </ul>
        </nav>
      )}
    </Panel>
  )
}
