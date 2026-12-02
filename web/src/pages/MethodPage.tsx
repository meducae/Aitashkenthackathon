import { Link } from '../components/Link'
import './MethodPage.css'

// Summary of the detector from the team's AI-11 working spec. Thresholds are the spec's
// initial engineering hypotheses, labelled as such.
export function MethodPage() {
  return (
    <main id="main" className="page page--method public-light">
      <header className="section__head">
        <p className="eyebrow">Metodologiya</p>
        <h1 className="page__title">Detektor nimani hisoblaydi.</h1>
        <p className="section__lede">
          Quyidagi chegaralar dastlabki muhandislik gipotezalari. Ular sozlash davridan keyin versiyalanadi va yopiq sinov
          to‘plamiga qarab o‘zgartirilmaydi.
        </p>
      </header>
      <dl className="method">
        <div>
          <dt>Narx o‘zgarishi</dt>
          <dd>
            Bir filialda bir xil SKU va qadoqning ketma-ket ikki kundagi narxlari uchun <code>r = 100 × (yangi / eski − 1)</code>.
            Bir egadan bir hudud va kunda bitta qiymat olinadi: yaroqli filial o‘zgarishlarining medianasi.
          </dd>
        </div>
        <div>
          <dt>Guruh</dt>
          <dd>
            |r| ≥ 3% bo‘lgan bir yo‘nalishdagi qiymatlardan eng katta va eng kichik farqi 2 foiz punktdan oshmaydigan eng
            ko‘p egali oyna tanlanadi. Kamida uch tasdiqlangan ega kerak.
          </dd>
        </div>
        <div>
          <dt>Mustaqil taqqoslash</dt>
          <dd>
            <code>d = guruh medianasi − nazorat medianasi</code>. Nazorat oldindan tanlanadi, nomzod egalar undan chiqariladi.
            Qamrov ikkala to‘plamda kamida 60% bo‘lishi kerak, aks holda «Taqqoslash yetishmaydi» chiqadi.
          </dd>
        </div>
        <div>
          <dt>Ustuvorlik</dt>
          <dd>
            O‘sishda d ≥ 3, pasayishda d ≤ −3 bo‘lsa guruh tekshiruv navbatiga kiradi. Navbat takroriylik, |d| va egalar
            soni bo‘yicha saralanadi. Ball kelishuv ehtimoli sifatida talqin qilinmaydi.
          </dd>
        </div>
      </dl>
      <p className="page__back">
        <Link href="/">← Bosh sahifa</Link>
      </p>
    </main>
  )
}
