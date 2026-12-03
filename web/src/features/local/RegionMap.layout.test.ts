// @vitest-environment node
/**
 * The region map's table placement rule, read from the stylesheet: jsdom has no layout, so RegionMap.test.tsx checks the
 * host structure the rule needs and the browser pass checks the rendering. A narrow host panel (/monitoring, about
 * 430 px at 1440) once squeezed the map to 2 px beside a 26rem table, because the side layout followed the viewport only.
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const css = readFileSync(fileURLToPath(new URL('./Local.module.css', import.meta.url)), 'utf8')

describe('RegionMap layout rule', () => {
  it('puts the table beside the map only on a wide screen and when the map’s own container is at least 48rem wide', () => {
    // The host is a size container; the side grid is declared once, inside the container query, inside the media query.
    expect(css).toMatch(/\.regionHost \{\n {2}container-type: inline-size;/)
    expect(css.match(/\.regionMap\[data-layout='side'\]/g)).toHaveLength(1)
    expect(css).toContain("@media (min-width: 1280px) {\n  @container (min-width: 48rem) {\n    .regionMap[data-layout='side'] {\n      display: grid;")
  })
})
