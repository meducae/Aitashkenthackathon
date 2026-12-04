/**
 * The region map of one registry layer, synchronised with the terminal state (decision 62; directive 11 11.SYNC,
 * NARX-NAZORATI §13.4). It reads `layer` and `region` and writes them: a region chosen here is the region of every
 * view that reads the state (chart, inspector, market watch), and a region chosen there is highlighted here. The picker
 * lists the registry's region layers; a layer id the registry does not have is said, and the default layer is shown.
 * MapLibre loads lazily (RegionMap's canvas chunk): import this module from lazy pages only.
 */
import { useMemo } from 'react'
import type { Provenance } from '../../../api/generated/contracts'
import { SegmentedControl, Skeleton } from '../../../design-system/components'
import { setTerminalHover, useTerminalHover, useTerminalState } from '../../../workspace/terminal'
import { linkText } from '../format'
import { RegionMap, type RegionValue } from '../RegionMap'
import { DEFAULT_LAYER, layerById, layersFor } from './layers/registry'
import type { LayerQuery, MapLayerDefinition } from './layers/types'
import localStyles from '../Local.module.css'
import styles from './RegionLayerMap.module.css'

export interface RegionLayerMapProps {
  /** What the layer's provider is asked: the host's dataset, product, price type and frame (null: the newest). */
  query: Omit<LayerQuery, 'resolution' | 'region'>
  /** The map's accessible name and the table's caption, e.g. "Shakar · 25-noyabr 2026". */
  title: string
  /** The host's data class, shown until the layer's response names its own. */
  dataClass: Provenance
  /** Where the ranked table goes: beside the map from 1280 px (default), or below it. */
  tableLayout?: 'below' | 'side'
}

export function RegionLayerMap({ query, title, dataClass, tableLayout = 'side' }: RegionLayerMapProps) {
  const [state, update] = useTerminalState()
  // The shared hover (memory only, never the URL): another view's region, or a district's region; never its own.
  const hover = useTerminalHover()
  const hovered = hover && hover.source !== 'map' ? (hover.region ?? hover.district?.slice(0, 4) ?? null) : null
  const asked = layerById(state.layer)
  const layer = asked?.resolution.includes('region') ? asked : DEFAULT_LAYER
  const options = layersFor('region').map((l) => ({ id: l.id, label: l.title }))
  return (
    <div className={styles.panel} data-layer={layer.id}>
      <div className={styles.picker}>
        <SegmentedControl
          label="Xarita ko‘rsatkichi"
          size="sm"
          options={options}
          value={layer.id}
          // A layer is a selection (a history entry); the default layer is never written to the link.
          onChange={(id) => update({ layer: id === DEFAULT_LAYER.id ? null : id })}
        />
      </div>
      {state.layer && state.layer !== layer.id ? (
        <p className={localStyles.caption}>
          «{linkText(state.layer)}» ko‘rsatkichi bu xaritada yo‘q: {DEFAULT_LAYER.title.toLowerCase()} ko‘rsatilmoqda.
        </p>
      ) : null}
      <LayerValuesMap
        key={layer.id}
        layer={layer}
        query={{ ...query, resolution: 'region', region: null }}
        title={title}
        dataClass={dataClass}
        tableLayout={tableLayout}
        selected={state.region}
        onSelect={(soato) => update({ region: soato, district: null })}
        hovered={hovered}
        onHoverRegion={(soato) => setTerminalHover(soato ? { source: 'map', region: soato } : null)}
      />
    </div>
  )
}

interface LayerValuesMapProps {
  layer: MapLayerDefinition
  query: LayerQuery
  title: string
  dataClass: Provenance
  tableLayout: 'below' | 'side'
  selected: string | null
  onSelect: (soato: string) => void
  hovered: string | null
  onHoverRegion: (soato: string | null) => void
}

/** One layer's values on the map; keyed by the layer id, so the layer's provider hook keeps its order. */
function LayerValuesMap({ layer, query, title, dataClass, tableLayout, selected, onSelect, hovered, onHoverRegion }: LayerValuesMapProps) {
  const shown = layer.useValues(query)
  const values = useMemo(() => {
    const out = new Map<string, RegionValue>()
    for (const [soato, v] of shown.values) {
      out.set(soato, { value: v.value, text: v.text, ...(v.change ? { changeText: v.change.text, direction: v.change.direction } : {}) })
    }
    return out
  }, [shown.values])
  if (shown.status === 'pending') return <Skeleton shape="block" height="22rem" />
  const diverging = layer.scale === 'diverging'
  const scope =
    shown.domain?.scope === 'series'
      ? 'Rang shkalasi barcha davrlar uchun bir xil.'
      : 'Rang shkalasi faqat shu davr qiymatlari bo‘yicha: davrlar orasida rang solishtirilmaydi.'
  return (
    <>
      {shown.status === 'error' || shown.status === 'unavailable' ? (
        <p className={localStyles.caption}>
          {layer.title}: {shown.reason}
        </p>
      ) : null}
      <RegionMap
        values={values}
        title={title}
        legend={{ label: layer.title, unit: shown.unit ?? undefined }}
        selected={selected}
        onSelect={onSelect}
        dataClass={shown.dataClass ?? dataClass}
        tableLayout={tableLayout}
        selectWithoutValue
        scale={diverging ? 'diverging' : 'sequential'}
        bound={diverging && shown.domain?.scope === 'series' ? shown.domain.max : null}
        missingLabel={shown.status === 'unavailable' ? 'faqat tuman darajasida' : layer.missing.label}
        notes={[layer.method, diverging ? `${scope} Nol o‘rtadagi rangda.` : scope]}
        changeColumn={!diverging}
        hovered={hovered}
        onHoverRegion={onHoverRegion}
      />
    </>
  )
}
