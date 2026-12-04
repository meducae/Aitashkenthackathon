/**
 * Filters of the surveillance matrix. Every value is in the URL (filters.ts); option lists come from
 * GET /surveillance/datasets, never from constants.
 */
import { parseDate, type CalendarDate } from '@internationalized/date'
import { useState } from 'react'
import {
  ComboBox,
  DateField,
  NumberField,
  SegmentedControl,
  Select,
  Switch,
  type SelectOption,
} from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { useRegistries } from '../goods/api'
import { EPISODE_MODES, MAX_ENTITIES, MAX_PRODUCTS, REGISTRY_FALLBACK, REGISTRY_IDS, type MatrixFilters } from './filters'
import type { SurveillanceDataset } from './types'
import styles from './UzexPage.module.css'

const ALL = '__all__'

export interface MatrixFiltersProps {
  filters: MatrixFilters
  datasets: readonly SurveillanceDataset[]
  dataset: SurveillanceDataset | undefined
  onChange: (change: Partial<MatrixFilters>) => void
  /** The organizer sample stands in because the snapshot has no observed series (README decision 53). */
  demo?: boolean
}

function toCalendar(value: string | null): CalendarDate | null {
  if (!value) return null
  try {
    return parseDate(value)
  } catch {
    return null
  }
}

/** A combobox that adds the chosen option to a list and clears itself. */
function AddCombo({
  label,
  options,
  onAdd,
  isDisabled,
  placeholder,
}: {
  label: string
  options: SelectOption[]
  onAdd: (id: string) => void
  isDisabled?: boolean
  placeholder: string
}) {
  const [input, setInput] = useState('')
  return (
    <ComboBox
      label={label}
      options={options}
      selectedKey={null}
      inputValue={input}
      onInputChange={setInput}
      onSelectionChange={(key) => {
        if (key === null) return
        onAdd(String(key))
        setInput('')
      }}
      placeholder={placeholder}
      isDisabled={isDisabled}
      menuTrigger="focus"
    />
  )
}

/** Registry names from the regulatory API (the stored legal documents), with a plain fallback while it loads. */
function useRegistryName(): (id: NonNullable<MatrixFilters['registry']>) => string {
  const registriesQ = useRegistries(null)
  return (id) => registriesQ.data?.find((r) => r.id === id)?.name_uz ?? REGISTRY_FALLBACK[id]
}

export function MatrixFiltersForm({ filters, datasets, dataset, onChange, demo = false }: MatrixFiltersProps) {
  const registryName = useRegistryName()
  const productOptions: SelectOption[] = (dataset?.products ?? [])
    .filter((p) => !filters.registry || p.registry_ids.includes(filters.registry))
    .filter((p) => !filters.products.includes(p.product_key))
    .map((p) => ({ id: p.product_key, label: p.label, description: p.product_key }))
  const entityOptions: SelectOption[] = (dataset?.entities ?? [])
    .filter((e) => !filters.entities.includes(e.entity_id))
    .map((e) => ({ id: e.entity_id, label: e.entity_label }))
  const priceTypes: SelectOption[] = (dataset?.price_types ?? []).map((p) => ({
    id: p.price_type,
    label: p.primary ? `${p.label_uz} (asosiy)` : p.label_uz,
  }))
  const primaryPriceType = dataset?.price_types.find((p) => p.primary)?.price_type ?? null
  const min = toCalendar(dataset?.coverage_start ?? null) ?? undefined
  const max = toCalendar(dataset?.coverage_end ?? null) ?? undefined

  return (
    <div className={styles.filterGrid}>
      <Select
        label="Ma’lumotlar to‘plami"
        name="dataset"
        options={datasets.map((d) => ({ id: d.dataset_id, label: d.label }))}
        selectedKey={dataset?.dataset_id ?? null}
        onSelectionChange={(key) =>
          key !== null && onChange({ dataset: String(key), products: [], entities: [], priceType: null })
        }
        isDisabled={!datasets.length}
        className={styles.filterWide}
      />
      <Select
        label="Reyestr"
        name="registry"
        options={[{ id: ALL, label: 'Barcha tovarlar' }, ...REGISTRY_IDS.map((id) => ({ id, label: registryName(id) }))]}
        selectedKey={filters.registry ?? ALL}
        onSelectionChange={(key) =>
          onChange({ registry: key === ALL || key === null ? null : (String(key) as MatrixFilters['registry']) })
        }
      />
      <Select
        label="Narx turi"
        name="price_type"
        options={priceTypes}
        selectedKey={filters.priceType ?? primaryPriceType}
        onSelectionChange={(key) => key !== null && onChange({ priceType: String(key) === primaryPriceType ? null : String(key) })}
        isDisabled={!priceTypes.length}
      />
      <AddCombo
        label="Tovar"
        placeholder={productOptions.length ? 'Tovar qo‘shish' : 'Boshqa tovar yo‘q'}
        options={productOptions}
        isDisabled={!productOptions.length || filters.products.length >= MAX_PRODUCTS}
        onAdd={(id) => onChange({ products: [...filters.products, id] })}
      />
      <AddCombo
        label="Korxona"
        placeholder={entityOptions.length ? 'Korxona qo‘shish' : 'Boshqa korxona yo‘q'}
        options={entityOptions}
        isDisabled={!entityOptions.length || filters.entities.length >= MAX_ENTITIES}
        onAdd={(id) => onChange({ entities: [...filters.entities, id] })}
      />
      <DateField
        label="Sanadan"
        name="from"
        value={toCalendar(filters.from)}
        minValue={min}
        maxValue={max}
        onChange={(v) => onChange({ from: v ? v.toString() : null })}
      />
      <DateField
        label="Sanagacha"
        name="to"
        value={toCalendar(filters.to)}
        minValue={min}
        maxValue={max}
        onChange={(v) => onChange({ to: v ? v.toString() : null })}
      />
      <div className={styles.filterWide}>
        <SegmentedControl
          label="Epizod rejimi"
          options={EPISODE_MODES.map((m) => ({ id: m.id, label: m.label }))}
          value={filters.mode}
          onChange={(mode) => onChange({ mode })}
          size="sm"
        />
        <p className={styles.filterHint}>
          <Icon name="info" size={12} /> {EPISODE_MODES.find((m) => m.id === filters.mode)?.description}
        </p>
      </div>
      <NumberField
        label="Eng kichik harakat"
        unit="%"
        minValue={0}
        maxValue={50}
        step={0.1}
        value={filters.minMove}
        onChange={(v) => onChange({ minMove: Number.isFinite(v) ? v : 0 })}
        description="Undan kichigi tekis hisoblanadi"
        formatOptions={{ maximumFractionDigits: 1 }}
      />
      {/* Without observed series the sample is what is shown: the switch says so and cannot be turned off. */}
      <div>
        <Switch
          name="synthetic"
          isSelected={filters.synthetic || demo}
          isDisabled={demo && !filters.synthetic}
          onChange={(on) => onChange({ synthetic: on, dataset: null, products: [], entities: [], priceType: null })}
          className={styles.filterSwitch}
        >
          Sintetik baholash rejimi
        </Switch>
        {demo && !filters.synthetic && (
          <p className={styles.filterHint}>
            <Icon name="info" size={12} /> Kuzatilgan narx qatori yo‘q: namuna ko‘rsatilmoqda.
          </p>
        )}
      </div>
    </div>
  )
}

/** Active product and enterprise filters as removable chips, with "clear all". */
export function ActiveFilterChips({
  filters,
  dataset,
  onChange,
}: {
  filters: MatrixFilters
  dataset: SurveillanceDataset | undefined
  onChange: (change: Partial<MatrixFilters>) => void
}) {
  const productLabel = (id: string) => dataset?.products.find((p) => p.product_key === id)?.label ?? id
  const entityLabel = (id: string) => dataset?.entities.find((e) => e.entity_id === id)?.entity_label ?? id
  const registryName = useRegistryName()
  const chips: { key: string; label: string; remove: () => void }[] = [
    ...(filters.registry
      ? [{ key: 'registry', label: `Reyestr: ${registryName(filters.registry)}`, remove: () => onChange({ registry: null }) }]
      : []),
    ...filters.products.map((id) => ({
      key: `p:${id}`,
      label: productLabel(id),
      remove: () => onChange({ products: filters.products.filter((v) => v !== id) }),
    })),
    ...filters.entities.map((id) => ({
      key: `e:${id}`,
      label: entityLabel(id),
      remove: () => onChange({ entities: filters.entities.filter((v) => v !== id) }),
    })),
  ]
  if (!chips.length) return null
  return (
    <ul className={styles.chips} aria-label="Qo‘llangan filtrlar">
      {chips.map((chip) => (
        <li key={chip.key}>
          <button type="button" className={styles.chip} onClick={chip.remove} aria-label={`${chip.label}: filtrni olib tashlash`}>
            <span>{chip.label}</span>
            <Icon name="close" size={12} />
          </button>
        </li>
      ))}
      <li>
        <button
          type="button"
          className={styles.clearAll}
          onClick={() => onChange({ registry: null, products: [], entities: [] })}
        >
          Hammasini tozalash
        </button>
      </li>
    </ul>
  )
}
