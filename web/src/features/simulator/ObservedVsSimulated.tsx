/**
 * Observed against simulated (directive 11 §16, the lead's ruling: a linked pair, never simulated lines on an observed
 * chart). Above, the observed monthly price the run's calibration took its price level from; below, the run's
 * baseline and scenario with the scenario's replicate band (2,5–97,5%). Each PriceChart states its own source,
 * frequency and unit, and the calibration's verdict on the current snapshot heads them (decision 13).
 */
import { problemMessage } from "../../api/client";
import { PriceChart, type PriceSeries } from "../../charts/PriceChart";
import { ErrorState, Notice, Skeleton } from "../../design-system/components";
import { DataClassBadge } from "../shared/DataClassBadge";
import { useObservedSeries } from "./api";
import {
  columnOf,
  observedSourceOf,
  pointsOf,
  STANDING_UZ,
  summaryOf,
  tableOf,
  type CalibrationStanding,
} from "./model";
import type { AnalyticResult, CalibrationRun, Freq, RunList } from "./types";
import styles from "./Simulator.module.css";

interface Props {
  run: RunList;
  calibration: CalibrationRun | null;
  standing: CalibrationStanding;
  scenario: AnalyticResult | undefined;
  baseline: AnalyticResult | null;
  product: string | null;
  freq: Freq;
}

export function ObservedVsSimulated({
  run,
  calibration,
  standing,
  scenario,
  baseline,
  product,
  freq,
}: Props) {
  const source = observedSourceOf(run, calibration);
  const observed = useObservedSeries(source);
  const verdict =
    run.calibration_admissibility?.label_uz ??
    (standing === "assumptions"
      ? "Boshlang‘ich farazlar — kalibrlanmagan"
      : `Kalibrlash: ${STANDING_UZ[standing]}`);
  const name = product ?? "mahsulot";

  const sPaths = tableOf(scenario, "price_paths");
  const bPaths = baseline ? tableOf(baseline, "price_paths") : undefined;
  const runUnit = summaryOf(run).unit;
  const unit =
    typeof runUnit === "string"
      ? runUnit
      : (sPaths && columnOf(sPaths, "price_wavg")?.unit) || null;
  const simulated: PriceSeries[] = sPaths
    ? [
        {
          id: "scenario",
          label: "Ssenariy",
          role: "scenario",
          points: pointsOf(sPaths, "period", "price_wavg", product),
        },
        ...(bPaths
          ? [
              {
                id: "baseline",
                label: "Bazaviy",
                role: "comparison" as const,
                points: pointsOf(bPaths, "period", "price_wavg", product),
              },
            ]
          : []),
        {
          id: "lo",
          label: "Oraliq 2,5%",
          role: "expected",
          points: pointsOf(sPaths, "period", "price_wavg_lo", product),
        },
        {
          id: "hi",
          label: "Oraliq 97,5%",
          role: "expected",
          points: pointsOf(sPaths, "period", "price_wavg_hi", product),
        },
      ]
    : [];

  const series = tableOf(observed.data, "series");
  const observedPoints = pointsOf(series, "period", "value");
  let observedView;
  if (!source) {
    observedView = (
      <Notice tone="info" live="off" title="Kuzatilgan narx qatori yo‘q">
        Bu hisobning kalibrlashi kuzatilgan narx darajasi manbasini qayd
        etmagan: taqqoslash uchun qator olinmaydi.
      </Notice>
    );
  } else if (observed.isError) {
    observedView = (
      <ErrorState
        description={problemMessage(observed.error)}
        onRetry={() => void observed.refetch()}
        headingLevel={3}
      />
    );
  } else if (!observed.data) {
    observedView = <Skeleton shape="block" height="18rem" />;
  } else if (observedPoints.every((p) => p.value === null)) {
    observedView = (
      <Notice tone="info" live="off" title="Kuzatilgan narx qatori bo‘sh">
        Manba bu mahsulot uchun oylik o‘rtacha bozor narxini bermadi.
      </Notice>
    );
  } else {
    observedView = (
      <div className={styles.stack}>
        <div>
          <DataClassBadge value={observed.data.context?.provenance} size="sm" />
        </div>
        <PriceChart
          title={`Kuzatilgan: ${series?.title_uz || source.product_key} · oylik`}
          series={[
            {
              id: "observed",
              label: "Kuzatilgan narx",
              role: "primary",
              points: observedPoints,
            },
          ]}
          unit={(series && columnOf(series, "value")?.unit) || null}
          disclosure={{
            source: observed.data.context?.dataset_label || source.dataset_id,
            frequency: "oylik",
          }}
          height={220}
        />
      </div>
    );
  }

  return (
    <div className={styles.stackLg}>
      <p className={styles.note}>
        <strong>Kalibrlash holati:</strong> {verdict}
      </p>
      {observedView}
      {sPaths ? (
        <div className={styles.stack}>
          <div>
            <DataClassBadge value={run.data_class} size="sm" />
          </div>
          <PriceChart
            title={`Simulyatsiya: ${name} · bazaviy va ssenariy (o‘rtacha, ssenariy oralig‘i 2,5–97,5%)`}
            pointNoun="davr (simulyatsiya)"
            series={simulated}
            unit={unit}
            disclosure={{
              source:
                "Simulyatsiya dvigateli: model hisoblagan holatlar — kuzatuv emas",
              frequency: freq === "week" ? "haftalik" : "kunlik",
            }}
            height={260}
          />
        </div>
      ) : (
        <Skeleton shape="block" height="20rem" />
      )}
    </div>
  );
}
