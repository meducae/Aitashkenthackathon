/**
 * Opens an investigation from one or more signals, or by hand when no signal is given. Placed on signal cards in /uzex
 * and /monitoring (xray-web) and on the queue. Hidden for users without `cases.create`. The server refuses a signal that
 * is already in an open case (409) and a mix of data class families (422); both messages are shown as returned.
 */
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  Button,
  Dialog,
  Notice,
  Select,
  TextArea,
  TextField,
  useToast,
  type ButtonSize,
  type ButtonVariant,
} from '../../design-system/components'
import { useCreateCase } from './api'
import { PRIORITIES, PRIORITY, type Priority } from './model'
import styles from './CreateInvestigationButton.module.css'

export interface InvestigationSignal {
  /** ana.signals id, as listed by the surveillance and screening signal endpoints. */
  id: string
  title: string
}

export interface CreateInvestigationButtonProps {
  /** Signals to link; none opens a case by hand. At most 50. */
  signals?: readonly InvestigationSignal[]
  variant?: ButtonVariant
  size?: ButtonSize
  label?: string
}

export function CreateInvestigationButton({
  signals = [],
  variant = 'secondary',
  size = 'md',
  label = 'Tekshiruv ochish',
}: CreateInvestigationButtonProps) {
  const { can } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const create = useCreateCase()
  const [isOpen, setOpen] = useState(false)
  const [title, setTitle] = useState('')
  const [summary, setSummary] = useState('')
  const [priority, setPriority] = useState<Priority>('medium')
  if (!can('cases.create')) return null

  const open = () => {
    create.reset()
    setTitle(signals.length === 1 ? signals[0].title.slice(0, 200) : '')
    setSummary('')
    setPriority('medium')
    setOpen(true)
  }
  const titleOk = title.trim().length >= 3 && title.trim().length <= 200
  const summaryOk = summary.trim().length >= 1
  const submit = () => {
    if (!titleOk || !summaryOk) return
    create.mutate(
      { title: title.trim(), summary: summary.trim(), priority, signal_ids: signals.map((s) => s.id) },
      {
        onSuccess: (created) => {
          setOpen(false)
          toast.show({ tone: 'success', title: `${created.number} ochildi`, description: created.title })
          void navigate(`/tekshiruvlar/${created.id}`)
        },
      },
    )
  }

  return (
    <>
      <Button variant={variant} size={size} iconStart="plus" onPress={open}>
        {label}
      </Button>
      <Dialog
        title={signals.length ? 'Signal bo‘yicha tekshiruv ochish' : 'Tekshiruvni qo‘lda ochish'}
        isOpen={isOpen}
        onOpenChange={setOpen}
        isLocked={create.isPending}
        size="md"
        footer={(close) => (
          <div className={styles.footer}>
            <Button variant="tertiary" onPress={close} isDisabled={create.isPending}>
              Bekor qilish
            </Button>
            <Button variant="primary" onPress={submit} isLoading={create.isPending} isDisabled={!titleOk || !summaryOk}>
              Ochish
            </Button>
          </div>
        )}
      >
        <div className={styles.form}>
          {signals.length > 0 && (
            <div className={styles.signals}>
              <p className={styles.muted}>Bog‘lanadigan signallar ({signals.length}):</p>
              <ul>
                {signals.map((s) => (
                  <li key={s.id}>{s.title}</li>
                ))}
              </ul>
            </div>
          )}
          <TextField
            label="Nomi"
            value={title}
            onChange={setTitle}
            isRequired
            maxLength={200}
            errorMessage={title && !titleOk ? 'Nomi 3–200 belgi bo‘lsin.' : undefined}
            isInvalid={Boolean(title) && !titleOk}
          />
          <TextArea
            label="Nima tekshiriladi"
            description="Signal nimani ko‘rsatadi va qaysi muqobil izohlar tekshirilishi kerak."
            value={summary}
            onChange={setSummary}
            isRequired
            rows={4}
          />
          <Select
            label="Ustuvorlik"
            options={PRIORITIES.map((p) => ({ id: p, label: PRIORITY[p].label }))}
            selectedKey={priority}
            onSelectionChange={(key) => setPriority(key as Priority)}
          />
          <p className={styles.muted}>Statistik signal huquqiy xulosa emas: tekshiruv uni tasdiqlash yoki rad etish uchun.</p>
          {create.isError && (
            <Notice tone="critical" title="Tekshiruv ochilmadi">
              {problemMessage(create.error)}
            </Notice>
          )}
        </div>
      </Dialog>
    </>
  )
}
