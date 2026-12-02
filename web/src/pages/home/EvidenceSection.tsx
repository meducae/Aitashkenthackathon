import { useEffect, useRef, useState } from 'react'
import { Icon } from '../../design-system/icons/Icon'
import { landing } from '../../content'
import { formatDate, formatDateTime, formatNumber } from '../../lib/format'
import { RevealLines } from './motion'
import {
  EVIDENCE_HASH,
  evidencePackUrl,
  formatSpan,
  hostOf,
  subjectOf,
  useEvidence,
  type PublicEvidence,
  type PublicHighlight,
} from './publicData'

type Shown = PublicHighlight & { number_id: string; shown: string }

const ROLE: Record<PublicEvidence['rows'][number]['role'], string> = {
  start: 'Boshlang‘ich',
  end: 'Oxirgi',
  value: 'Qiymat',
  context: 'Oraliq (formulaga kirmaydi)',
}

/** The number named by the page hash (#isbot:<number_id>), when it is one of the shown numbers. */
function fromHash(ids: readonly string[]): string | null {
  const hash = window.location.hash
  if (!hash.startsWith(EVIDENCE_HASH)) return null
  const id = decodeURIComponent(hash.slice(EVIDENCE_HASH.length))
  return ids.includes(id) ? id : null
}

/**
 * The proof of every number the landing shows (directive 05 item 7): pick a number and see where it comes from, the
 * exact source rows with their line numbers, the source files with their sha256, the formula and method version, its
 * limitations, the evidence pack to download and the server command that recomputes it from the stored raw files.
 * The hero and the ticker link here with #isbot:<number_id>.
 */
export function EvidenceSection({ items }: { items: Shown[] }) {
  const ids = items.map((i) => i.number_id)
  const [selected, setSelected] = useState<string | null>(() => fromHash(ids) ?? ids[0] ?? null)
  const sectionRef = useRef<HTMLElement>(null)
  const idsKey = ids.join(' ')

  useEffect(() => {
    const known = idsKey.split(' ')
    const open = () => {
      const id = fromHash(known)
      if (!id) return
      setSelected(id)
      sectionRef.current?.scrollIntoView?.({ block: 'start' })
    }
    open()
    window.addEventListener('hashchange', open)
    return () => window.removeEventListener('hashchange', open)
  }, [idsKey])

  const current = selected && ids.includes(selected) ? selected : (ids[0] ?? null)
  const evidence = useEvidence(current)
  if (items.length === 0 || current === null) return null

  return (
    <section ref={sectionRef} id="isbot" className="lp-section lp-proof" aria-labelledby="proof-title">
      <header className="lp-section__head">
        <p className="eyebrow">{landing.proof.eyebrow}</p>
        <RevealLines id="proof-title" className="lp-h2" lines={[landing.proof.title]} />
        <p className="lp-lede">{landing.proof.lede}</p>
      </header>

      <div className="lp-proof__picker" role="group" aria-label="Ko‘rsatkich">
        {items.map((item) => (
          <button
            key={item.number_id}
            type="button"
            className="lp-proof__pick"
            aria-pressed={item.number_id === current}
            onClick={() => setSelected(item.number_id)}
          >
            <span>{item.kind === 'exchange_quote' ? item.title_uz : subjectOf(item)}</span>
            <span className="lp-num">{item.shown}</span>
          </button>
        ))}
      </div>

      {evidence.data ? (
        <EvidenceView ev={evidence.data} />
      ) : evidence.isError ? (
        <p className="lp-proof__status" role="status">
          Isbotni yuklab bo‘lmadi. Birozdan keyin qayta urinib ko‘ring.
        </p>
      ) : (
        <p className="lp-proof__status" role="status">
          Isbot yuklanmoqda…
        </p>
      )}
    </section>
  )
}

function EvidenceView({ ev }: { ev: PublicEvidence }) {
  const fileNo = new Map(ev.sources.map((s, i) => [s.file_sha256, i + 1]))
  const span = ev.window_start && ev.window_end ? formatSpan(ev.window_start, ev.window_end) : formatDate(ev.as_of)
  return (
    <article className="lp-proof__card" aria-labelledby="proof-number">
      <div className="lp-proof__top">
        <div>
          <h3 id="proof-number" className="lp-proof__title">
            {ev.title_uz}
          </h3>
          <p className="lp-proof__value">
            <span className="lp-num">{ev.shown}</span>
          </p>
        </div>
        <p className="lp-meta">
          {ev.stale ? (
            <span className="lp-chip lp-chip--stale">
              <Icon name="history" size={12} />
              Eskirgan · holati: {formatDate(ev.as_of)}
            </span>
          ) : (
            <span className="lp-chip lp-chip--observed">
              <Icon name="check-circle" size={12} />
              Joriy · holati: {formatDate(ev.as_of)}
            </span>
          )}
          <span>Snapshot {ev.snapshot_id}</span>
        </p>
      </div>

      <dl className="lp-proof__method">
        <div>
          <dt>Formula</dt>
          <dd>{ev.formula}</dd>
        </div>
        <div>
          <dt>Aniq qiymat</dt>
          <dd>
            <span className="lp-num">{ev.value}</span> · {ev.precision} kasr xonasigacha yaxlitlanib: {ev.shown}
          </dd>
        </div>
        <div>
          <dt>Davr</dt>
          <dd>{span}</dd>
        </div>
        <div>
          <dt>Metod</dt>
          <dd>
            {ev.method_id}, versiya {ev.method_version}
          </dd>
        </div>
      </dl>

      <h4 className="lp-proof__h">Hisobga kirgan qatorlar</h4>
      <div className="lp-proof__scroll">
        <table className="lp-proof__table">
          <thead>
            <tr>
              <th scope="col">Rol</th>
              <th scope="col">Sana</th>
              <th scope="col">Nomi</th>
              <th scope="col" className="lp-num-col">
                Qiymat
              </th>
              <th scope="col">Fayl</th>
              <th scope="col" className="lp-num-col">
                Qator
              </th>
            </tr>
          </thead>
          <tbody>
            {ev.rows.map((r) => (
              <tr key={r.observation_id} data-role={r.role}>
                <td>{ROLE[r.role]}</td>
                <td>{formatDate(r.obs_date)}</td>
                <td>{r.label}</td>
                <td className="lp-num-col lp-num">
                  {r.value}
                  {r.unit ? ` ${r.unit}` : ''}
                </td>
                <td>
                  {r.url ? (
                    <a href={r.url} target="_blank" rel="noreferrer noopener">
                      {fileNo.get(r.file_sha256) ? `${fileNo.get(r.file_sha256)}-fayl` : hostOf(r.url)}
                    </a>
                  ) : fileNo.get(r.file_sha256) ? (
                    `${fileNo.get(r.file_sha256)}-fayl`
                  ) : (
                    '–'
                  )}
                </td>
                <td className="lp-num-col lp-num">{r.line > 0 ? r.line : '–'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="lp-proof__hint">
        Qator: CSV faylda faylning o‘z qatori (sarlavha = 1); HTML sahifa jadvalida sarlavhadan keyingi qator tartibi
        (birinchi ma’lumot qatori = 1).
      </p>

      <h4 className="lp-proof__h">Manba fayllari</h4>
      <ol className="lp-proof__files">
        {ev.sources.map((s, i) => (
          <li key={s.file_sha256 || `${s.file_name}-${i}`}>
            <p>
              <strong>{i + 1}-fayl</strong> · {s.file_name}
              {s.bytes != null ? ` · ${formatNumber(s.bytes)} bayt` : ''}
              {s.retrieved_at ? ` · olingan: ${formatDateTime(s.retrieved_at)}` : ''}
            </p>
            {s.url && (
              <p>
                <a href={s.url} target="_blank" rel="noreferrer noopener" className="lp-proof__url">
                  {s.url}
                </a>
              </p>
            )}
            <p>
              sha256 <code className="lp-proof__hash">{s.file_sha256 || '–'}</code>
            </p>
          </li>
        ))}
      </ol>

      {ev.limitations.length > 0 && (
        <>
          <h4 className="lp-proof__h">Cheklovlar</h4>
          <ul className="lp-proof__limits">
            {ev.limitations.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </>
      )}

      <div className="lp-proof__actions">
        <a className="button button--primary" href={evidencePackUrl(ev.number_id)} download>
          <Icon name="download" size={16} />
          Isbot to‘plamini yuklab olish (zip)
        </a>
        <p className="lp-proof__hint">
          To‘plamda: qatorlar (rows.csv), manba fayllari va sha256 (sources.csv), metod (method.json). Serverda saqlangan
          xom fayllardan qayta hisoblash: <code>{ev.verify_command}</code>
        </p>
      </div>
    </article>
  )
}
