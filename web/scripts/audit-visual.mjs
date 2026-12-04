// The visual audit for directive 15 §4 (anti-AI design) and §11 (one design system): every CSS module and inline
// style under web/src (the State Emblem intro excluded, tests excluded), read rule by rule, and each finding classed:
//   violation   prohibited by §4: a drop shadow, a glow, a blur, a decorative gradient, an icon background, a raw colour;
//   cleanup     harmless today but in the way of the system: a shadow token that renders none, a raw radius;
//   functional  looks like a prohibited pattern but carries meaning: an inset rule (tab underline, selection bar), a
//               hatch or dash pattern, a scroll-fade mask;
//   review      a judgement for the owner: pills, card-like containers, large figures, auto-fill tile grids, halos.
// The intro's own layers in index.css (selectors starting .intro or html.intro) are its dark theme, out of scope like
// web/src/intro (CLAUDE.md).
// Run from web/: `node scripts/audit-visual.mjs` writes ../docs/design/AUDIT-15.md; `--stdout` prints it instead.
// The output is sorted and carries no clock, so the same tree gives the same file.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const WEB = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const SRC = join(WEB, 'src')
const OUT = resolve(WEB, '../docs/design/AUDIT-15.md')

/** Who owns each folder in round F2: platform/v1's merge history and var/directives/f2-plan.md. Longest prefix wins. */
const OWNERS = [
  ['design-system/', 'landing'],
  ['components/', 'landing'],
  ['index.css', 'landing'],
  ['charts/', 'web'],
  ['pages/', 'landing'],
  ['app/', 'landing'],
  ['features/mezon/', 'landing'],
  ['features/mascot/', 'landing'],
  ['features/ticker/', 'landing'],
  ['features/method/', 'landing'],
  ['features/proof/', 'landing'],
  ['workspace/', 'simweb'],
  ['workspace/terminal/', 'web'], // the exchange terminal's layout (simweb, 2026-12-04)
  ['features/simulator/', 'simweb'],
  ['features/admin/', 'simweb'],
  ['features/monitoring/', 'web'],
  ['features/goods/', 'web'],
  ['features/terminal/', 'web'],
  ['features/heatmap/', 'web'],
  ['features/shared/', 'web'],
  ['features/shared/EvidencePanel', 'hypweb'],
  ['features/uzex/', 'hypweb'],
  ['features/hypotheses/', 'hypweb'],
  ['features/local/', 'atlas'],
  ['features/analyst/', 'analyst'],
  ['features/dna/', 'dna'],
  ['features/enterprises/', 'dna'],
  ['features/explanation/', 'dna'],
  ['features/cases/', 'surveillance'],
  ['features/sources/', 'data'],
  ['features/fiscal/', 'fiscal'],
  ['features/intl/', 'intl'],
]

function ownerOf(file) {
  let best = ['', 'unassigned']
  for (const entry of OWNERS) if (file.startsWith(entry[0]) && entry[0].length > best[0].length) best = entry
  return best[1]
}

function walk(dir, out = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) {
      if (entry.name !== 'node_modules' && relative(SRC, path) !== 'intro') walk(path, out)
    } else out.push(path)
  }
  return out
}

/** Comments replaced by spaces (line breaks kept), so line numbers stay true. */
const stripComments = (css) => css.replace(/\/\*[\s\S]*?\*\//g, (c) => c.replace(/[^\n]/g, ' '))

/** Style rules with their declarations and line numbers; at-rule wrappers (media, supports) are walked through. */
function parseCss(css) {
  const text = stripComments(css)
  const rules = []
  const stack = []
  let buf = ''
  let line = 1
  let bufLine = 1
  const flushDeclaration = () => {
    const decl = buf.trim()
    const top = stack[stack.length - 1]
    if (decl && top && !top.prelude.startsWith('@')) {
      const colon = decl.indexOf(':')
      if (colon > 0) top.decls.push({ prop: decl.slice(0, colon).trim().toLowerCase(), value: decl.slice(colon + 1).trim(), line: bufLine })
    }
    buf = ''
  }
  for (const ch of text) {
    if (ch === '{') {
      stack.push({ prelude: buf.trim().replace(/\s+/g, ' '), line: bufLine, decls: [] })
      buf = ''
    } else if (ch === ';') {
      flushDeclaration()
    } else if (ch === '}') {
      flushDeclaration()
      const rule = stack.pop()
      if (rule && !rule.prelude.startsWith('@')) rules.push(rule)
    } else {
      if (!buf.trim() && ch.trim()) bufLine = line
      buf += ch
    }
    if (ch === '\n') line += 1
  }
  return rules
}

const findings = []
const radiusUse = new Map()

function add(file, line, severity, rule, selector, detail) {
  findings.push({ file, line, severity, rule, selector, detail, owner: ownerOf(file) })
}

const isNone = (v) => /^(none|0|initial|unset)$/i.test(v.trim())
const RAW_COLOUR = /#[0-9a-f]{3,8}\b|\brgba?\(|\bhsla?\(/i

/** The value with every function call removed (balanced parentheses); a calc() stands for one non-zero length. */
function withoutFunctions(value) {
  let out = ''
  let i = 0
  while (i < value.length) {
    const m = /^[a-z-]+\(/i.exec(value.slice(i))
    if (m) {
      let depth = 0
      let j = i + m[0].length - 1
      for (; j < value.length; j++) {
        if (value[j] === '(') depth += 1
        if (value[j] === ')' && --depth === 0) break
      }
      out += m[0].startsWith('calc') ? ' 1px ' : ' '
      i = j + 1
    } else out += value[i++]
  }
  return out
}

function shadowParts(value) {
  // Split on commas outside parentheses.
  const parts = []
  let depth = 0
  let cur = ''
  for (const ch of value) {
    if (ch === '(') depth += 1
    if (ch === ')') depth -= 1
    if (ch === ',' && depth === 0) {
      parts.push(cur.trim())
      cur = ''
    } else cur += ch
  }
  if (cur.trim()) parts.push(cur.trim())
  return parts
}

function auditCss(file, css) {
  const tokensFile = file === 'design-system/tokens.css'
  for (const rule of parseCss(css)) {
    const sel = rule.prelude
    if (/^(html)?\.intro/.test(sel)) continue
    const props = new Map(rule.decls.map((d) => [d.prop, d]))
    for (const d of rule.decls) {
      const { prop, value, line } = d
      if (prop.startsWith('--')) {
        if (/gradient\(/.test(value)) add(file, line, 'violation', 'gradient token', sel, `${prop}: ${value}`)
        continue
      }
      if (prop === 'box-shadow' && !isNone(value)) {
        if (/^var\(--tz-shadow-/.test(value)) add(file, line, 'cleanup', 'shadow token (renders none)', sel, value)
        else {
          for (const part of shadowParts(value)) {
            const lengths = withoutFunctions(part).match(/-?\d*\.?\d+(px|rem|em)?/g) ?? []
            if (/\binset\b/.test(part)) add(file, line, 'functional', 'inset rule', sel, part)
            else if (lengths.length >= 3 && parseFloat(lengths[2]) > 0) add(file, line, 'violation', 'drop shadow', sel, part)
            else add(file, line, 'review', 'halo ring', sel, part)
          }
        }
      }
      if (prop === 'text-shadow' && !isNone(value)) add(file, line, 'violation', 'text shadow', sel, value)
      if (/drop-shadow\(/.test(value)) add(file, line, 'violation', 'drop shadow', sel, value)
      if (prop === 'backdrop-filter' || prop === '-webkit-backdrop-filter') add(file, line, 'violation', 'backdrop blur', sel, value)
      if (prop === 'filter' && /blur\(/.test(value)) add(file, line, 'violation', 'blur', sel, value)
      if (/gradient\(/.test(value)) {
        if (/^mask/.test(prop) || /^-webkit-mask/.test(prop)) add(file, line, 'functional', 'fade mask', sel, value)
        else if (/repeating-(linear|radial)-gradient\(/.test(value)) add(file, line, 'functional', 'pattern', sel, value)
        else if (/radial-gradient\(/.test(value)) add(file, line, 'violation', 'glow (radial gradient)', sel, value)
        else add(file, line, 'review', 'gradient', sel, value)
      }
      if (!tokensFile && RAW_COLOUR.test(value) && !/^(content|font|grid|transition|animation)/.test(prop)) add(file, line, 'violation', 'raw colour', sel, `${prop}: ${value}`)
      if (prop === 'border-radius' || /^border-.*-radius$/.test(prop)) {
        for (const token of value.match(/--tz-radius-[a-z0-9-]+/g) ?? []) radiusUse.set(token, (radiusUse.get(token) ?? 0) + 1)
        if (/999|9999|--tz-radius-(pill|round)/.test(value)) add(file, line, 'review', 'pill', sel, value)
        else if (/\d+px/.test(value) && !/^0(px)?$/.test(value.trim())) add(file, line, 'cleanup', 'raw radius', sel, value)
      }
      if (prop === 'grid-template-columns' && /repeat\(\s*auto-(fill|fit)/.test(value)) add(file, line, 'review', 'auto-fill tile grid', sel, value)
    }
    const bg = props.get('background') ?? props.get('background-color')
    const filled = bg && !/^(none|transparent|inherit|unset|initial)$/i.test(bg.value) && !/gradient/.test(bg.value)
    if (/icon/i.test(sel) && filled && !/::?(before|after)/.test(sel)) add(file, bg.line, 'violation', 'icon background', sel, `${bg.prop}: ${bg.value}`)
    const radius = props.get('border-radius')
    const rounded = radius && !/^(0|0px|var\(--tz-radius-none\))$/.test(radius.value.trim())
    const border = props.get('border')
    const bordered = border !== undefined && !isNone(border.value)
    if (filled && bordered && rounded && !/icon/i.test(sel)) add(file, rule.line, 'review', 'card-like container', sel, `${bg.value} · ${border.value} · ${radius.value}`)
    const font = props.get('font') ?? props.get('font-size')
    if (font && /kpi|stat|metric|figure|value|number|amount/i.test(sel)) {
      const big = /--tz-type-(display|h1|kpi|hero|figure-lg|numeric-xl)/.test(font.value) || (parseFloat((font.value.match(/(\d+(\.\d+)?)px/) ?? [])[1]) >= 28) || (parseFloat((font.value.match(/(\d+(\.\d+)?)rem/) ?? [])[1]) >= 1.75)
      if (big) add(file, font.line, 'review', 'large figure', sel, font.value)
    }
  }
}

function auditInline(file, source) {
  source.split('\n').forEach((text, i) => {
    if (/boxShadow\s*:/.test(text) && !/boxShadow\s*:\s*['"]none['"]/.test(text)) add(file, i + 1, 'violation', 'inline shadow', '(inline style)', text.trim())
    if (/backdropFilter\s*:/.test(text)) add(file, i + 1, 'violation', 'inline backdrop blur', '(inline style)', text.trim())
    if (/(linear|radial|conic)-gradient\(/.test(text) && /style|background/i.test(text)) add(file, i + 1, 'review', 'inline gradient', '(inline style)', text.trim())
  })
}

for (const path of walk(SRC)) {
  const file = relative(SRC, path).split('\\').join('/')
  if (/\.test\.|__tests__|\/lab\//.test(file)) continue
  if (file.endsWith('.css')) auditCss(file, readFileSync(path, 'utf8'))
  else if (/\.(tsx|ts)$/.test(file)) auditInline(file, readFileSync(path, 'utf8'))
}

// --- Report ------------------------------------------------------------------------------------------------------

const SEVERITIES = ['violation', 'cleanup', 'review', 'functional']
const order = (a, b) => a.owner.localeCompare(b.owner) || a.file.localeCompare(b.file) || a.line - b.line || a.rule.localeCompare(b.rule)
findings.sort(order)
const esc = (s) => s.replace(/\|/g, '\\|').replace(/\s+/g, ' ').slice(0, 110)
const count = (pred) => findings.filter(pred).length
const rules = [...new Set(findings.map((f) => f.rule))].sort()
const owners = [...new Set(findings.map((f) => f.owner))].sort()

const lines = []
lines.push('# Visual audit: directive 15 §4 and §11')
lines.push('')
lines.push('Generated by `web/scripts/audit-visual.mjs` (run it from `web/`; do not edit this file by hand). It reads every CSS')
lines.push('module and inline style under `web/src`, leaving out the State Emblem intro, tests and the development labs.')
lines.push('')
lines.push('Each finding is classed by the script:')
lines.push('- **violation**: prohibited by §4, or a raw colour outside the tokens;')
lines.push('- **cleanup**: harmless today but in the way of one system;')
lines.push('- **review**: a judgement for the owner, such as pills, card-like containers, large figures or tile grids;')
lines.push('- **functional**: looks like a prohibited pattern but carries meaning, such as an inset rule, a hatch or a fade mask.')
lines.push('')
lines.push('Owners follow platform/v1\'s merge history and `var/directives/f2-plan.md`.')
lines.push('')
lines.push('## Summary')
lines.push('')
lines.push(`| Rule | ${SEVERITIES.join(' | ')} |`)
lines.push(`|---|${SEVERITIES.map(() => '---:').join('|')}|`)
for (const rule of rules) lines.push(`| ${rule} | ${SEVERITIES.map((s) => count((f) => f.rule === rule && f.severity === s) || '').join(' | ')} |`)
lines.push(`| **all** | ${SEVERITIES.map((s) => `**${count((f) => f.severity === s)}**`).join(' | ')} |`)
lines.push('')
lines.push('| Owner | ' + SEVERITIES.join(' | ') + ' |')
lines.push(`|---|${SEVERITIES.map(() => '---:').join('|')}|`)
for (const owner of owners) lines.push(`| ${owner} | ${SEVERITIES.map((s) => count((f) => f.owner === owner && f.severity === s) || '').join(' | ')} |`)
lines.push('')
lines.push('## Corner tokens in use (§11 shape hierarchy)')
lines.push('')
lines.push('| Token | Uses |')
lines.push('|---|---:|')
for (const [token, uses] of [...radiusUse].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))) lines.push(`| \`${token}\` | ${uses} |`)
for (const owner of owners) {
  lines.push('')
  lines.push(`## ${owner}`)
  for (const severity of SEVERITIES) {
    const mine = findings.filter((f) => f.owner === owner && f.severity === severity)
    if (!mine.length) continue
    lines.push('')
    lines.push(`### ${severity} (${mine.length})`)
    lines.push('')
    lines.push('| Where | Rule | Selector | Value |')
    lines.push('|---|---|---|---|')
    for (const f of mine) lines.push(`| \`${f.file}:${f.line}\` | ${f.rule} | \`${esc(f.selector)}\` | \`${esc(f.detail)}\` |`)
  }
}
const report = lines.join('\n') + '\n'
if (process.argv.includes('--stdout')) process.stdout.write(report)
else {
  writeFileSync(OUT, report)
  console.log(`AUDIT-15.md: ${findings.length} findings (${SEVERITIES.map((s) => `${s} ${count((f) => f.severity === s)}`).join(', ')})`)
}
