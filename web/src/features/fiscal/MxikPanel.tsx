/**
 * MXIK codes mapped to Registry A/B goods (GET /fiscal/mxik), each with its evidence: the receipt link, line number and
 * printed name an analyst mapped it from. Unmapped codes stay in their receipts but never enter a product series. A
 * compact utility panel: collapsed, with its counts in the title.
 */
import { Badge, Disclosure, EmptyState, Link, Section, Table } from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import { useMxik } from './api'
import { officialReceiptUrl } from './model'
import { queryState } from './QueryState'
import styles from './FiscalPage.module.css'

export function MxikPanel() {
  const mxikQ = useMxik()
  const state = queryState(mxikQ, 'MXIK moslashtirish', 'fiscal.read')
  if (state) return state
  const data = mxikQ.data
  if (!data) return null
  const title = `MXIK → reyestr tovari: ${formatNumber(data.mappings.length)} bog‘lanish, ${formatNumber(data.unmapped_codes.length)} bog‘lanmagan kod`
  return (
    <section className={styles.utility} aria-label="MXIK moslashtirish">
      <Disclosure title={title} headingLevel={2}>
        <div className={styles.stack}>
          <p className={styles.muted}>
            Har bir bog‘lanish dalil bilan: tahlilchi haqiqiy chek satridagi MXIK kodini A yoki B reyestri tovariga
            bog‘lagan. Kod uzunligi va katalog prefikslari tasnif.soliq.uz bilan hali solishtirilmagan, shuning uchun
            katalogdan olingan bog‘lanish yo‘q.
          </p>
          <Section level={3} title="Bog‘lanishlar">
            {data.mappings.length === 0 ? (
              <EmptyState
                icon="compare"
                headingLevel={3}
                title="Hali bog‘lanish yo‘q"
                description="Chek kiritishda satrga reyestr tovarini tanlasangiz, shu satrning MXIK kodi dalil bilan bog‘lanadi."
              />
            ) : (
              <Table
                caption="MXIK bog‘lanishlari"
                hideCaption
                rows={data.mappings}
                getRowId={(m) => m.code}
                columns={[
                  { id: 'code', header: 'MXIK', isRowHeader: true, cell: (m) => <code>{m.code}</code> },
                  { id: 'good', header: 'Reyestr tovari', cell: (m) => `${m.product_label_uz} (${m.registries.join(', ')})` },
                  { id: 'match', header: 'Moslik', cell: (m) => (m.match === 'prefix' ? 'prefiks' : 'aniq') },
                  {
                    id: 'evidence',
                    header: 'Dalil',
                    cell: (m) => {
                      const url = officialReceiptUrl(m.evidence.receipt_url)
                      return (
                        <div className={styles.cellStack}>
                          {url ? <Link href={url}>{`chek, ${String(m.evidence.line_no ?? '?')}-satr`}</Link> : m.method}
                          {typeof m.evidence.printed_name === 'string' && <span className={styles.muted}>{m.evidence.printed_name}</span>}
                        </div>
                      )
                    },
                  },
                  { id: 'status', header: 'Holat', cell: (m) => <Badge size="sm" tone={m.status === 'confirmed' ? 'success' : 'neutral'}>{m.status}</Badge> },
                  { id: 'lines', header: 'Satrlar', numeric: true, cell: (m) => formatNumber(m.lines) },
                  { id: 'at', header: 'Sana', cell: (m) => formatDateTime(m.created_at) },
                ]}
              />
            )}
          </Section>
          <Section level={3} title="Reyestr tovarlari">
            <Table
              caption="Reyestr tovarlari bo‘yicha qamrov"
              hideCaption
              rows={data.goods}
              getRowId={(g) => g.product_id}
              columns={[
                { id: 'good', header: 'Tovar', isRowHeader: true, cell: (g) => g.label_uz },
                { id: 'reg', header: 'Reyestr', cell: (g) => g.registries.join(', ') },
                { id: 'codes', header: 'MXIK kodlari', numeric: true, cell: (g) => formatNumber(g.mapped_codes) },
                { id: 'lines', header: 'Chek satrlari', numeric: true, cell: (g) => formatNumber(g.lines) },
              ]}
            />
          </Section>
          {data.unmapped_codes.length > 0 && (
            <Section level={3} title="Bog‘lanmagan kodlar" description="Bu satrlar narx qatoriga kirmaydi.">
              <Table
                caption="Bog‘lanmagan MXIK kodlari"
                hideCaption
                rows={data.unmapped_codes}
                getRowId={(u) => String(u.code)}
                columns={[
                  { id: 'code', header: 'MXIK', isRowHeader: true, cell: (u) => <code>{String(u.code)}</code> },
                  { id: 'lines', header: 'Satrlar', numeric: true, cell: (u) => formatNumber(Number(u.lines)) },
                ]}
              />
            </Section>
          )}
        </div>
      </Disclosure>
    </section>
  )
}
