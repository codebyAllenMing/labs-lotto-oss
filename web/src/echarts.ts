// ECharts 按需匯入：新增圖表類型時在這裡註冊
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart, HeatmapChart, LineChart, PieChart, ScatterChart, BoxplotChart, RadarChart } from 'echarts/charts'
import {
  CalendarComponent, DatasetComponent, DataZoomComponent, GridComponent, LegendComponent, MarkAreaComponent,
  MarkLineComponent, MarkPointComponent, RadarComponent, TitleComponent, ToolboxComponent, TooltipComponent,
  TransformComponent, VisualMapComponent,
} from 'echarts/components'
import { LabelLayout } from 'echarts/features'

use([
  CanvasRenderer,
  BarChart, LineChart, ScatterChart, HeatmapChart, PieChart, BoxplotChart, RadarChart,
  CalendarComponent, DatasetComponent, TransformComponent, GridComponent, TooltipComponent, LegendComponent, TitleComponent,
  DataZoomComponent, VisualMapComponent, MarkLineComponent, MarkAreaComponent, MarkPointComponent, ToolboxComponent, RadarComponent,
  LabelLayout,
])
