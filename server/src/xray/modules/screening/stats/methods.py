"""Method registry of the statistical screens (stats sub-package).

`detection_methods` lists these together with the signals sub-package's `METHODS` when that module exists. A method
spec is the single source of a method's id, version, Uzbek description, default thresholds, prerequisites and
references; results quote it through `MethodSpec.info`."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from xray.contracts.results import MethodInfo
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

METHODS: tuple[MethodSpec, ...] = (ROBUST_Z, IQR, ROLLING_MAD, PELT, CUSUM)
METHODS_BY_ID: dict[str, MethodSpec] = {m.method_id: m for m in METHODS}
