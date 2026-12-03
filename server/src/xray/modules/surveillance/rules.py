"""Versioned monitoring rules (ana.monitoring_rules) and the legend of matrix flags.

Every threshold the engine uses lives in a rule with a version. The defaults below are version "1" of each rule and are
seeded idempotently (`seed_default_rules`, `xray surveillance seed-rules`, and at the start of every run). A rule is
changed by inserting a new version and activating it; a run records the versions it used.

Default thresholds and why:
  price_episode v3             strict mode, a move counts from 0.01 %, an episode may span at most 2 missing trading
                               days per change and a change across a longer gap is in no episode (review B-1),
                               flat_interrupted tolerates 2 flat days in a row.
  sudden_price_increase v1     one change between consecutive observed trading days >= 5 %.
  persistent_price_increase v1 an upward episode with >= 3 increases and cumulative R >= 2 %.
  sharp_price_swing v1         30-day rise >= the CBU base rate in force on that day (Nizom approved by resolution
                               No. 716, point 3). Applying it per enterprise-product series is the team's analytical
                               application; the law speaks of the goods' price.
  structural_price_change v1   the shared change-point method of screening/stats (PELT, piecewise-linear cost on
                               log price, BIC penalty), segments >= 8 observed days, series >= 20 observed days, level
                               jump at the break >= 2 %.
  abnormal_market_deviation v1 an episode's R exceeds the median change of >= 2 comparable series (same dataset,
                               product, price type, unit, market; the entity and its verified owner excluded) over the
                               same dates by >= 3 percentage points.
  offered_supply_reduction v1  offered quantity in the last 28 days <= 70 % of the previous 28 days (both windows with
                               >= 4 active days).
  unusual_auction_premium v1   final/start premium >= 5 % and >= 4 robust z above the product's median premium, with
                               >= 20 deals of the product.
  price_data_guard v1          a price 10x the previous observation or more, or a tenth of it or less, is a scale
                               break (a data issue, never a move); two prices for one series on one day, where the
                               source publishes one, are a conflict and the day has no price.
  insufficient_data v2         a series needs >= 10 observed days and at most 50 % missing trading days; the signals
                               of a series that fails rank at most low (review B-1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, cast

from sqlalchemy import Connection, func, select
from sqlalchemy.dialects.postgresql import insert

from xray.contracts.surveillance import CellFlag, EpisodeMode, LegendItem, MonitoringRule
from xray.db.schema import ana, reg
from xray.modules.surveillance.engine import RateTable

METHOD_ID = "uzex_daily_surveillance"  # ana.screening_runs.method_id of surveillance runs

EPISODE_MODES = ("strict", "non_decreasing", "flat_interrupted")
# The modes as the /uzex filter names them (web/src/features/uzex/filters.ts EPISODE_MODES), for generated text.
MODE_LABEL_UZ: dict[str, str] = {
    "strict": "qat’iy",
    "non_decreasing": "kamaymaydigan",
    "flat_interrupted": "tekis uzilishli",
}


def uz_decimal(value: float, decimals: int = 2, *, signed: bool = False) -> str:
    """A number in generated Uzbek text as every screen prints it: a decimal comma and a true minus (4,15; −0,57),
    with «+» when signed and positive. Percent signs follow without a space («4,15%»), as on the screens."""
    text = f"{abs(value):.{decimals}f}".replace(".", ",")
    if value < 0 and text.strip("0,"):
        return f"−{text}"
    return f"+{text}" if signed and value > 0 and text.strip("0,") else text


LEGAL_BASIS_716 = "716-son qaror bilan tasdiqlangan Nizomning 3-bandi"
APPLICATION_716_UZ = (
    "Qonun hujjati tovar narxi haqida gapiradi va sotuvchi bo‘yicha bo‘linmani belgilamaydi. Mezonni har bir "
    "korxona-mahsulot qatoriga qo‘llash — jamoaning tahliliy qo‘llanmasi, qonun talabi emas."
)


@dataclass(frozen=True)
class RuleDefault:
    rule_id: str
    version: str
    params: dict[str, float | int | str | bool | None]
    description_uz: str
    legal_basis: str | None = None


DEFAULTS: tuple[RuleDefault, ...] = (
    RuleDefault(
        "price_episode",
        "3",  # v3: a change across a long gap opens no episode (review B-1); v2: the drift floor (review M1)
        # 0.01 %: a published price rounded to whole so‘m can move by 1 so‘m with no real change, and on a tonne price
        # of millions of so‘m that is far below 0.01 %; smaller changes show as below_min_move with their exact
        # value, and min_move_pct = 0 reproduces the raw spreadsheet.
        {"mode": "strict", "min_move_pct": 0.01, "max_gap_trading_days": 2, "max_flat_run": 2},
        "Narx o‘sish epizodi: oxirgi o‘smagan kundan keyingi birinchi o‘sishdan boshlanadi. strict — faqat "
        "ketma-ket o‘sishlar; non_decreasing — o‘zgarmagan kunlar epizodni uzmaydi; flat_interrupted — ko‘pi bilan "
        "max_flat_run o‘zgarmagan kun; ikki yumshoq rejimda ham narx epizod cho‘qqisidan min_move_pct va undan "
        "ko‘proq pasaysa, epizod tugaydi. Epizod max_gap_trading_days dan ko‘p kuzatilmagan savdo kunidan o‘tmaydi: "
        "bunday bo‘shliqdan o‘tgan o‘zgarish hech bir epizodga kirmaydi va keyingi epizod bo‘shliqdan keyingi "
        "birinchi kuzatuvdan boshlanadi. R = 100 × (P_oxirgi / P_oldin − 1).",
    ),
    RuleDefault(
        "sudden_price_increase",
        "1",
        {"min_change_pct": 5.0, "max_gap_trading_days": 2},
        "Keskin o‘sish: ketma-ket kuzatilgan ikki savdo kuni orasidagi o‘zgarish r = 100 × (P_t / P_oldingi − 1) "
        "chegaradan katta yoki teng; oraliqda max_gap_trading_days dan ko‘p kuzatilmagan savdo kuni yo‘q.",
    ),
    RuleDefault(
        "persistent_price_increase",
        "2",  # v2: the red consecutive_increase cells use both conditions, like the signal (review M2)
        {"min_increases": 3, "min_cumulative_pct": 2.0},
        "Barqaror o‘sish: epizoddagi o‘sishlar soni va jami R chegaralardan katta yoki teng. Matritsadagi qizil "
        "«ketma-ket o‘sish» belgisi aynan shu ikki shart bajarilgan epizodlarga qo‘yiladi.",
    ),
    RuleDefault(
        "sharp_price_swing",
        "1",
        {"window_days": 30, "max_reference_lag_days": 7, "threshold": "cbu_base_rate"},
        "Narxlarning keskin o‘zgarishi: oxirgi 30 kundagi o‘sish (t − 30 kundagi yoki undan oldingi eng yaqin "
        "kuzatuvga nisbatan) shu kuni amalda bo‘lgan Markaziy bank asosiy stavkasidan katta yoki teng. Faqat B "
        "reyestri (1-ilova, ijtimoiy ahamiyatga ega mahsulotlar) tovarlari va kuzatilgan ma’lumotlar uchun "
        "baholanadi. " + APPLICATION_716_UZ,
        LEGAL_BASIS_716,
    ),
    RuleDefault(
        "structural_price_change",
        "1",
        {
            "method": "screening.stats pelt_piecewise_linear 1.0.0",
            "min_segment_obs": 8,
            "min_observations": 20,
            "min_shift_pct": 2.0,
        },
        "Tuzilmaviy o‘zgarish: umumiy usul (screening/stats, bo‘lakli chiziqli PELT) topgan uzilishda narx "
        "darajasining sakrashi chegaradan katta yoki teng.",
    ),
    RuleDefault(
        "abnormal_market_deviation",
        "1",
        {"min_deviation_pp": 3.0, "min_benchmark_series": 2, "benchmark": "median_of_comparable_series"},
        "Bozordan og‘ish: epizod R qiymati shu sanalarda taqqoslanadigan qatorlar (shu ma’lumotlar to‘plami, "
        "mahsulot, narx turi, birlik va bozor; korxonaning o‘zi va tasdiqlangan egasi chiqarilgan) medianasidan "
        "chegaradan ko‘p.",
    ),
    RuleDefault(
        "offered_supply_reduction",
        "1",
        {"window_days": 28, "min_reduction_pct": 30.0, "min_active_days": 4},
        "Taklif qisqarishi: oxirgi oynadagi taklif hajmi oldingi oynaga nisbatan chegaradan ko‘p kamaygan; ikkala "
        "oynada ham kamida min_active_days kuzatuv kuni bor.",
    ),
    RuleDefault(
        "unusual_auction_premium",
        "1",
        {"min_premium_pct": 5.0, "robust_z": 4.0, "min_deals": 20},
        "G‘ayrioddiy auksion ustamasi: bitim narxining boshlang‘ich narxdan ustamasi chegaradan katta va mahsulot "
        "medianasidan robust z bo‘yicha uzoq.",
    ),
    RuleDefault(
        "price_data_guard",
        "1",
        {"max_ratio": 10.0},
        "Ma’lumot sifati qo‘riqchisi: ketma-ket ikki kuzatuv orasida narx max_ratio marta yoki undan ko‘p o‘ssa yoki "
        "shuncha marta yoki undan ko‘p tushsa (10 uchun: 90 % va undan ko‘p), bu narx harakati emas, miqyos uzilishi "
        "(birlik yoki shartnoma aralashgan bo‘lishi mumkin): o‘zgarish epizodga, keskin o‘sishga va 30 kunlik mezonga "
        "kirmaydi, ma’lumot muammosi sifatida ko‘rsatiladi. Kuniga bitta narx e’lon qilinadigan manbada bir qatorda "
        "bir kunda ikki xil narx — ziddiyat: bu kun narxi olinmaydi.",
    ),
    RuleDefault(
        "insufficient_data",
        "2",  # v2: the signals of a series that fails rank at most low (review B-1)
        {"min_observations": 10, "max_missing_share": 0.5},
        "Ma’lumot yetarli emas: qatorda kuzatuv kunlari kam yoki kuzatilmagan savdo kunlari ulushi katta; yoki "
        "mezon uchun zarur ma’lumot (masalan, asosiy stavka) saqlanmagan. Bunday qatordagi signallarning "
        "ustuvorligi «past» dan oshmaydi.",
    ),
    RuleDefault(
        "matrix_view",
        "1",
        {"max_window_days": 400},
        "Matritsa oynasi: date_from va date_to orasida eng ko‘pi bilan max_window_days kalendar kuni ko‘rsatiladi "
        "(kattaroq oraliq 422 window_too_long bilan rad etiladi). Signal qoidasi emas, ko‘rinish chegarasi.",
    ),
)
DEFAULTS_BY_ID = {d.rule_id: d for d in DEFAULTS}
RULE_IDS = tuple(DEFAULTS_BY_ID)


@dataclass(frozen=True)
class RuleSet:
    """The active version of every rule. Unknown or missing params fall back to the default of that version."""

    rules: dict[str, MonitoringRule]

    def version(self, rule_id: str) -> str:
        return self.rules[rule_id].version

    def p(self, rule_id: str, name: str) -> Any:
        params = self.rules[rule_id].params
        return params[name] if name in params else DEFAULTS_BY_ID[rule_id].params[name]

    def f(self, rule_id: str, name: str) -> float:
        return float(self.p(rule_id, name))

    def i(self, rule_id: str, name: str) -> int:
        return int(self.p(rule_id, name))

    def mode(self) -> EpisodeMode:
        value = str(self.p("price_episode", "mode"))
        return cast(EpisodeMode, value) if value in EPISODE_MODES else "strict"

    def tag(self, rule_id: str) -> str:
        return f"{rule_id} v{self.version(rule_id)}"

    def versions(self) -> dict[str, str]:
        return {k: v.version for k, v in sorted(self.rules.items())}

    def as_list(self) -> list[MonitoringRule]:
        return [self.rules[r] for r in RULE_IDS if r in self.rules]

    def legal_basis(self, rule_id: str) -> str | None:
        return self.rules[rule_id].legal_basis


def persistent_condition(rules: RuleSet, increases: int, cumulative_pct: float) -> bool:
    """persistent_price_increase: at least min_increases increases AND R >= min_cumulative_pct. The same test decides
    the signal and the red consecutive_increase cells, so every red cell belongs to a persistent signal's episode."""
    rid = "persistent_price_increase"
    return increases >= rules.i(rid, "min_increases") and cumulative_pct >= rules.f(rid, "min_cumulative_pct")


def default_rules() -> RuleSet:
    return RuleSet(
        {
            d.rule_id: MonitoringRule(
                rule_id=d.rule_id,
                version=d.version,
                params=dict(d.params),
                description_uz=d.description_uz,
                legal_basis=d.legal_basis,
                active=True,
            )
            for d in DEFAULTS
        }
    )


def _version_used(conn: Connection, rule_id: str, version: str) -> bool:
    """Whether a stored surveillance run recorded this rule version (its params are then immutable)."""
    runs = ana.screening_runs
    used = conn.execute(
        select(func.count())
        .select_from(runs)
        .where(runs.c.method_id == METHOD_ID, runs.c.params["rule_versions"][rule_id].astext == version)
    ).scalar_one()
    return bool(used)


def seed_default_rules(conn: Connection) -> int:
    """Insert the code's default version of every rule when absent and activate it when no version is active or only
    an older seeded default is.

    A stored default version whose params differ from the code's default is refreshed only while no run has recorded
    that version; once a run used it, it stays as stored (a change then needs a new version)."""
    inserted = 0
    for d in DEFAULTS:
        stored = conn.execute(
            select(
                ana.monitoring_rules.c.params,
                ana.monitoring_rules.c.description_uz,
                ana.monitoring_rules.c.legal_basis,
            ).where(ana.monitoring_rules.c.rule_id == d.rule_id, ana.monitoring_rules.c.version == d.version)
        ).first()
        if (
            stored is not None
            and (dict(stored.params), stored.description_uz, stored.legal_basis)
            != (d.params, d.description_uz, d.legal_basis)
            and not _version_used(conn, d.rule_id, d.version)
        ):
            conn.execute(
                ana.monitoring_rules.update()
                .where(
                    ana.monitoring_rules.c.rule_id == d.rule_id, ana.monitoring_rules.c.version == d.version
                )
                .values(params=d.params, description_uz=d.description_uz, legal_basis=d.legal_basis)
            )
        result = conn.execute(
            insert(ana.monitoring_rules)
            .values(
                rule_id=d.rule_id,
                version=d.version,
                params=d.params,
                legal_basis=d.legal_basis,
                description_uz=d.description_uz,
                active=False,
            )
            .on_conflict_do_nothing(index_elements=["rule_id", "version"])
            .returning(ana.monitoring_rules.c.rule_id)
        )
        inserted += len(result.all())  # rowcount is -1 when the driver cannot tell; RETURNING counts exactly
        active = conn.execute(
            select(ana.monitoring_rules.c.version, ana.monitoring_rules.c.created_by).where(
                ana.monitoring_rules.c.rule_id == d.rule_id, ana.monitoring_rules.c.active
            )
        ).all()
        # activate the code's default when nothing is active, or when only an older *seeded* default is (created_by
        # NULL); a version an analyst created stays active
        if not active or all(a.created_by is None and a.version != d.version for a in active):
            conn.execute(
                ana.monitoring_rules.update()
                .where(ana.monitoring_rules.c.rule_id == d.rule_id)
                .values(active=ana.monitoring_rules.c.version == d.version)
            )
    return inserted


def load_active_rules(conn: Connection) -> RuleSet:
    """Active versions from ana.monitoring_rules; a rule without a stored active version uses its default."""
    rows = conn.execute(select(ana.monitoring_rules).where(ana.monitoring_rules.c.active)).mappings().all()
    rules = dict(default_rules().rules)
    seen: set[str] = set()
    for row in sorted(rows, key=lambda r: (r["rule_id"], r["created_at"])):
        if row["rule_id"] not in DEFAULTS_BY_ID:
            continue
        seen.add(row["rule_id"])
        rules[row["rule_id"]] = MonitoringRule(
            rule_id=row["rule_id"],
            version=row["version"],
            params=dict(row["params"]),
            description_uz=row["description_uz"],
            legal_basis=row["legal_basis"],
            active=True,
        )
    return RuleSet(rules)


BASE_RATE_ID = "cbu_base_rate"
SHARP_SWING_REQUIREMENT = "sharp_price_swing_30d"


def load_base_rates(conn: Connection) -> RateTable:
    """CBU base-rate history from reg.reference_rates (stored with source and date). Never guessed."""
    rows = conn.execute(
        select(
            reg.reference_rates.c.effective_from,
            reg.reference_rates.c.effective_to,
            reg.reference_rates.c.value,
            reg.reference_rates.c.source_url,
        )
        .where(reg.reference_rates.c.rate_id == BASE_RATE_ID)
        .order_by(reg.reference_rates.c.effective_from)
    ).all()
    return RateTable(tuple((r[0], r[1], float(r[2]), r[3]) for r in rows))


def apply_requirements(conn: Connection, rules: RuleSet) -> RuleSet:
    """A verified reg.monitoring_requirements row for the sharp swing supplies its clause (legal basis) and window."""
    row = (
        conn.execute(
            select(reg.monitoring_requirements.c.clause, reg.monitoring_requirements.c.parameters)
            .where(
                reg.monitoring_requirements.c.code == SHARP_SWING_REQUIREMENT,
                reg.monitoring_requirements.c.status == "verified_from_source",
            )
            .order_by(reg.monitoring_requirements.c.created_at.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    if row is None:
        return rules
    current = rules.rules["sharp_price_swing"]
    params = dict(current.params)
    window = (row["parameters"] or {}).get("window_days")
    if isinstance(window, int) and window > 0:
        params["window_days"] = window
    updated = current.model_copy(update={"legal_basis": row["clause"], "params": params})
    return RuleSet({**rules.rules, "sharp_price_swing": updated})


def list_rules(conn: Connection) -> list[MonitoringRule]:
    """Every stored version (active first), or the defaults when nothing is stored yet."""
    rows = (
        conn.execute(
            select(ana.monitoring_rules).order_by(
                ana.monitoring_rules.c.rule_id,
                ana.monitoring_rules.c.active.desc(),
                ana.monitoring_rules.c.version,
            )
        )
        .mappings()
        .all()
    )
    if not rows:
        return default_rules().as_list()
    return [
        MonitoringRule(
            rule_id=r["rule_id"],
            version=r["version"],
            params=dict(r["params"]),
            description_uz=r["description_uz"],
            legal_basis=r["legal_basis"],
            active=bool(r["active"]),
        )
        for r in rows
    ]


FLAG_TONES: dict[CellFlag, Literal["neutral", "flag"]] = {
    "increase": "neutral",
    "decrease": "neutral",
    "unchanged": "neutral",
    "below_min_move": "neutral",
    "episode_start": "neutral",
    "episode": "neutral",
    "consecutive_increase": "flag",
    "sudden_increase": "flag",
    "sharp_price_swing": "flag",
    "scale_break": "neutral",  # a data issue, not a monitoring condition: never red
    "data_conflict": "neutral",
}


def legend(
    rules: RuleSet, mode: EpisodeMode, min_move_pct: float, base_rate_available: bool
) -> list[LegendItem]:
    """Each flag with its exact condition and rule version. Red (tone=flag) only for documented conditions."""
    ep = rules.tag("price_episode")
    move = f"|r| ≥ {min_move_pct:g} %" if min_move_pct > 0 else "r ≠ 0"
    items: list[tuple[CellFlag, str, str, str | None]] = [
        (
            "increase",
            "Narx oshdi",
            f"r > 0 va {move}; r = 100 × (P_t / P_oldingi − 1), oldingi kuzatilgan savdo kuniga nisbatan",
            None,
        ),
        ("decrease", "Narx pasaydi", f"r < 0 va {move}", None),
        (
            "unchanged",
            "Narx o‘zgarmadi",
            "P_t = P_oldingi (ikkalasi ham kuzatilgan); kuzatilmagan kun bu belgini olmaydi",
            None,
        ),
        (
            "below_min_move",
            "Ahamiyatsiz o‘zgarish",
            (
                f"0 < |r| < {min_move_pct:g} % (eng kichik siljish chegarasi, {ep}); aniq o‘zgarish katakda "
                "ko‘rsatiladi, o‘sish yoki epizod hisoblanmaydi. Chegara 0 qilinsa, har qanday o‘zgarish hisobga "
                "olinadi (xom jadval)"
                if min_move_pct > 0
                else f"chegara 0 ({ep}): har qanday o‘zgarish o‘sish yoki pasayish hisoblanadi (xom jadval); bu belgi "
                "qo‘yilmaydi"
            ),
            None,
        ),
        (
            "episode_start",
            "O‘sish epizodi boshlandi",
            f"oxirgi o‘smagan kundan keyingi birinchi o‘sish; rejim {MODE_LABEL_UZ[mode]} ({ep})",
            None,
        ),
        (
            "episode",
            "O‘sish epizodi ichida",
            f"epizod boshidan oxirgi o‘sishgacha; rejim {MODE_LABEL_UZ[mode]}, eng ko‘p {rules.i('price_episode', 'max_gap_trading_days')} "
            f"kuzatilmagan savdo kuni ({ep})",
            None,
        ),
        (
            "consecutive_increase",
            "Ketma-ket o‘sishlar",
            f"epizoddagi o‘sishlar soni ≥ {rules.i('persistent_price_increase', 'min_increases')} va epizod o‘sishi "
            f"R ≥ {rules.f('persistent_price_increase', 'min_cumulative_pct'):g} % — doimiy o‘sish signali sharti "
            f"({rules.tag('persistent_price_increase')}, rejim {MODE_LABEL_UZ[mode]}); kichikroq epizodlar qizil emas",
            None,
        ),
        (
            "sudden_increase",
            "Keskin o‘sish",
            f"r ≥ {rules.f('sudden_price_increase', 'min_change_pct'):g} %, oraliqda ko‘pi bilan "
            f"{rules.i('sudden_price_increase', 'max_gap_trading_days')} kuzatilmagan savdo kuni "
            f"({rules.tag('sudden_price_increase')})",
            None,
        ),
        (
            "sharp_price_swing",
            "Narxlarning keskin o‘zgarishi (716-son qaror Nizomi mezoni)",
            (
                f"{rules.i('sharp_price_swing', 'window_days')} kunlik o‘sish ≥ shu kuni amalda bo‘lgan Markaziy "
                f"bank asosiy stavkasi ({rules.tag('sharp_price_swing')}); faqat B reyestri (1-ilova) tovarlari va "
                f"kuzatilgan ma’lumotlarda baholanadi. {APPLICATION_716_UZ}"
                + ("" if base_rate_available else " Asosiy stavka saqlanmagan: mezon hisoblanmadi.")
            ),
            rules.legal_basis("sharp_price_swing") or LEGAL_BASIS_716,
        ),
        (
            "scale_break",
            "Ma’lumot muammosi: narx miqyosi uzilishi",
            f"P_t ≥ {rules.f('price_data_guard', 'max_ratio'):g} × P_oldingi yoki P_t ≤ P_oldingi / "
            f"{rules.f('price_data_guard', 'max_ratio'):g} ({rules.tag('price_data_guard')}): birlik yoki shartnoma "
            "aralashgan bo‘lishi mumkin; narx o‘zgarishi sifatida ko‘rsatilmaydi, epizod va signalga kirmaydi",
            None,
        ),
        (
            "data_conflict",
            "Ma’lumot ziddiyati",
            f"bir kunda shu qatorda bir nechta har xil narx ({rules.tag('price_data_guard')}); kun narxi olinmaydi, "
            "qatorlar tekshiruv uchun ko‘rsatiladi",
            None,
        ),
    ]
    return [
        LegendItem(
            flag=flag, tone=FLAG_TONES[flag], meaning_uz=meaning, condition=condition, legal_basis=basis
        )
        for flag, meaning, condition, basis in items
    ]
