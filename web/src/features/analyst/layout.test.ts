/**
 * The canvas layout over the recorded real-stack run (real tools, validation and stored results) and over block lists
 * built from the contract types: regions by block type, the dominant panel, the intent from result kinds, and stable
 * placement while blocks stream in.
 */
import { describe, expect, it } from 'vitest'
import type { RunEvent, StoredResult } from '../../api/generated/contracts'
import recorded from './fixtures/real_stack.sse?raw'
import results from './fixtures/real_stack.results.json'
import { COMPOSITION, REGIONS, canvasLayout, gridAreas, intentOfKind, type Intent, type Region } from './layout'
import type { Block } from './model'
import { parseSse, toRunEvent } from './sse'

async function* whole(text: string): AsyncGenerator<string> {
  yield text
}

async function recordedBlocks(): Promise<Block[]> {
  const out: Block[] = []
  for await (const message of parseSse(whole(recorded))) {
    const event = toRunEvent(message) as RunEvent | null
    if (event?.type === 'block') out.push(event.block)
  }
  return out
}

const stored = results as unknown as Record<string, StoredResult>
const kindOf = (id: string) => stored[id]?.kind

function types(layout: ReturnType<typeof canvasLayout>, region: Region): string[] {
  return layout.regions[region].map((p) => p.block.type ?? '')
}

const table = (id: string): Block => ({ type: 'data_table', title: 'Jadval', result_id: id, columns: ['x'] })
const limitation = (severity: 'info' | 'material' | 'blocking', text: string): Block => ({ type: 'limitation', text, severity })

describe('canvasLayout', () => {
  it('places the recorded run by block type, with the series chart dominant and a price intent', async () => {
    const layout = canvasLayout(await recordedBlocks(), kindOf)
    expect(layout.intent).toBe('price') // the chart cites an observations.series result
    expect(types(layout, 'headline')).toEqual(['summary'])
    expect(types(layout, 'metrics')).toEqual(['key_metric'])
    expect(types(layout, 'dominant')).toEqual(['chart'])
    expect(types(layout, 'supporting')).toEqual([])
    expect(types(layout, 'findings')).toEqual(['finding'])
    expect(types(layout, 'caveats')).toEqual(['limitation'])
    expect(types(layout, 'sources')).toEqual(['methodology', 'evidence'])
    expect(types(layout, 'next')).toEqual(['follow_up'])
    const placed = REGIONS.flatMap((r) => layout.regions[r].map((p) => p.index)).sort((a, b) => a - b)
    expect(placed).toEqual([0, 1, 2, 3, 4, 5, 6, 7]) // every block exactly once
  })

  it('never moves a block that was already placed while the run streams', async () => {
    const blocks = await recordedBlocks()
    const full = canvasLayout(blocks, kindOf)
    const regionOf = (layout: ReturnType<typeof canvasLayout>) =>
      new Map(REGIONS.flatMap((r) => layout.regions[r].map((p) => [p.index, r] as const)))
    const final = regionOf(full)
    for (let n = 1; n <= blocks.length; n++) {
      for (const [index, region] of regionOf(canvasLayout(blocks.slice(0, n), kindOf))) expect(final.get(index)).toBe(region)
    }
    const panels = [table('a'), table('b')]
    expect(canvasLayout(panels.slice(0, 1)).regions.dominant[0].index).toBe(0)
    expect(canvasLayout(panels).regions.dominant[0].index).toBe(0) // the second panel joins the supporting region
  })

  it('takes the intent from the dominant result only, else general', () => {
    const kinds: Record<string, string> = { s: 'simulation.compare', g: 'screening.sync_events', o: 'observations.series' }
    const of = (id: string) => kinds[id]
    expect(canvasLayout([table('s'), table('o')], of).intent).toBe('simulation')
    // an unknown dominant kind is a general answer, however many later panels have a known kind
    expect(canvasLayout([table('x'), table('g'), table('o'), table('g')], of).intent).toBe('general')
    expect(canvasLayout([table('x')], of).intent).toBe('general')
    expect(canvasLayout([{ type: 'summary', text: 'Natija' }]).intent).toBe('general')
    expect(canvasLayout([{ type: 'summary', text: 'Natija' }, table('s'), table('o')], of).leadResultId).toBe('s')
  })

  it('changes a streaming turn’s intent at most once, when the dominant kind becomes known', () => {
    const blocks: Block[] = [{ type: 'summary', text: 'Natija' }, table('o'), table('g'), table('s')]
    const known = new Map<string, string>()
    const seen: string[] = []
    // kinds arrive in any order while the blocks stream: here the later panels' kinds before the dominant one's
    for (const [n, arrives] of [[1, null], [2, 'g'], [3, 's'], [4, 'o'], [4, null]] as const) {
      if (arrives) known.set(arrives, arrives === 'o' ? 'observations.series' : arrives === 'g' ? 'screening.sync_events' : 'simulation.compare')
      const intent = canvasLayout(blocks.slice(0, n), (id) => known.get(id), { streaming: true }).intent
      if (seen[seen.length - 1] !== intent) seen.push(intent)
    }
    expect(seen).toEqual(['general', 'price'])
  })

  it('keeps one headline and orders limitations by severity, stream order within a severity', () => {
    const layout = canvasLayout([
      { type: 'summary', text: 'Birinchi' },
      limitation('info', 'a'),
      { type: 'summary', text: 'Ikkinchi' },
      limitation('blocking', 'b'),
      limitation('material', 'c'),
      limitation('blocking', 'd'),
    ])
    expect(layout.regions.headline.map((p) => p.index)).toEqual([0])
    expect(layout.regions.findings.map((p) => p.index)).toEqual([2])
    expect(layout.regions.caveats.map((p) => p.index)).toEqual([3, 5, 4, 1])
  })

  it('keeps limitations in arrival order while the run streams', () => {
    const blocks = [limitation('info', 'a'), limitation('blocking', 'b')]
    expect(canvasLayout(blocks, undefined, { streaming: true }).regions.caveats.map((p) => p.index)).toEqual([0, 1])
    expect(canvasLayout(blocks).regions.caveats.map((p) => p.index)).toEqual([1, 0])
  })
})

describe('intentOfKind', () => {
  it('maps result domains to intents and leaves unknown kinds open', () => {
    expect(intentOfKind('surveillance.signals')).toBe('investigation')
    expect(intentOfKind('surveillance.episodes')).toBe('price')
    // the kinds the district services return (explanation/local_markets.py KIND_*)
    for (const kind of ['local_markets.districts', 'local_markets.district_comparison', 'local_markets.district_observations'])
      expect(intentOfKind(kind)).toBe('regional')
    expect(intentOfKind('simulation.consumer_impact')).toBe('simulation')
    expect(intentOfKind('analyst.dataset_catalog')).toBeNull()
    expect(intentOfKind(undefined)).toBeNull()
  })
})

describe('gridAreas', () => {
  it('has every region exactly once in every composition', () => {
    for (const intent of Object.keys(COMPOSITION) as Intent[]) {
      const cells = COMPOSITION[intent].flatMap(([l, r]) => (l === r ? [l] : [l, r]))
      expect([...cells].sort()).toEqual([...REGIONS].sort())
    }
  })

  it('lays out the recorded price answer chart-first, with no row for an empty region', async () => {
    const areas = gridAreas(canvasLayout(await recordedBlocks(), kindOf))
    expect(areas.wide).toBe(
      '"headline metrics" "dominant dominant" "findings findings" "caveats caveats" "sources next"',
    )
    expect(areas.narrow).toBe('"headline" "metrics" "dominant" "findings" "caveats" "sources" "next"')
  })

  it('puts the competing explanations first in an investigation and the scenario across a simulation', () => {
    const kinds: Record<string, string> = { g: 'screening.sync_events', s: 'simulation.compare' }
    const context: Block = { type: 'alternative_explanation', factor: 'kurs', status: 'unresolved', text: 'Tekshirilmagan' }
    const finding: Block = { type: 'finding', title: 'T', text: 'Matn', epistemic_status: 'observed_fact', refs: [{ result_id: 'g' }] }
    const investigation = gridAreas(canvasLayout([table('g'), context, finding], (id) => kinds[id]))
    expect(investigation.wide).toBe('"context findings" "dominant dominant"')
    const simulation = gridAreas(canvasLayout([table('s'), limitation('material', 'Noaniqlik')], (id) => kinds[id]))
    expect(simulation.wide).toBe('"dominant dominant" "caveats caveats"')
    expect(simulation.narrow).toBe('"dominant" "caveats"')
  })
})
