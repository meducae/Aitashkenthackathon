/**
 * Public receipt check: an analyst transcribes a receipt they hold. The QR link is parsed on the server (never opened
 * there); the analyst opens the official page in their own browser, enters the lines, confirms each one and attests
 * the entry. Nothing is proposed or filled in from a guess: identity and time come from the link, everything else is
 * typed from the page.
 */
import { useRef, useState } from 'react'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  Badge,
  Button,
  Checkbox,
  DescriptionList,
  IconButton,
  Link,
  Notice,
  PermissionDenied,
  Section,
  Select,
  TextField,
} from '../../design-system/components'
import { formatDateTime } from '../../lib/format'
import { useMxik, useParseLink, useSubmitReceipt, type ReceiptCheckOut, type ReceiptLinkOut } from './api'
import {
  SELLER_KINDS,
  UNITS,
  checkDraft,
  emptyDraft,
  emptyLine,
  linesTotal,
  officialReceiptUrl,
  stateLook,
  toRequest,
  type Draft,
  type DraftLine,
} from './model'
import styles from './FiscalPage.module.css'

const NO_GOOD = 'none'

interface LineEditorProps {
  line: DraftLine
  index: number
  goods: { id: string; label: string }[]
  onChange: (patch: Partial<DraftLine>) => void
  onRemove: (() => void) | null
}

function LineEditor({ line, index, goods, onChange, onRemove }: LineEditorProps) {
  const n = index + 1
  return (
    <fieldset className={styles.line}>
      <legend className={styles.lineLegend}>{`${n}-satr`}</legend>
      <div className={styles.lineGrid}>
        <TextField
          label="Mahsulot nomi (chekdagidek)"
          value={line.product_name}
          onChange={(product_name) => onChange({ product_name, confirmed: false })}
          className={styles.wide}
        />
        <TextField
          label="MXIK kodi"
          description="Chekdagi “MXIK” yoki “IKPU”"
          inputMode="numeric"
          value={line.mxik_code}
          onChange={(mxik_code) => onChange({ mxik_code, confirmed: false })}
        />
        <TextField
          label="Miqdor"
          inputMode="decimal"
          value={line.quantity}
          onChange={(quantity) => onChange({ quantity, confirmed: false })}
        />
        <Select
          label="Birlik"
          options={UNITS}
          selectedKey={line.unit}
          onSelectionChange={(key) => onChange({ unit: String(key ?? 'dona'), confirmed: false })}
        />
        <TextField
          label="Summa, so‘m"
          description="Satr summasi, QQS ichida"
          inputMode="decimal"
          value={line.line_amount}
          onChange={(line_amount) => onChange({ line_amount, confirmed: false })}
        />
        <TextField
          label="Satr chegirmasi, so‘m"
          description="Bo‘lsa, chekdagidek"
          inputMode="decimal"
          value={line.line_discount}
          onChange={(line_discount) => onChange({ line_discount, confirmed: false })}
        />
        <Select
          label="Reyestr tovari (ixtiyoriy)"
          description="MXIK kodini A yoki B reyestri tovariga bog‘laydi"
          options={[{ id: NO_GOOD, label: 'Bog‘lanmagan' }, ...goods]}
          selectedKey={line.product_id ?? NO_GOOD}
          onSelectionChange={(key) => onChange({ product_id: key === null || key === NO_GOOD ? null : String(key) })}
          className={styles.wide}
        />
      </div>
      <div className={styles.lineActions}>
        <Checkbox isSelected={line.confirmed} onChange={(confirmed) => onChange({ confirmed })}>
          Rasmiy sahifa bilan solishtirdim
        </Checkbox>
        {onRemove && <IconButton label={`${n}-satrni o‘chirish`} icon="close" variant="tertiary" size="sm" onPress={onRemove} />}
      </div>
    </fieldset>
  )
}

function LinkFacts({ link }: { link: ReceiptLinkOut }) {
  return (
    <DescriptionList
      items={[
        { id: 'fm', term: 'Fiskal modul (FM)', description: <code>{link.terminal_id}</code> },
        { id: 'number', term: 'Chek raqami', description: <code>{link.receipt_number}</code> },
        {
          id: 'time',
          term: 'Chek vaqti (havoladan)',
          description: link.issued_at ? formatDateTime(link.issued_at) : 'Havoladan o‘qilmadi: quyida kiriting',
        },
        {
          id: 'sign',
          term: 'Fiskal belgi',
          description: link.fiscal_sign ? <code>{link.fiscal_sign}</code> : 'Havolada yo‘q: quyida kiriting',
        },
      ]}
    />
  )
}

function Result({ result, onOpen, onNew }: { result: ReceiptCheckOut; onOpen: () => void; onNew: () => void }) {
  const look = stateLook(result.reliability_state)
  const saved = result.outcome === 'new'
  return (
    <Notice
      tone={saved ? 'success' : 'info'}
      title={saved ? 'Chek saqlandi' : 'Bu chek avval yuborilgan'}
      action={
        <div className={styles.actions}>
          <Button size="sm" variant="secondary" iconStart="receipt" onPress={onOpen}>
            Chekni ochish
          </Button>
          <Button size="sm" variant="tertiary" iconStart="plus" onPress={onNew}>
            Yangi chek
          </Button>
        </div>
      }
    >
      <div className={styles.badges}>
        <Badge tone={look.tone} icon={look.icon} size="sm">
          {look.label}
        </Badge>
        <span>{`Ochiq signallar: ${result.signals}`}</span>
        {result.mappings_created > 0 && <span>{`Yangi MXIK bog‘lanishlari: ${result.mappings_created}`}</span>}
      </div>
      {result.outcome === 'conflict' && (
        <p className={styles.muted}>
          Kiritilgan mazmun avvalgi yuborilgandan farq qiladi: asl yozuv saqlandi, chek “Qayta yetkazishda boshqa
          mazmun” (FC01) signali bilan tekshiruvga tushdi.
        </p>
      )}
    </Notice>
  )
}

export function SubmitPanel({ onOpenReceipt }: { onOpenReceipt: (id: string) => void }) {
  const { can } = useAuth()
  const [url, setUrl] = useState('')
  const [link, setLink] = useState<ReceiptLinkOut | null>(null)
  const [draft, setDraft] = useState<Draft>(emptyDraft)
  const [nextKey, setNextKey] = useState(2)
  const [tried, setTried] = useState(false)
  const latestUrl = useRef('') // the field's current text: a parse answer for an older text is ignored
  const draftFor = useRef<string | null>(null) // the parsed link the draft belongs to
  const parse = useParseLink()
  const submit = useSubmitReceipt()
  const mxikQ = useMxik()

  if (!can('fiscal.submit')) {
    return (
      <PermissionDenied
        headingLevel={3}
        title="Chek yuborish: ruxsat yo‘q"
        description="Chek kiritish uchun “fiscal.submit” huquqi kerak (tahlilchi yoki tergovchi)."
      />
    )
  }

  const goods = (mxikQ.data?.goods ?? []).map((g) => ({ id: g.product_id, label: `${g.label_uz} (${g.registries.join(', ')})` }))
  const update = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }))
  const updateLine = (key: number, patch: Partial<DraftLine>) =>
    setDraft((d) => ({ ...d, lines: d.lines.map((l) => (l.key === key ? { ...l, ...patch } : l)) }))
  const clearDraft = () => {
    setDraft(emptyDraft())
    setNextKey(2)
    setTried(false)
  }
  const reset = () => {
    setUrl('')
    latestUrl.current = ''
    draftFor.current = null
    setLink(null)
    clearDraft()
    parse.reset()
    submit.reset()
  }
  // A different receipt starts from an empty draft: no line confirmation or attestation carries over.
  const accept = (asked: string, parsed: ReceiptLinkOut) => {
    if (asked !== latestUrl.current) return
    if (parsed.url !== draftFor.current) clearDraft()
    draftFor.current = parsed.url
    setLink(parsed)
  }
  const check = link ? checkDraft(draft, link) : null
  const sum = linesTotal(draft.lines)

  return (
    <div className={styles.stack}>
      <Section level={3} title="1. Chek havolasi" description="Chekdagi QR koddan olingan havola (ofd.soliq.uz/check?…)">
        <form
          className={styles.toolbar}
          onSubmit={(e) => {
            e.preventDefault()
            submit.reset()
            const asked = url
            parse.mutate(asked, { onSuccess: (parsed) => accept(asked, parsed), onError: () => setLink(null) })
          }}
        >
          <TextField
            label="QR havola"
            placeholder="https://ofd.soliq.uz/check?t=…&r=…&c=…&s=…"
            value={url}
            onChange={(v) => {
              setUrl(v)
              latestUrl.current = v
              setLink(null)
            }}
            className={styles.urlField}
          />
          <Button type="submit" iconStart="search" isLoading={parse.isPending} isDisabled={!url.trim()}>
            Havolani tekshirish
          </Button>
        </form>
        {parse.isError && (
          <Notice tone="critical" title="Havola qabul qilinmadi">
            {problemMessage(parse.error)}
          </Notice>
        )}
        {link && (
          <div className={styles.stack}>
            <LinkFacts link={link} />
            {link.existing_receipt_id && (
              <Notice
                tone="warning"
                title="Bu chek allaqachon yuborilgan"
                action={
                  <Button size="sm" variant="secondary" onPress={() => onOpenReceipt(link.existing_receipt_id ?? '')}>
                    Chekni ochish
                  </Button>
                }
              >
                Qayta yuborilsa, mazmun bir xil bo‘lsa hech narsa o‘zgarmaydi; farq qilsa, ziddiyat sifatida qayd etiladi.
              </Notice>
            )}
            <p className={styles.muted}>
              Rasmiy sahifani o‘z brauzeringizda oching va satrlarni undan ko‘chiring:{' '}
              {officialReceiptUrl(link.url) ? <Link href={link.url}>rasmiy chek sahifasi</Link> : 'rasmiy chek sahifasi'}. Sahifada kassir ismi bo‘lishi mumkin: uni kiritmang.
            </p>
          </div>
        )}
      </Section>

      {link && !submit.data && (
        <form
          className={styles.stack}
          onSubmit={(e) => {
            e.preventDefault()
            setTried(true)
            if (check && check.problems.length === 0) submit.mutate(toRequest(draft, link))
          }}
        >
          <Section level={3} title="2. Chek ma’lumotlari">
            <div className={styles.formGrid}>
              {!link.fiscal_sign && (
                <TextField label="Fiskal belgi" value={draft.fiscal_sign} onChange={(fiscal_sign) => update({ fiscal_sign })} />
              )}
              {!link.issued_at && (
                <TextField
                  label="Chek vaqti (Toshkent)"
                  placeholder="2026-11-30 18:30"
                  value={draft.purchased_at}
                  onChange={(purchased_at) => update({ purchased_at })}
                />
              )}
              <TextField
                label="Sotuvchi STIR"
                description="Faqat kalitli kod (M-…) saqlanadi, STIR saqlanmaydi"
                inputMode="numeric"
                value={draft.merchant_tin}
                onChange={(merchant_tin) => update({ merchant_tin })}
              />
              <Select
                label="Sotuvchi turi"
                options={SELLER_KINDS}
                selectedKey={draft.seller_kind}
                onSelectionChange={(key) => update({ seller_kind: String(key ?? 'unknown') })}
              />
              <TextField label="Filial yoki savdo nuqtasi kodi" value={draft.branch_code} onChange={(branch_code) => update({ branch_code })} />
              <TextField label="Tuman" value={draft.district} onChange={(district) => update({ district })} />
              <TextField label="JAMI, so‘m" inputMode="decimal" value={draft.total_amount} onChange={(total_amount) => update({ total_amount })} />
              <TextField label="Chegirma, so‘m" inputMode="decimal" value={draft.discount_amount} onChange={(discount_amount) => update({ discount_amount })} />
              <TextField label="Naqd, so‘m" inputMode="decimal" value={draft.cash_amount} onChange={(cash_amount) => update({ cash_amount })} />
              <TextField label="Plastik karta, so‘m" inputMode="decimal" value={draft.card_amount} onChange={(card_amount) => update({ card_amount })} />
            </div>
          </Section>

          <Section
            level={3}
            title="3. Satrlar"
            description={sum === null ? 'Satrlar yig‘indisi: summalar to‘liq emas' : `Satrlar yig‘indisi: ${sum} so‘m`}
          >
            <div className={styles.stack}>
              {draft.lines.map((line, i) => (
                <LineEditor
                  key={line.key}
                  line={line}
                  index={i}
                  goods={goods}
                  onChange={(patch) => updateLine(line.key, patch)}
                  onRemove={
                    draft.lines.length > 1
                      ? () => update({ lines: draft.lines.filter((l) => l.key !== line.key) })
                      : null
                  }
                />
              ))}
              <div>
                <Button
                  variant="secondary"
                  iconStart="plus"
                  onPress={() => {
                    update({ lines: [...draft.lines, emptyLine(nextKey)] })
                    setNextKey((k) => k + 1)
                  }}
                >
                  Satr qo‘shish
                </Button>
              </div>
            </div>
          </Section>

          <Section level={3} title="4. Tasdiqlash">
            <div className={styles.stack}>
              <Checkbox isSelected={draft.attested} onChange={(attested) => update({ attested })}>
                Rasmiy chek sahifasini o‘z brauzerimda ochdim; kiritilgan satrlar unga mos keladi.
              </Checkbox>
              {check && check.warnings.map((w) => <Notice key={w} tone="warning">{w}</Notice>)}
              {tried && check && check.problems.length > 0 && (
                <Notice tone="critical" title="Yuborishdan oldin tuzating">
                  <ul className={styles.list}>
                    {check.problems.map((p) => (
                      <li key={p}>{p}</li>
                    ))}
                  </ul>
                </Notice>
              )}
              {submit.isError && (
                <Notice tone="critical" title="Chek saqlanmadi">
                  {problemMessage(submit.error)}
                </Notice>
              )}
              <div>
                <Button type="submit" iconStart="send" isLoading={submit.isPending}>
                  Chekni yuborish
                </Button>
              </div>
            </div>
          </Section>
        </form>
      )}

      {submit.data && (
        <Result result={submit.data} onOpen={() => onOpenReceipt(submit.data.receipt_id)} onNew={reset} />
      )}
    </div>
  )
}
