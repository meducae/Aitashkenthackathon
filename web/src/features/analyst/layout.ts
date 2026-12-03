/**
 * The research canvas layout, derived deterministically from a turn's validated blocks and the kinds of the results
 * they cite. The model never chooses a layout: it emits blocks.v1 blocks, the server validates them, and this function
 * places each block in a region by its type. The analytical intent (price, regional, investigation, simulation,
 * identity, availability) comes from the kind of the result behind the dominant panel, so a stored turn lays out the
 * same way as the live run that produced it. Blocks keep their stream order inside a region, so a block revealed while
 * the run streams never moves an earlier one.
 */
import type { Block, BlockType } from './model'

export type Intent = 'price' | 'regional' | 'investigation' | 'simulation' | 'identity' | 'availability' | 'general'

export type Region =
  | 'headline' // the first summary: the answer in one statement
  | 'metrics' // key metrics as a strip
  | 'dominant' // the main chart (or table when there is no chart)
  | 'supporting' // further charts and tables beside or under the dominant panel
  | 'findings' // findings and narrative
  | 'context' // economic context and alternative explanations
  | 'caveats' // limitations, the most severe first
  | 'sources' // evidence and methodology
  | 'next' // follow-up questions

export interface Placed {
  index: number // position in the turn's block list: the stable key and the inspector's selection
  block: Block
}

export interface CanvasLayout {
  intent: Intent
  regions: Record<Region, Placed[]>
  /** The result the dominant panel draws, whose kind decides the intent; null without a panel. */
  leadResultId: string | null
}

/** How the canvas names its intent (Uzbek Latin). */
export const INTENT_LABELS: Record<Intent, string> = {
  price: 'Narx harakati',
  regional: 'Hududiy tahlil',
  investigation: 'Tekshiruv: muqobil izohlar',
  simulation: 'Simulyatsiya: hisoblangan stsenariy',
  identity: 'Mahsulot identifikatsiyasi',
  availability: 'Mavjudlik',
  general: 'Umumiy javob',
}

export const REGIONS: readonly Region[] = [
  'headline',
  'metrics',
  'dominant',
  'supporting',
  'findings',
  'context',
  'caveats',
  'sources',
  'next',
]

// Result kinds are "<domain>.<what>" (results.py, tools.py); the domain decides the intent.
const KIND_INTENT: readonly [prefix: string, intent: Intent][] = [
  // identity and availability are mapped when their tools exist (directive 09 §6 services)
  ['simulation.', 'simulation'],
  ['hypotheses.', 'investigation'],
  ['screening.', 'investigation'],
  ['surveillance.signals', 'investigation'],
  ['local_markets.', 'regional'], // explanation.local_markets: districts, district comparison, district observations
  ['observations.', 'price'],
  ['surveillance.', 'price'],
  ['explanation.', 'price'],
  ['market_dna.', 'price'],
]

export function intentOfKind(kind: string | null | undefined): Intent | null {
  if (!kind) return null
  for (const [prefix, intent] of KIND_INTENT) if (kind.startsWith(prefix)) return intent
  return null
}

const SEVERITY_ORDER: Record<string, number> = { blocking: 0, material: 1, info: 2 }

function regionOf(type: BlockType): Region {
  switch (type) {
    case 'summary':
      return 'headline'
    case 'key_metric':
      return 'metrics'
    case 'chart':
    case 'data_table':
      return 'supporting' // the dominant one is promoted below
    case 'finding':
    case 'narrative':
      return 'findings'
    case 'economic_context':
    case 'alternative_explanation':
      return 'context'
    case 'limitation':
      return 'caveats'
    case 'evidence':
    case 'methodology':
      return 'sources'
    case 'follow_up':
      return 'next'
  }
}

/** The result a panel draws: a chart's query result or a table's result. */
export function panelResultId(block: Block): string | null {
  if (block.type === 'chart') return block.chart.query_result_id
  if (block.type === 'data_table') return block.result_id
  return null
}

export interface LayoutOptions {
  /** The run is still streaming: limitations keep their arrival order, so a shown block never shifts down. */
  streaming?: boolean
}

/**
 * Places every block in a region by its type and takes the intent from the kind of the dominant panel's result. The
 * dominant panel is fixed by stream order and a stored result never changes, so the intent of a turn changes at most
 * once: from general while that kind is unknown to its own intent when it is known.
 */
export function canvasLayout(
  blocks: readonly Block[],
  kindOf: (resultId: string) => string | null | undefined = () => null,
  options: LayoutOptions = {},
): CanvasLayout {
  const regions = Object.fromEntries(REGIONS.map((r) => [r, [] as Placed[]])) as Record<Region, Placed[]>
  blocks.forEach((block, index) => {
    if (!block.type) return
    let region = regionOf(block.type)
    if (region === 'headline' && regions.headline.length > 0) region = 'findings' // one headline; later summaries read as findings
    regions[region].push({ index, block })
  })

  // The dominant panel is the first chart or table in stream order, so a panel revealed later never displaces it.
  const panels = regions.supporting
  const lead = panels[0]
  if (lead) {
    regions.dominant = [lead]
    regions.supporting = panels.filter((p) => p !== lead)
  }
  // A finished answer shows its most severe limitation first.
  if (!options.streaming) {
    const severity = (p: Placed) => SEVERITY_ORDER[p.block.type === 'limitation' ? (p.block.severity ?? 'info') : 'info'] ?? 2
    regions.caveats.sort((a, b) => severity(a) - severity(b) || a.index - b.index)
  }

  // Only the dominant panel decides: a later panel never re-lays out what is already shown.
  const leadId = lead ? panelResultId(lead.block) : null
  const intent = intentOfKind(leadId ? kindOf(leadId) : null) ?? 'general'
  return { intent, regions, leadResultId: leadId }
}

// ------------------------------------------------------------------------------------------- composition per intent

/** One canvas row: a wide left column (2fr) and a narrow right one (1fr); the same region twice spans both. */
type Row = readonly [Region, Region]

/**
 * The composition of each intent (directive 08, 09 §14): which region dominates and what sits beside it. Every region
 * appears in every composition exactly once, so no block is ever dropped; an empty region takes no space.
 */
export const COMPOSITION: Record<Intent, readonly Row[]> = {
  // the statement beside its key figures, then the dominant chart with its table or benchmark beside it
  price: [
    ['headline', 'metrics'],
    ['dominant', 'supporting'],
    ['findings', 'context'],
    ['caveats', 'caveats'],
    ['sources', 'next'],
  ],
  // the map (or regional panel) across the canvas, the regional table and findings under it
  regional: [
    ['headline', 'headline'],
    ['dominant', 'dominant'],
    ['supporting', 'findings'],
    ['metrics', 'metrics'],
    ['context', 'caveats'],
    ['sources', 'next'],
  ],
  // competing explanations lead, the evidence chart beside the findings
  investigation: [
    ['headline', 'headline'],
    ['context', 'findings'],
    ['dominant', 'supporting'],
    ['metrics', 'metrics'],
    ['caveats', 'caveats'],
    ['sources', 'next'],
  ],
  // baseline against scenario across the canvas, results beside their uncertainty
  simulation: [
    ['headline', 'headline'],
    ['dominant', 'dominant'],
    ['metrics', 'caveats'],
    ['supporting', 'findings'],
    ['context', 'context'],
    ['sources', 'next'],
  ],
  // matched products beside their normalization evidence
  identity: [
    ['headline', 'headline'],
    ['dominant', 'sources'],
    ['findings', 'caveats'],
    ['metrics', 'metrics'],
    ['supporting', 'context'],
    ['next', 'next'],
  ],
  // the availability timeline across, the price relationship beside the findings
  availability: [
    ['headline', 'headline'],
    ['dominant', 'dominant'],
    ['supporting', 'findings'],
    ['metrics', 'metrics'],
    ['context', 'caveats'],
    ['sources', 'next'],
  ],
  // no analytical panel: the findings carry the answer
  general: [
    ['headline', 'headline'],
    ['findings', 'findings'],
    ['metrics', 'metrics'],
    ['dominant', 'supporting'],
    ['context', 'context'],
    ['caveats', 'caveats'],
    ['sources', 'next'],
  ],
}

export interface GridAreas {
  wide: string // grid-template-areas for two columns
  narrow: string // grid-template-areas for one column, in reading order
}

export function gridAreas(layout: CanvasLayout): GridAreas {
  const present = (r: Region) => layout.regions[r].length > 0
  const wide: string[] = []
  const order: Region[] = []
  for (const [left, right] of COMPOSITION[layout.intent]) {
    const cells = (left === right ? [left] : [left, right]).filter(present)
    order.push(...cells)
    if (cells.length === 2) wide.push(`"${left} ${right}"`)
    else if (cells.length === 1) wide.push(`"${cells[0]} ${cells[0]}"`) // alone in its row: it takes the full width
  }
  return { wide: wide.join(' '), narrow: order.map((r) => `"${r}"`).join(' ') }
}
