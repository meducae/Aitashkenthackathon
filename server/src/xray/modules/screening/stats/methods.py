"""Method registry of the statistical screens (stats sub-package).

`detection_methods` lists these together with the signals sub-package's `METHODS` when that module exists. A method
spec is the single source of a method's id, version, Uzbek description, default thresholds, prerequisites and
references; results quote it through `MethodSpec.info`."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import Field

from xray.contracts.results import MethodInfo
from xray.core.schemas import ApiModel
from xray.modules.screening.stats import robust

OECD_2022 = (
    "OECD (2022), Data Screening Tools for Competition Investigations, OECD Competition Policy Roundtable "
    "Background Note."
)
TEAM_SPEC = "Jamoa detektor spetsifikatsiyasi (TEXNIK-TOPSHIRIQ.md), 6-band: yakka sakrash qoidasi."


@dataclass(frozen=True)
class MethodSpec:
    method_id: str
    version: str
    name_uz: str
    description_uz: str
    thresholds: dict[str, Any] = field(default_factory=dict)
    prerequisites: dict[str, str] = field(default_factory=dict)
    references: tuple[str, ...] = ()
    owner: str = "stats"

    def info(self, parameters: dict[str, Any]) -> MethodInfo:
        return MethodInfo(
            method_id=self.method_id,
            version=self.version,
            description_uz=self.description_uz,
            parameters=parameters,
            requirements=dict(self.prerequisites),
        )


class MethodOut(ApiModel):
    """One entry of GET /analysis/methods. The registry is metadata from code, not data: no dataset, data class or
    snapshot (lead decision: no DataContext)."""

    method_id: str
    version: str
    owner: str  # stats | signals
    name_uz: str
    description_uz: str
    thresholds: dict[str, Any] = Field(default_factory=dict)
    prerequisites: dict[str, str] = Field(default_factory=dict)  # prerequisite -> Uzbek explanation
    references: list[str] = Field(default_factory=list)


_RETURNS_NOTE = (
    "Narx darajasiga emas, davr medianasi narxining ketma-ket ikki kalendar davri orasidagi log o‘zgarishiga "
    "qo‘llanadi: trendli qatorda daraja bo‘yicha z-baho trendni chetlanish deb ko‘rsatadi. Bo‘shliqdan keyingi "
    "o‘zgarish baholanmaydi."
)
_FLOOR_NOTE = "Iqtisodiy ahamiyat chegarasi: |r − m| kamida 0,05 log birlik (≈5 %)."

ROBUST_Z = MethodSpec(
    method_id="robust_z_returns",
    version="1.0.0",
    name_uz="Robust z-baho (log o‘zgarishlar)",
    description_uz=(
        "Log o‘zgarishlar butun qatorning medianasi va 1,4826·MAD bilan standartlashtiriladi; "
        "|r − m| ≥ max(0,05; k·1,4826·MAD) bo‘lgan davr g‘ayrioddiy deb belgilanadi. " + _RETURNS_NOTE
    ),
    thresholds={"k": 3.5, "floor_log": robust.MATERIAL_LOG_CHANGE, "mad_scale": robust.MAD_SCALE},
    prerequisites={
        "returns": f"Kamida {robust.MIN_GLOBAL_RETURNS} ta ketma-ket davr o‘zgarishi.",
        "stability": "O‘zgarishlar tarqoqligi butun qator davomida taxminan bir xil (aks holda rolling_mad).",
        "materiality": _FLOOR_NOTE,
    },
    references=(
        "Iglewicz, B., Hoaglin, D. (1993), How to Detect and Handle Outliers, ASQC: modified z-score, chegara 3,5.",
        "Rousseeuw, P., Croux, C. (1993), Alternatives to the median absolute deviation, JASA 88(424).",
        OECD_2022,
    ),
)

IQR = MethodSpec(
    method_id="iqr_returns",
    version="1.0.0",
    name_uz="Tukey to‘siqlari (log o‘zgarishlar)",
    description_uz=(
        "Log o‘zgarishlar uchun Q1 − c·IQR va Q3 + c·IQR to‘siqlari, c = (k − 0,6745)/1,349: normal taqsimotda "
        "robust z bilan bir xil chegara (k = 2,698 klassik c = 1,5 ga teng). Bundan tashqari mediana atrofida "
        "kamida 0,05 log birlik og‘ish talab qilinadi. " + _RETURNS_NOTE
    ),
    thresholds={
        "k": 3.5,
        "floor_log": robust.MATERIAL_LOG_CHANGE,
        "fence_multiplier": "c = (k − 0,6745) / 1,349",
    },
    prerequisites={
        "returns": f"Kamida {robust.MIN_GLOBAL_RETURNS} ta ketma-ket davr o‘zgarishi.",
        "materiality": _FLOOR_NOTE,
    },
    references=("Tukey, J. W. (1977), Exploratory Data Analysis, Addison-Wesley.", OECD_2022),
)

ROLLING_MAD = MethodSpec(
    method_id="rolling_mad_returns",
    version="1.0.0",
    name_uz="Siljuvchi MAD (oldingi oyna)",
    description_uz=(
        "Joriy log o‘zgarish faqat undan oldingi `window` kalendar davridagi o‘zgarishlar bilan solishtiriladi; joriy "
        "nuqta o‘z oynasiga kirmaydi, shuning uchun sakrash o‘zini yashira olmaydi. Oynada kamida max(8, ⌈window/2⌉) "
        "ta yaroqli o‘zgarish bo‘lishi kerak. Chegara |r − m| ≥ max(0,05; k·1,4826·MAD): jamoaning yakka sakrash "
        "qoidasi haftalik birja qatoriga moslangan. Oldingi davr qarama-qarshi yo‘nalishda belgilangan bo‘lsa, "
        "bu qaytish (bir davrlik sakrash) deb ko‘rsatiladi. " + _RETURNS_NOTE
    ),
    thresholds={
        "k": 3.5,
        "window": 26,
        "min_window_returns": "max(8, ⌈window/2⌉)",
        "floor_log": robust.MATERIAL_LOG_CHANGE,
    },
    prerequisites={
        "window": "Oynada kamida max(8, ⌈window/2⌉) ta yaroqli o‘zgarish bo‘lgan kamida bitta davr.",
        "materiality": _FLOOR_NOTE,
    },
    references=(
        TEAM_SPEC,
        "Hampel, F. R. (1974), The influence curve and its role in robust estimation, JASA 69(346).",
        OECD_2022,
    ),
)

_SEGMENT_NOTE = (
    "Segmentlar: davrlar, mediana narx, chiziq bo‘yicha boshlanish va oxirgi daraja, qiyalik (% / davr), oldingi "
    "segmentga nisbatan mediana o‘zgarishi va uzilishdagi sakrash. Barqaror siljishi (uzilishdagi sakrash yoki "
    "min_segment davrdan keyingi farq) ≈1 % dan kichik uzilishlar iqtisodiy ahamiyatsiz sifatida olib tashlanadi."
)

PELT = MethodSpec(
    method_id="pelt_piecewise_linear",
    version="1.0.0",
    name_uz="PELT: bo‘lakli chiziqli trend",
    description_uz=(
        "Log narx darajasi har segmentda alohida chiziq (daraja va qiyalik) bilan modellashtiriladi, shuning uchun "
        "silliq trend uzilish deb olinmaydi. PELT (ruptures, jump = 1, aniq qidiruv) segmentlar sonini BIC "
        "jarimasi β = 3·σ̂²·ln n bilan tanlaydi (segmentga 2 parametr + joylashuv), σ̂ = 1,4826·MAD(Δy)/√2. Oldin "
        "Hampel filtri kengligi ≤ 3 davr bo‘lgan alohida sakrashlarni mahalliy mediana bilan almashtiradi: bitta "
        "sakrash tuzilmaviy o‘zgarish bo‘lib ko‘rinmaydi. "
        + _SEGMENT_NOTE
        + " Simulyatsiyada (shovqin 0,4 %, "
        "silliq trend) soxta uzilish ehtimoli qator uchun: Gauss shovqinida 70 davrda ≈2 %, 150+ davrda ≈0 %; "
        "og‘ir dumli yoki aralash shovqinda 70 davrda 4–6 %. 2–5 % siljishlar ≈100 % topiladi."
    ),
    thresholds={
        "min_segment": 8,
        "penalty": "3·σ̂²·ln n",
        "sigma": "1,4826·MAD(Δ log narx)/√2, quyi chegara 0,001",
        "hampel_threshold": robust.HAMPEL_THRESHOLD,
        "material_shift_log": robust.MATERIAL_SHIFT,
    },
    prerequisites={
        "length": "Kamida 2·min_segment davr.",
        "noise": "Shovqin taxminan mustaqil; avtokorrelyatsiya qo‘shimcha uzilishlarga olib kelishi mumkin.",
    },
    references=(
        "Killick, R., Fearnhead, P., Eckley, I. A. (2012), Optimal detection of changepoints with a linear "
        "computational cost, JASA 107(500).",
        "Truong, C., Oudre, L., Vayatis, N. (2020), Selective review of offline change point detection methods, "
        "Signal Processing 167 (ruptures).",
        "Schwarz, G. (1978), Estimating the dimension of a model, Annals of Statistics 6(2).",
        "Hampel, F. R. (1974), The influence curve and its role in robust estimation, JASA 69(346).",
        OECD_2022,
    ),
)

CUSUM = MethodSpec(
    method_id="cusum_returns",
    version="1.0.0",
    name_uz="CUSUM: standartlashtirilgan log o‘zgarishlar",
    description_uz=(
        "Hampel filtridan o‘tgan qatorning ketma-ket log o‘zgarishlari mediana va 1,4826·MAD bilan "
        "standartlashtiriladi; Page ikki tomonlama jadval CUSUM, k = 0,5, h = 5 (normal taqsimotda signalsiz o‘rtacha "
        "yugurish uzunligi ≈ 465 davr). Signal yugurish boshidan topiladi, sanasi eng kichik kvadratlar bilan "
        "aniqlanadi. CUSUM o‘rtacha o‘zgarishdagi (trenddagi) barqaror siljishni va katta sakrashlarni sezadi; "
        "daraja uzilishlari uchun asosiy usul PELT. " + _SEGMENT_NOTE
    ),
    thresholds={
        "k": robust.CUSUM_K,
        "h": robust.CUSUM_H,
        "min_segment": 8,
        "hampel_threshold": robust.HAMPEL_THRESHOLD,
        "material_shift_log": robust.MATERIAL_SHIFT,
    },
    prerequisites={"length": "Kamida 2·min_segment ta ketma-ket davr o‘zgarishi."},
    references=(
        "Page, E. S. (1954), Continuous inspection schemes, Biometrika 41(1/2).",
        "Montgomery, D. C. (2019), Introduction to Statistical Quality Control, 8th ed., Wiley, 9.1-bo‘lim.",
        OECD_2022,
    ),
)

SHOCK_BREADTH = MethodSpec(
    method_id="shock_breadth",
    version="1.0.0",
    name_uz="Siljish kengligi: bozor bo‘yicha va guruhga xos",
    description_uz=(
        "Har sotuvchining ketma-ket ikki davrdagi e’lon qilingan boshlang‘ich narx medianasi log o‘zgarishi "
        "(start_lr). Davrda faol sotuvchi — shu davr va oldingi davrda bitimi bor sotuvchi. |o‘zgarish| ≥ min_move_pct "
        "bo‘lgan sotuvchilar ulushi kamida 60 % va faol sotuvchilar kamida 3 ta bo‘lsa — bozor bo‘yicha siljish; "
        "kamida 2 sotuvchi, lekin 60 % dan kam — qisman (guruhga xos) siljish; bitta sotuvchi — yakka siljish. "
        "Mustaqillik faqat tasdiqlangan egalik bo‘yicha tekshiriladi; aks holda har STIR alohida hisoblanadi."
    ),
    thresholds={"market_wide_share": 0.6, "min_active": 3, "min_group": 2, "min_move_pct": 3.0},
    prerequisites={
        "active": "Davrda kamida 3 ta faol sotuvchi (ketma-ket ikki davrda kuzatilgan).",
        "measure": "Boshlang‘ich (e’lon qilingan) narx: sotuvchining o‘z qarori; bitim narxi auksion natijasi.",
    },
    references=(OECD_2022,),
)

CONTAMINATION = MethodSpec(
    method_id="contamination_sensitivity",
    version="1.0.0",
    name_uz="Ma’lumot ifloslanishiga sezgirlik",
    description_uz=(
        "Bir xil davr statistikasi ikki populyatsiyada hisoblanadi: faqat yaroqli bitimlar (amalga oshgan, sifat "
        "tekshiruvidan o‘tgan) va barcha amalga oshgan bitimlar (karantindagilar bilan, rad etilganlarsiz). Mediana va "
        "o‘rtacha farqi foizda ko‘rsatiladi: mediana kam sezgir, o‘rtacha esa bitta noto‘g‘ri yozuvdan keskin "
        "o‘zgaradi. Rad etilgan (tasdiqlangan xato) yozuvlar hech qachon kiritilmaydi."
    ),
    thresholds={"material_shift_pct": 1.0},
    prerequisites={"populations": "Ikki populyatsiya bir xil filtr bilan (mahsulot, hudud, sana)."},
)

FORECAST = MethodSpec(
    method_id="forecast_benchmark_models",
    version="1.0.0",
    name_uz="Prognoz: oddiy modellar va siljuvchi boshlang‘ich nuqtali tekshiruv",
    description_uz=(
        "Log narx uchun uchta oddiy model: tasodifiy sayr (oxirgi qiymat), drift (o‘rtacha o‘zgarish bilan) va "
        "mavsumiy naive (kamida ikki to‘liq mavsum bo‘lsa). Har model kengayuvchi oynali siljuvchi boshlang‘ich "
        "nuqtalarda 1..h davr oldinga sinaladi; o‘rtacha mutlaq xatosi (log) eng kichik model tanlanadi, tenglikda "
        "soddarog‘i. 95 % oraliq: ŷ ± 1,96·RMSE_h (shu gorizontdagi sinov xatosi), narxga exp bilan o‘tkaziladi. "
        "Tarix min_history davrdan qisqa yoki uzilishli bo‘lsa prognoz berilmaydi."
    ),
    thresholds={"min_history": 24, "interval": 0.95},
    prerequisites={
        "history": "Oxirgi uzilishsiz qismda kamida min_history davr.",
        "stability": "Prognoz o‘tmish dinamikasining davomi: siyosat, shok yoki taklif o‘zgarishini hisobga olmaydi.",
    },
    references=(
        "Hyndman, R. J., Athanasopoulos, G. (2021), Forecasting: Principles and Practice, 3rd ed., OTexts: 5.2 "
        "(oddiy modellar), 5.10 (vaqt bo‘yicha kross-validatsiya).",
    ),
)

BENCHMARKS = MethodSpec(
    method_id="reference_benchmark",
    version="1.0.0",
    name_uz="Tashqi ma’lumot qatoriga nisbatan solishtirish",
    description_uz=(
        "Birja davr medianasi narxi mahsulot moslamasi asoslangan (ref.series.product_hint) va ma’lumot sinfi mos "
        "tashqi qator bilan solishtiriladi: davrlar qatorning chastotasida. Darajalar faqat birliklar mos yoki massa "
        "orqali aniq o‘tkaziladigan bo‘lsa (t ↔ kg) solishtiriladi; o‘zgarishlar (Δlog) birlikdan qat’i nazar. "
        "Tashqi o‘rtacha — kontekst, sotuvchi uchun nazorat guruhi emas. Sintetik reyestr real qatorlar bilan "
        "solishtirilmaydi."
    ),
    thresholds={"min_common_changes": 6},
    prerequisites={
        "mapping": "ref.series.product_hint mahsulot identifikatoriga teng (moslash quruvchi tomonidan asoslangan).",
        "class": "Bir xil ma’lumot sinfi oilasi (kuzatilgan oilasi yoki aynan bir xil sintetik sinf).",
    },
)

ECONOMIC_CONTEXT = MethodSpec(
    method_id="economic_context_drivers",
    version="1.0.0",
    name_uz="Iqtisodiy omillar sinovi",
    description_uz=(
        "Davr medianasi narxining log o‘zgarishi taqsimlangan lag modeli bilan USD/UZS kursining log o‘zgarishiga "
        "regressiya qilinadi; lag soni siljuvchi boshlang‘ich nuqtali vaqt bo‘yicha tekshiruvda bir standart xato "
        "qoidasi bilan tanlanadi (eng yaxshi modeldan juftlangan kvadrat xatolar farqi 1 SE ichida bo‘lgan eng "
        "qisqa lag), HAC "
        "(Newey-West) xatolar. Omil o‘zgarishi doimiy drift yoki bitta sakrash bo‘lsa ta’sir aniqlanmaydi deb "
        "ko‘rsatiladi. Mavsumiylik: oylar bo‘yicha F-test (kamida ikki to‘liq yil). Umumiy shoklar: siljish kengligi. "
        "Tashqi narxlar: mos sinfdagi qator bilan o‘zgarishlar korrelyatsiyasi. Bu bog‘liqlik, sababiyat isboti emas."
    ),
    thresholds={"min_rows": 24, "min_train": 16, "ci": 0.95},
    prerequisites={
        "factor_class": "Omil narx bilan bir xil ma’lumot sinfi oilasidan: sintetik reyestr faqat o‘z kurslarini oladi.",
        "variation": "Omil o‘zgarishi kamida 5 davrda medianadan farq qilishi kerak.",
    },
    references=(
        "Newey, W. K., West, K. D. (1987), A simple, positive semi-definite, heteroskedasticity and autocorrelation "
        "consistent covariance matrix, Econometrica 55(3).",
        "Tashman, L. J. (2000), Out-of-sample tests of forecasting accuracy, Int. J. of Forecasting 16(4).",
    ),
)

LIMITATIONS = MethodSpec(
    method_id="analysis_limitations",
    version="1.0.0",
    name_uz="Tahlil cheklovlari",
    description_uz=(
        "Mavzu bo‘yicha zarur shartlar joriy snapshotdagi hisoblar bilan tekshiriladi (yozuvlar soni, sinf, qamrov): "
        "har shart bajarilgan, qisman yoki yo‘q deb, aniq yetishmayotgan manba bilan ko‘rsatiladi."
    ),
)

DNA = MethodSpec(
    method_id="market_dna",
    version="1.1.0",
    name_uz="Bozor DNK profili",
    description_uz=(
        "Egasi × korxona × taqqoslanadigan mahsulot × hudud × oyna bo‘yicha kuzatilgan narx xulqi. Har parametr "
        "qiymat, birlik, usul, manba, davr, kuzatuvlar soni, qamrov, noaniqlik, tekshiruv, model versiyasi va holat "
        "(observed, estimated, not_identifiable) bilan. Ma’lumot yetmasa parametr bo‘sh va sababi bilan qoladi; "
        "agregat profil korxona profili sifatida ko‘rsatilmaydi; oylik ma’lumotdan kunlik qat’iylik baholanmaydi. "
        "Qat’iylik va davomiylik faqat sotuvchi e’lon qilgan narxdan: e’lon qilingan kunlik chegara (minimal yoki "
        "maksimal narx) uchun faqat chegaraning o‘zgarish chastotasi beriladi. O‘zgarmagan narx davomiyligi — "
        "Kaplan–Meier medianasi (uzilish yoki oyna cheti kesgan davrlar senzura sifatida)."
    ),
    prerequisites={
        "change_frequency": "Kamida 10 ta yaroqli ketma-ket interval.",
        "benchmark": "Bir vaqtda kuzatilgan kamida 2 ta boshqa mustaqil birlik.",
        "sensitivity": "Kamida 24 ta yaroqli qator va omilda kamida 5 ta mustaqil o‘zgarish.",
    },
    references=(
        "Bils, M., Klenow, P. J. (2004), Some evidence on the importance of sticky prices, JPE 112(5).",
        "Nakamura, E., Steinsson, J. (2008), Five facts about prices, QJE 123(4).",
        "Kaplan, E. L., Meier, P. (1958), Nonparametric estimation from incomplete observations, JASA 53(282).",
    ),
)

EXPLANATION = MethodSpec(
    method_id="price_explanation",
    version="1.1.0",
    name_uz="Narx o‘zgarishini izohlash",
    description_uz=(
        "Hodisa oralig‘idagi kuzatilgan log o‘zgarish hodisagacha bo‘lgan ma’lumotda baholangan taqsimlangan lag "
        "modeli (USD/UZS, ulgurji narx, mavsumiylik) va mustaqil benchmark (nomzod va uning egasiga tegishli "
        "birliklar chiqarilgan) bo‘yicha kutilgan o‘zgarish va qoldiqqa ajratiladi. Ajratish log fazoda: hissalar "
        "qo‘shiladi, foizlar alohida o‘tkaziladi va qo‘shilmaydi. Korrelyatsiyalangan omillar ikki marta "
        "hisoblanmaydi: umumiy shok benchmarkning makro omillardan keyingi qoldig‘i sifatida olinadi. Qoldiq hech "
        "qachon kartel faoliyati deb atalmaydi. «Rad etadi» faqat hissa oralig‘i harakatga teskari tomonda bo‘lsa; "
        "harakat tomonida, lekin o‘zgarishning 10 % idan kamini tushuntirgan omil «zid emas» va kichik hissa "
        "ulushi bilan beriladi."
    ),
    thresholds={"min_train_rows": 24, "material_change_log": 0.01, "negligible_share": 0.1, "ci": 0.95},
    prerequisites={
        "history": "Hodisagacha kamida 24 ta yaroqli interval (model uchun).",
        "benchmark": "Kamida 2 ta mustaqil benchmark a’zosi (umumiy shok uchun).",
    },
)

LOCAL_MARKETS = MethodSpec(
    method_id="district_price_comparison",
    version="1.0.0",
    name_uz="Tuman bozorlari taqqoslovi",
    description_uz=(
        "Faqat tuman darajasi (do‘kon koordinatalari yo‘q). Har davrda tuman narxi — tumandagi mustaqil birliklar "
        "(bir egaga tegishli do‘konlar bitta) narxlari medianasi; boshqa tumanlar medianasiga nisbatan foizdagi "
        "o‘rni, tumanlar orasidagi tarqoqlik (log IQR) va tuman ichidagi tarqoqlik. Agregat va alohida birliklar bitta "
        "taqqoslovda aralashtirilmaydi. Bozor ulushi kuzatuvlar sonidan hisoblanmaydi; ma’muriy chegara iqtisodiy "
        "bozor chegarasi emas; xaridorlar oqimi (catchment) ma’lumoti talab qilinadi va mavjud emas."
    ),
    thresholds={"min_districts": 2, "min_units_for_dispersion": 3},
    prerequisites={
        "district": "Kuzatuvda tuman ko‘rsatilgan bo‘lishi kerak.",
        "comparison": "Kamida 2 tuman bir davrda kuzatilgan.",
        "catchments": "Do‘kon koordinatalari va xaridorlar oqimi — mavjud emas (hisoblanmaydi).",
    },
)

ROLLING_INDICATORS = MethodSpec(
    method_id="rolling_indicators",
    version="1.0.0",
    name_uz="Sirg‘aluvchi ko‘rsatkichlar",
    description_uz=(
        "Kuzatilgan narx qatori (bitta to‘plam, mahsulot kaliti va narx turi; bitta birlik yoki bozor qatori) bo‘yicha "
        "grid davrlari oynasida sirg‘aluvchi o‘rtacha, mediana va volatillik (ketma-ket davrlar log o‘zgarishlarining "
        "standart chetlanishi, %). Oynada kuzatilmagan davr bo‘lsa, qiymat berilmaydi; hech narsa to‘ldirilmaydi."
    ),
    thresholds={"window_min": 2, "window_max": 52},
    prerequisites={
        "window": "Oynadagi barcha davrlar kuzatilgan bo‘lishi kerak (volatillik uchun undan oldingi davr ham)."
    },
)

METHODS: tuple[MethodSpec, ...] = (
    ROBUST_Z,
    IQR,
    ROLLING_MAD,
    PELT,
    CUSUM,
    SHOCK_BREADTH,
    CONTAMINATION,
    FORECAST,
    BENCHMARKS,
    ECONOMIC_CONTEXT,
    LIMITATIONS,
    DNA,
    EXPLANATION,
    LOCAL_MARKETS,
    ROLLING_INDICATORS,
)
METHODS_BY_ID: dict[str, MethodSpec] = {m.method_id: m for m in METHODS}
