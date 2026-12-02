/**
 * Investigation hypotheses workspace (directive 07, `<frontend_investigation_workspace>`): the event, observed against
 * expected price, the hypothesis matrix, the evidence inspector, the factor explanation, the counterfactual laboratory
 * and the action queue of one case. Every value comes from the hypotheses API over the current snapshot.
 *
 * The hypotheses contract (server/src/xray/contracts/hypotheses.py) is not on this branch yet: until it is, the page
 * says so and shows no result.
 */
import { useParams } from 'react-router'
import { Breadcrumbs, Notice, PageHeader } from '../../design-system/components'

export default function HypothesesPage() {
  const { caseId = '' } = useParams()
  return (
    <>
      <PageHeader
        title="Gipotezalar"
        description="Narx hodisasining iqtisodiy tushuntirishlari dalillar bilan tekshiriladi. Holatlar ehtimollik emas; signal — tahlilchi uchun yo‘nalish, qonunbuzarlik xulosasi emas."
        breadcrumbs={
          <Breadcrumbs
            items={[
              { label: 'Tekshiruvlar', href: '/tekshiruvlar' },
              { label: 'Tekshiruv', href: `/tekshiruvlar/${encodeURIComponent(caseId)}` },
              { label: 'Gipotezalar' },
            ]}
          />
        }
      />
      <Notice tone="info" title="Gipoteza baholash xizmati hali ulanmagan">
        Gipotezalar API’si tayyor bo‘lgach, bu sahifa tekshiruvning hodisasi, gipotezalar matritsasi, dalillar va keyingi
        qadamlarni ko‘rsatadi. Hozir hech qanday natija ko‘rsatilmaydi.
      </Notice>
    </>
  )
}
