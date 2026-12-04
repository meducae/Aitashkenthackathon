/**
 * The research canvas (directive 08, 09 §14): one turn's server-validated blocks laid out by intent. canvasLayout
 * places every block in a region by its type and reads the intent from the kind of the result behind the dominant
 * panel; gridAreas turns the intent's composition into a grid for wide and narrow containers. The model never
 * chooses the layout and nothing outside blocks.v1 is rendered.
 *
 * Blocks with stored results can be opened in the inspector; the selected block is outlined. A placed block never
 * changes region. The intent can change once per turn, when the dominant panel's kind arrives (the same request that
 * draws that panel); a saved answer waits for it, so it is laid out once.
 */
import { type CSSProperties, useMemo } from 'react'
import { Badge, Skeleton } from '../../design-system/components'
import { useStoredResults } from './api'
import { BlockInspectProvider, BlockView } from './blocks'
import { INTENT_LABELS, REGIONS, type Region, canvasLayout, gridAreas, panelResultId } from './layout'
import type { Block } from './model'
import styles from './Canvas.module.css'

const REGION_LABELS: Record<Region, string> = {
  headline: 'Xulosa',
  metrics: 'Asosiy ko‘rsatkichlar',
  dominant: 'Asosiy panel',
  supporting: 'Qo‘shimcha panellar',
  findings: 'Topilmalar',
  context: 'Iqtisodiy kontekst va muqobil izohlar',
  caveats: 'Cheklovlar',
  sources: 'Manbalar va usul',
  next: 'Keyingi savollar',
}

export interface CanvasProps {
  blocks: readonly Block[]
  /** Index of the block shown in the inspector, or null for the whole turn. */
  selected: number | null
  onSelect: (index: number | null) => void
  /** The turn is streaming in this tab: blocks show as they arrive and limitations keep their arrival order. */
  streaming?: boolean
}

export function Canvas({ blocks, selected, onSelect, streaming = false }: CanvasProps) {
  const panelIds = useMemo(
    () => [...new Set(blocks.map(panelResultId).filter((id): id is string => id !== null))],
    [blocks],
  )
  const panels = useStoredResults(panelIds)
  const kindKey = panels.map((q) => q.data?.kind ?? '').join('|')
  const layout = useMemo(() => {
    const kinds = new Map(kindKey.split('|').map((kind, i) => [panelIds[i], kind || null] as const))
    return canvasLayout(blocks, (id) => kinds.get(id), { streaming })
  }, [blocks, panelIds, kindKey, streaming])
  const lead = layout.leadResultId
  const leadPending = lead !== null && (panels[panelIds.indexOf(lead)]?.isPending ?? false)
  if (leadPending && !streaming) {
    return (
      <div className={styles.frame} aria-busy="true">
        <Skeleton shape="text" lines={2} />
        <Skeleton shape="block" height="22rem" />
      </div>
    )
  }
  const areas = gridAreas(layout)
  const style = { '--canvas-areas-wide': areas.wide, '--canvas-areas-narrow': areas.narrow } as CSSProperties

  return (
    <div className={styles.frame}>
      {layout.intent !== 'general' ? (
        <p className={styles.intent}>
          {/* neutral: every block carries its own data-class badge, which is where observed and simulation differ */}
          <Badge size="sm" tone="neutral">
            {INTENT_LABELS[layout.intent]}
          </Badge>
        </p>
      ) : null}
      {/* data-streaming: only a block that arrives while the run streams makes its short entrance (directive 15 §17);
          a stored answer, a turn switch or the end of the run never animates a finished block again */}
      <div className={styles.canvas} data-intent={layout.intent} data-streaming={streaming || undefined} style={style}>
        {REGIONS.filter((region) => layout.regions[region].length > 0).map((region) => (
          <div key={region} className={styles.region} data-region={region} style={{ gridArea: region }} role="group" aria-label={REGION_LABELS[region]}>
            {layout.regions[region].map(({ index, block }) => {
              const isSelected = index === selected
              return (
                <div key={index} className={styles.cell} data-selected={isSelected || undefined}>
                  <BlockInspectProvider value={{ selected: isSelected, toggle: () => onSelect(isSelected ? null : index) }}>
                    <BlockView block={block} />
                  </BlockInspectProvider>
                </div>
              )
            })}
          </div>
        ))}
      </div>
    </div>
  )
}
