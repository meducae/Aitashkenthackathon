/**
 * Modular ECharts build: only the chart types and components the product uses are bundled.
 * Add a type here before using it in an option; nothing else imports 'echarts' directly.
 */
import { BarChart, BoxplotChart, GraphChart, HeatmapChart, LineChart, MapChart, ScatterChart } from 'echarts/charts'
import {
  AriaComponent,
  AxisPointerComponent,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkAreaComponent,
  MarkLineComponent,
  MarkPointComponent,
  TooltipComponent,
  VisualMapComponent,
} from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer, SVGRenderer } from 'echarts/renderers'

echarts.use([
  LineChart,
  BarChart,
  BoxplotChart,
  ScatterChart,
  HeatmapChart,
  MapChart,
  GraphChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  MarkLineComponent,
  MarkAreaComponent,
  MarkPointComponent,
  VisualMapComponent,
  AxisPointerComponent,
  AriaComponent,
  CanvasRenderer,
  SVGRenderer,
])

export { echarts }
export type { EChartsCoreOption as ChartOption, ECharts } from 'echarts/core'

/** Component types whose old instances must not survive an update that no longer lists them (see <Chart>). */
export const REPLACE_MERGE = ['series', 'xAxis', 'yAxis', 'dataZoom', 'visualMap'] as const
