import './styles.css';
import {
  App,
  applyDocumentTheme,
  applyHostFonts,
  applyHostStyleVariables,
  type McpUiHostContext,
} from '@modelcontextprotocol/ext-apps';
import {
  AreaSeries,
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type Logical,
  type LogicalRange,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import {
  ChartDrawingManager,
  type AgentAnnotationsPayload,
  type IctStructurePayload,
} from './drawings';

interface CandleBar {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

interface TimeValue {
  time: number;
  value: number;
}

interface SupertrendPoint extends TimeValue {
  direction: number;
}

interface MacdPoint {
  time: number;
  macd: number;
  signal: number | null;
  histogram: number | null;
}

interface SmartMoneyPoint {
  time: number;
  banker: number;
  hot_money: number;
  retail: number;
}

interface SmartMoneySummary {
  consensus: string;
  composite_score: number;
  composite_verdict: string;
  banker: number | null;
  hot_money: number | null;
  retail: number | null;
  mcdx_signal: string;
  oscillator: number | null;
  oscillator_state: string;
}

interface BacktestSummary {
  strategy: string;
  strategy_label: string;
  period: string;
  interval: string;
  total_trades: number;
  win_rate_pct: number;
  total_return_pct: number;
  buy_and_hold_return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  profit_factor: number;
}

interface BacktestMarker {
  time: number;
  position: 'aboveBar' | 'belowBar';
  shape: 'arrowUp' | 'arrowDown';
  color: string;
  text: string;
  side: 'BUY' | 'SELL';
  price: number;
  pnl_pct?: number;
}

interface FiveQuestions {
  what_just_happened: string;
  whos_in_control: string;
  what_levels_matter: string;
  what_could_happen_next: string;
  where_do_we_stand: string;
}

interface ChartPayload {
  ok: boolean;
  error?: { message?: string } | string;
  symbol: string;
  display_symbol: string;
  exchange: string | null;
  currency: string;
  data_source?: string;
  source_mode?: string;
  interval: string;
  period: string;
  requested_period: string;
  precision: number;
  active_indicators: string[];
  active_strategy: string | null;
  notes: string[];
  meta: {
    price: number;
    previous_close: number;
    change: number;
    change_pct: number;
    high_period: number;
    low_period: number;
    volume_last: number;
    market_state: string;
    bar_count: number;
    as_of_utc: string;
    bid?: number;
    ask?: number;
  };
  candles: CandleBar[];
  overlays: {
    ema20?: TimeValue[];
    ema50?: TimeValue[];
    sma200?: TimeValue[];
    bollinger?: {
      upper: TimeValue[];
      middle: TimeValue[];
      lower: TimeValue[];
    };
    supertrend?: SupertrendPoint[];
    donchian?: {
      upper: TimeValue[];
      lower: TimeValue[];
    };
  };
  oscillators: {
    rsi?: TimeValue[];
    macd?: MacdPoint[];
    smart_money?: {
      series: SmartMoneyPoint[];
      summary: SmartMoneySummary;
    };
  };
  backtest: {
    summary: BacktestSummary;
    markers: BacktestMarker[];
    equity_curve: TimeValue[];
  } | null;
  ict_structure?: IctStructurePayload | null;
  five_questions?: FiveQuestions | null;
  agent_annotations?: AgentAnnotationsPayload | null;
}

interface WatchQuote {
  display_symbol: string;
  symbol: string;
  price?: number;
  change_pct?: number;
  currency?: string;
  error?: string;
}

interface CompareRow {
  source: string;
  kind: string;
  price: number;
  delta_bps?: number;
  status?: string;
}

type SubPaneMode = 'rsi' | 'macd' | 'smart_money' | 'equity';

const INTERVALS = ['5m', '15m', '1h', '4h', '1d', '1wk'] as const;
const PERIODS = ['5d', '1mo', '3mo', '6mo', '1y', '2y'] as const;
const OVERLAY_DEFS = [
  { id: 'ema20', label: 'EMA 20' },
  { id: 'ema50', label: 'EMA 50' },
  { id: 'sma200', label: 'SMA 200' },
  { id: 'bollinger', label: 'BB' },
  { id: 'supertrend', label: 'Supertrend' },
  { id: 'donchian', label: 'Donchian' },
  { id: 'ict', label: 'ICT' },
  { id: 'pd_ote', label: 'P/D OTE' },
  { id: 'sessions', label: 'Killzones' },
  { id: 'macros', label: 'Macros' },
  { id: 'auto_setup', label: 'A+ Setup' },
  { id: 'brackets', label: 'All Brackets' },
] as const;
const PANE_DEFS: ReadonlyArray<{ id: SubPaneMode; label: string }> = [
  { id: 'rsi', label: 'RSI 14' },
  { id: 'macd', label: 'MACD' },
  { id: 'smart_money', label: 'Smart Money' },
  { id: 'equity', label: 'Equity' },
];
const WATCHLIST_DEFAULT = ['BTC-USD', 'XAUUSD', 'ETH-USD', 'EURUSD=X', 'NVDA', 'AAPL', 'SPY'];

const state = {
  symbol: 'BTC-USD',
  interval: '1d',
  period: '6mo',
  source: 'auto',
  overlays: new Set<string>(['ema20', 'ema50', 'volume', 'ict', 'pd_ote', 'sessions', 'auto_setup']),
  pane: 'rsi' as SubPaneMode,
  strategy: '',
  showFiveQ: false,
  payload: null as ChartPayload | null,
  quotes: new Map<string, WatchQuote>(),
  theme: 'dark' as 'dark' | 'light',
  connected: false,
  isSyncingRange: false,
};

const els = {
  symbolForm: document.getElementById('symbol-form') as HTMLFormElement,
  symbolInput: document.getElementById('symbol-input') as HTMLInputElement,
  quoteSymbol: document.getElementById('quote-symbol') as HTMLElement,
  quoteMetaBadge: document.getElementById('quote-meta-badge') as HTMLElement,
  quotePrice: document.getElementById('quote-price') as HTMLElement,
  quoteChange: document.getElementById('quote-change') as HTMLElement,
  fiveQBtn: document.getElementById('five-q-btn') as HTMLButtonElement,
  fiveQPanel: document.getElementById('five-q-panel') as HTMLElement,
  focusBtn: document.getElementById('focus-btn') as HTMLButtonElement,
  fitBtn: document.getElementById('fit-btn') as HTMLButtonElement,
  attachBtn: document.getElementById('attach-btn') as HTMLButtonElement,
  askBtn: document.getElementById('ask-btn') as HTMLButtonElement,
  drawToolbar: document.getElementById('draw-toolbar') as HTMLElement,
  mainPane: document.getElementById('main-pane') as HTMLElement,
  watchlistStrip: document.getElementById('watchlist-strip') as HTMLElement,
  intervalPills: document.getElementById('interval-pills') as HTMLElement,
  periodPills: document.getElementById('period-pills') as HTMLElement,
  overlayPills: document.getElementById('overlay-pills') as HTMLElement,
  panePills: document.getElementById('pane-pills') as HTMLElement,
  strategySelect: document.getElementById('strategy-select') as HTMLSelectElement,
  sourceSelect: document.getElementById('source-select') as HTMLSelectElement,
  compareStrip: document.getElementById('compare-strip') as HTMLElement,
  noticeBar: document.getElementById('notice-bar') as HTMLElement,
  noticeText: document.getElementById('notice-text') as HTMLElement,
  noticeClose: document.getElementById('notice-close') as HTMLButtonElement,
  btStrip: document.getElementById('bt-strip') as HTMLElement,
  mainLegend: document.getElementById('main-legend') as HTMLElement,
  mainChartHost: document.getElementById('main-chart') as HTMLElement,
  subPane: document.getElementById('sub-pane') as HTMLElement,
  subLegend: document.getElementById('sub-legend') as HTMLElement,
  subChartHost: document.getElementById('sub-chart') as HTMLElement,
  loadingOverlay: document.getElementById('loading-overlay') as HTMLElement,
  loadingText: document.getElementById('loading-text') as HTMLElement,
  errorOverlay: document.getElementById('error-overlay') as HTMLElement,
};

let mainChart: IChartApi | null = null;
let subChart: IChartApi | null = null;
let candleSeries: ISeriesApi<'Candlestick'> | null = null;
let volumeSeries: ISeriesApi<'Histogram'> | null = null;
let markersPlugin: ISeriesMarkersPluginApi<Time> | null = null;
let overlaySeriesList: ISeriesApi<'Line'>[] = [];
let subSeriesList: ISeriesApi<'Line' | 'Histogram' | 'Area'>[] = [];

const drawingManager = new ChartDrawingManager({
  paneEl: els.mainPane,
  toolbarEl: els.drawToolbar,
  getChart: () => mainChart,
  getSeries: () => candleSeries,
  getCandles: () => state.payload?.candles ?? [],
  getPrecision: () => state.payload?.precision ?? 2,
  getTheme: () => state.theme,
});

const paneResizeObserver = new ResizeObserver(() => {
  drawingManager.resize();
});
paneResizeObserver.observe(els.mainPane);

const app = new App({ name: 'TradingMCP Chart', version: '1.4.0' }, {});

function chartPalette(theme: 'dark' | 'light') {
  const isLight = theme === 'light';
  return {
    bg: isLight ? '#ffffff' : '#111317',
    text: isLight ? '#4b5563' : '#9ea6b4',
    grid: isLight ? 'rgba(0, 0, 0, 0.025)' : 'rgba(255, 255, 255, 0.035)',
    border: isLight ? '#dde2ea' : '#2a2f3a',
    crosshair: isLight ? 'rgba(20, 23, 28, 0.25)' : 'rgba(241, 243, 245, 0.25)',
  };
}

function candleStyleFor(theme: 'dark' | 'light') {
  if (theme === 'light') {
    return {
      upColor: '#37a652',
      downColor: '#22262e',
      borderVisible: true,
      borderUpColor: '#22262e',
      borderDownColor: '#22262e',
      wickUpColor: '#22262e',
      wickDownColor: '#22262e',
    };
  }
  return {
    upColor: '#26a69a',
    downColor: '#ef5350',
    borderVisible: false,
    borderUpColor: '#26a69a',
    borderDownColor: '#ef5350',
    wickUpColor: '#26a69a',
    wickDownColor: '#ef5350',
  };
}

function buildChartOptions(theme: 'dark' | 'light', showTimeAxis: boolean) {
  const pal = chartPalette(theme);
  return {
    autoSize: true,
    layout: {
      background: { type: ColorType.Solid, color: pal.bg },
      textColor: pal.text,
      fontSize: 11,
    },
    grid: {
      vertLines: { color: pal.grid },
      horzLines: { color: pal.grid },
    },
    crosshair: {
      mode: CrosshairMode.Normal,
      vertLine: { color: pal.crosshair, width: 1 as const, style: LineStyle.Dashed },
      horzLine: { color: pal.crosshair, width: 1 as const, style: LineStyle.Dashed },
    },
    rightPriceScale: {
      borderColor: pal.border,
      scaleMargins: { top: 0.1, bottom: 0.16 },
    },
    timeScale: {
      visible: showTimeAxis,
      borderColor: pal.border,
      timeVisible: true,
      secondsVisible: false,
      rightOffset: 18,
      barSpacing: 7,
    },
    localization: {
      priceFormatter: (price: number) => {
        const prec = state.payload?.precision ?? 2;
        return price.toFixed(prec);
      },
    },
  };
}

function initCharts() {
  if (!mainChart) {
    mainChart = createChart(els.mainChartHost, buildChartOptions(state.theme, false));
    candleSeries = mainChart.addSeries(CandlestickSeries, candleStyleFor(state.theme));
    volumeSeries = mainChart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: '',
      lastValueVisible: false,
      priceLineVisible: false,
    });
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    });
    markersPlugin = createSeriesMarkers(candleSeries, []);

    mainChart.subscribeCrosshairMove((param) => {
      if (!state.payload || !candleSeries) return;
      if (!param.time) {
        updateMainLegend(state.payload.candles[state.payload.candles.length - 1]);
        return;
      }
      const data = param.seriesData.get(candleSeries) as
        | { open: number; high: number; low: number; close: number }
        | undefined;
      if (data) {
        const match = state.payload.candles.find((c) => c.time === Number(param.time));
        updateMainLegend({
          time: Number(param.time),
          open: data.open,
          high: data.high,
          low: data.low,
          close: data.close,
          volume: match?.volume ?? 0,
        });
      }
    });
  }

  if (!subChart) {
    subChart = createChart(els.subChartHost, {
      ...buildChartOptions(state.theme, true),
      rightPriceScale: {
        borderColor: chartPalette(state.theme).border,
        scaleMargins: { top: 0.12, bottom: 0.1 },
      },
    });
  }

  mainChart.timeScale().subscribeVisibleLogicalRangeChange((range: LogicalRange | null) => {
    drawingManager.scheduleDraw();
    if (state.isSyncingRange || !range || !subChart) return;
    state.isSyncingRange = true;
    try {
      subChart.timeScale().setVisibleLogicalRange(range);
    } finally {
      state.isSyncingRange = false;
    }
  });

  subChart.timeScale().subscribeVisibleLogicalRangeChange((range: LogicalRange | null) => {
    drawingManager.scheduleDraw();
    if (state.isSyncingRange || !range || !mainChart) return;
    state.isSyncingRange = true;
    try {
      mainChart.timeScale().setVisibleLogicalRange(range);
    } finally {
      state.isSyncingRange = false;
    }
  });
}

function applyThemeToCharts(theme: 'dark' | 'light') {
  state.theme = theme;
  document.documentElement.setAttribute('data-theme', theme);
  if (mainChart) {
    mainChart.applyOptions(buildChartOptions(theme, false));
  }
  if (candleSeries) {
    candleSeries.applyOptions(candleStyleFor(theme));
  }
  if (subChart) {
    subChart.applyOptions({
      ...buildChartOptions(theme, true),
      rightPriceScale: {
        borderColor: chartPalette(theme).border,
        scaleMargins: { top: 0.12, bottom: 0.1 },
      },
    });
  }
}

function applyHostContext(ctx?: McpUiHostContext) {
  if (!ctx) return;
  if (ctx.theme) {
    applyDocumentTheme(ctx.theme);
    applyThemeToCharts(ctx.theme === 'light' ? 'light' : 'dark');
  }
  if (ctx.styles?.variables) {
    applyHostStyleVariables(ctx.styles.variables);
  }
  if (ctx.styles?.css?.fonts) {
    applyHostFonts(ctx.styles.css.fonts);
  }
}

function syncCapabilityButtons() {
  const caps = app.getHostCapabilities();
  els.attachBtn.classList.toggle('hidden', !caps?.updateModelContext);
  els.askBtn.classList.toggle('hidden', !caps?.message);
}

function formatPrice(val: number, precision: number): string {
  return val.toLocaleString('en-US', {
    minimumFractionDigits: precision,
    maximumFractionDigits: precision,
  });
}

function formatCompactVolume(vol: number): string {
  if (!vol) return '0';
  if (vol >= 1e9) return `${(vol / 1e9).toFixed(2)}B`;
  if (vol >= 1e6) return `${(vol / 1e6).toFixed(2)}M`;
  if (vol >= 1e3) return `${(vol / 1e3).toFixed(1)}K`;
  return String(Math.round(vol));
}

function updateMainLegend(bar?: CandleBar) {
  if (!state.payload || !bar) {
    els.mainLegend.textContent = '';
    return;
  }
  const p = state.payload.precision;
  const parts = [
    `<span class="legend-item">O <strong>${bar.open.toFixed(p)}</strong></span>`,
    `<span class="legend-item">H <strong>${bar.high.toFixed(p)}</strong></span>`,
    `<span class="legend-item">L <strong>${bar.low.toFixed(p)}</strong></span>`,
    `<span class="legend-item">C <strong>${bar.close.toFixed(p)}</strong></span>`,
    `<span class="legend-item">Vol <strong>${formatCompactVolume(bar.volume)}</strong></span>`,
  ];
  if (state.payload.meta.bid !== undefined && state.payload.meta.ask !== undefined) {
    parts.push(
      `<span class="legend-item">Bid/Ask <strong>${state.payload.meta.bid.toFixed(p)} / ${state.payload.meta.ask.toFixed(p)}</strong></span>`,
    );
  }
  els.mainLegend.innerHTML = parts.join('');
}

function clearSeriesList(chart: IChartApi | null, list: ISeriesApi<'Line' | 'Histogram' | 'Area'>[]) {
  if (!chart) return;
  for (const s of list) {
    try {
      chart.removeSeries(s);
    } catch {
      // ignore stale series
    }
  }
  list.length = 0;
}

function updateBracketsKpiStrip(payload: ChartPayload | null) {
  if (!payload) return;
  if (payload.backtest) return;
  const hb = payload.ict_structure?.historical_brackets;
  if (!state.overlays.has('brackets') || !hb || !hb.summary || hb.summary.total === 0) {
    els.btStrip.classList.add('hidden');
    return;
  }
  const s = hb.summary;
  const holdCls = s.hold_total_r >= 0 ? 'up' : 'down';
  const beCls = s.be_after_tp1_total_r >= 0 ? 'up' : 'down';
  els.btStrip.innerHTML = [
    `<span class="bt-kpi"><span class="k">Real Brackets</span><span class="v">${s.total} (${s.wins}W / ${s.tp1_then_sl}BE / ${s.losses}L / ${s.open} Open)</span></span>`,
    `<span class="bt-kpi"><span class="k">Hold TP2</span><span class="v ${holdCls}">${s.hold_total_r >= 0 ? '+' : ''}${s.hold_total_r}R (${s.win_rate_hold_pct}% · PF ${s.profit_factor_hold})</span></span>`,
    `<span class="bt-kpi"><span class="k">BE @ TP1</span><span class="v ${beCls}">${s.be_after_tp1_total_r >= 0 ? '+' : ''}${s.be_after_tp1_total_r}R (${s.win_rate_be_pct}% · PF ${s.profit_factor_be})</span></span>`,
  ].join('');
  els.btStrip.classList.remove('hidden');
}

function toUtcData(pts: TimeValue[]) {
  return pts.map((pt) => ({ time: pt.time as UTCTimestamp, value: pt.value }));
}

function focusRecentBars(candles: CandleBar[]) {
  if (!mainChart || candles.length === 0) return;
  const n = candles.length;
  const fromIdx = n > 130 ? n - 120 : -2;
  const toIdx = n > 130 ? n + 18 : n + 16;
  const range: LogicalRange = { from: fromIdx as Logical, to: toIdx as Logical };
  try {
    mainChart.timeScale().setVisibleLogicalRange(range);
    subChart?.timeScale().setVisibleLogicalRange(range);
  } catch {
    mainChart.timeScale().fitContent();
    subChart?.timeScale().fitContent();
  }
}

function renderSubPane(payload: ChartPayload) {
  if (!subChart) return;
  clearSeriesList(subChart, subSeriesList);

  const osc = payload.oscillators || {};
  if (state.pane === 'rsi') {
    const pts = osc.rsi ?? [];
    const rsiLine = subChart.addSeries(LineSeries, {
      color: '#4b8bff',
      lineWidth: 2,
      priceLineVisible: false,
    });
    rsiLine.setData(toUtcData(pts));
    rsiLine.createPriceLine({
      price: 70,
      color: 'rgba(239, 83, 80, 0.45)',
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
    });
    rsiLine.createPriceLine({
      price: 30,
      color: 'rgba(38, 166, 154, 0.45)',
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
    });
    subSeriesList.push(rsiLine);
    const last = pts[pts.length - 1]?.value;
    els.subLegend.innerHTML = `<span class="legend-item">RSI(14) <strong>${last !== undefined ? last.toFixed(2) : '--'}</strong></span>`;
  } else if (state.pane === 'macd') {
    const pts = osc.macd ?? [];
    const hist = subChart.addSeries(HistogramSeries, { priceLineVisible: false });
    hist.setData(
      pts
        .filter((p) => p.histogram !== null)
        .map((p) => ({
          time: p.time as UTCTimestamp,
          value: p.histogram as number,
          color: (p.histogram as number) >= 0 ? 'rgba(38, 166, 154, 0.6)' : 'rgba(239, 83, 80, 0.6)',
        })),
    );
    const macdLine = subChart.addSeries(LineSeries, {
      color: '#4b8bff',
      lineWidth: 1,
      priceLineVisible: false,
    });
    macdLine.setData(pts.map((p) => ({ time: p.time as UTCTimestamp, value: p.macd })));
    const sigLine = subChart.addSeries(LineSeries, {
      color: '#e2a43b',
      lineWidth: 1,
      priceLineVisible: false,
    });
    sigLine.setData(
      pts.filter((p) => p.signal !== null).map((p) => ({ time: p.time as UTCTimestamp, value: p.signal as number })),
    );
    subSeriesList.push(hist, macdLine, sigLine);
    const last = pts[pts.length - 1];
    els.subLegend.innerHTML = last
      ? `<span class="legend-item">MACD <strong>${last.macd.toFixed(payload.precision)}</strong></span>` +
        `<span class="legend-item">Signal <strong>${last.signal !== null ? last.signal.toFixed(payload.precision) : '--'}</strong></span>`
      : '<span class="legend-item">MACD</span>';
  } else if (state.pane === 'smart_money') {
    const sm = osc.smart_money;
    const pts = sm?.series ?? [];
    const banker = subChart.addSeries(HistogramSeries, { priceLineVisible: false });
    banker.setData(
      pts.map((p) => ({
        time: p.time as UTCTimestamp,
        value: p.banker,
        color: p.banker >= 10 ? '#ef5350' : '#4b8bff',
      })),
    );
    const retail = subChart.addSeries(LineSeries, {
      color: '#26a69a',
      lineWidth: 1,
      priceLineVisible: false,
    });
    retail.setData(pts.map((p) => ({ time: p.time as UTCTimestamp, value: p.retail })));
    subSeriesList.push(banker, retail);
    const s = sm?.summary;
    els.subLegend.innerHTML = s
      ? `<span class="legend-item">Smart Money <strong>${s.consensus}</strong></span>` +
        `<span class="legend-item">Composite <strong>${s.composite_score}/100</strong></span>` +
        `<span class="legend-item">Banker <strong>${s.banker ?? '--'}</strong></span>` +
        `<span class="legend-item">Retail <strong>${s.retail ?? '--'}</strong></span>`
      : '<span class="legend-item">Smart Money</span>';
  } else if (state.pane === 'equity') {
    const pts = payload.backtest?.equity_curve ?? [];
    if (pts.length > 0) {
      const area = subChart.addSeries(AreaSeries, {
        lineColor: '#26a69a',
        topColor: 'rgba(38, 166, 154, 0.28)',
        bottomColor: 'rgba(38, 166, 154, 0.02)',
        lineWidth: 2,
        priceLineVisible: false,
      });
      area.setData(toUtcData(pts));
      subSeriesList.push(area);
      const last = pts[pts.length - 1];
      els.subLegend.innerHTML = `<span class="legend-item">Equity Curve <strong>$${last.value.toLocaleString('en-US')}</strong></span>`;
    } else {
      els.subLegend.innerHTML = '<span class="legend-item">Select a Backtest strategy to view equity curve</span>';
    }
  }
}

function renderPayload(payload: ChartPayload) {
  setLoading(false);
  if (!payload || !payload.ok) {
    const errMsg =
      typeof payload?.error === 'string'
        ? payload.error
        : payload?.error?.message || 'Unable to load chart data.';
    showError(errMsg);
    return;
  }

  clearError();
  initCharts();
  state.payload = payload;
  state.symbol = payload.display_symbol || payload.symbol;
  state.interval = payload.interval;
  state.period = payload.period;
  state.source = payload.source_mode || state.source;
  state.strategy = payload.active_strategy || '';

  const syncedOverlays = new Set<string>(['volume']);
  for (const ind of payload.active_indicators || []) {
    if (OVERLAY_DEFS.some((d) => d.id === ind) || ind === 'volume') {
      syncedOverlays.add(ind);
    }
  }
  state.overlays = syncedOverlays;

  if (payload.backtest && state.pane === 'rsi' && !payload.oscillators?.rsi) {
    state.pane = 'equity';
  }

  els.symbolInput.value = state.symbol;
  els.quoteSymbol.textContent =
    payload.display_symbol === payload.symbol
      ? payload.symbol
      : `${payload.display_symbol} (${payload.symbol})`;
  els.quoteMetaBadge.textContent = [payload.data_source || payload.exchange, payload.interval, payload.period]
    .filter(Boolean)
    .join(' · ');
  els.quotePrice.textContent = `${formatPrice(payload.meta.price, payload.precision)} ${payload.currency}`;

  const up = payload.meta.change >= 0;
  const sign = up ? '+' : '';
  els.quoteChange.textContent = `${sign}${payload.meta.change.toFixed(payload.precision)} (${sign}${payload.meta.change_pct.toFixed(2)}%)`;
  els.quoteChange.className = `quote-change ${up ? 'up' : 'down'}`;

  if (payload.notes && payload.notes.length > 0) {
    els.noticeText.textContent = payload.notes.join(' ');
    els.noticeBar.classList.remove('hidden');
  } else {
    els.noticeBar.classList.add('hidden');
  }

  if (payload.backtest) {
    const s = payload.backtest.summary;
    const retCls = s.total_return_pct >= 0 ? 'up' : 'down';
    const bnhCls = s.buy_and_hold_return_pct >= 0 ? 'up' : 'down';
    els.btStrip.innerHTML = [
      `<span class="bt-kpi"><span class="k">Strategy</span><span class="v">${s.strategy_label}</span></span>`,
      `<span class="bt-kpi"><span class="k">Return</span><span class="v ${retCls}">${s.total_return_pct >= 0 ? '+' : ''}${s.total_return_pct}%</span></span>`,
      `<span class="bt-kpi"><span class="k">B&H</span><span class="v ${bnhCls}">${s.buy_and_hold_return_pct >= 0 ? '+' : ''}${s.buy_and_hold_return_pct}%</span></span>`,
      `<span class="bt-kpi"><span class="k">Win</span><span class="v">${s.win_rate_pct}% (${s.total_trades})</span></span>`,
      `<span class="bt-kpi"><span class="k">Sharpe</span><span class="v">${s.sharpe_ratio}</span></span>`,
      `<span class="bt-kpi"><span class="k">Max DD</span><span class="v down">${s.max_drawdown_pct}%</span></span>`,
      `<span class="bt-kpi"><span class="k">PF</span><span class="v">${s.profit_factor}</span></span>`,
    ].join('');
    els.btStrip.classList.remove('hidden');
  } else {
    els.btStrip.classList.add('hidden');
    updateBracketsKpiStrip(payload);
  }

  if (candleSeries && volumeSeries && mainChart) {
    candleSeries.setData(
      payload.candles.map((c) => ({
        time: c.time as UTCTimestamp,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      })),
    );

    volumeSeries.setData(
      payload.candles.map((c) => ({
        time: c.time as UTCTimestamp,
        value: c.volume,
        color: c.close >= c.open ? 'rgba(38, 166, 154, 0.35)' : 'rgba(239, 83, 80, 0.35)',
      })),
    );

    clearSeriesList(mainChart, overlaySeriesList as ISeriesApi<'Line' | 'Histogram' | 'Area'>[]);

    const ov = payload.overlays || {};
    if (ov.ema20 && state.overlays.has('ema20')) {
      const s = mainChart.addSeries(LineSeries, { color: 'rgba(75, 139, 255, 0.72)', lineWidth: 1, priceLineVisible: false });
      s.setData(toUtcData(ov.ema20));
      overlaySeriesList.push(s);
    }
    if (ov.ema50 && state.overlays.has('ema50')) {
      const s = mainChart.addSeries(LineSeries, { color: 'rgba(245, 158, 11, 0.72)', lineWidth: 1, priceLineVisible: false });
      s.setData(toUtcData(ov.ema50));
      overlaySeriesList.push(s);
    }
    if (ov.sma200 && state.overlays.has('sma200')) {
      const s = mainChart.addSeries(LineSeries, { color: '#c084fc', lineWidth: 2, priceLineVisible: false });
      s.setData(toUtcData(ov.sma200));
      overlaySeriesList.push(s);
    }
    if (ov.bollinger && state.overlays.has('bollinger')) {
      const u = mainChart.addSeries(LineSeries, { color: 'rgba(148, 163, 184, 0.7)', lineWidth: 1, priceLineVisible: false });
      const m = mainChart.addSeries(LineSeries, { color: 'rgba(148, 163, 184, 0.45)', lineWidth: 1, lineStyle: LineStyle.Dashed, priceLineVisible: false });
      const l = mainChart.addSeries(LineSeries, { color: 'rgba(148, 163, 184, 0.7)', lineWidth: 1, priceLineVisible: false });
      u.setData(toUtcData(ov.bollinger.upper));
      m.setData(toUtcData(ov.bollinger.middle));
      l.setData(toUtcData(ov.bollinger.lower));
      overlaySeriesList.push(u, m, l);
    }
    if (ov.supertrend && state.overlays.has('supertrend')) {
      const s = mainChart.addSeries(LineSeries, { color: '#22d3ee', lineWidth: 2, priceLineVisible: false });
      s.setData(
        ov.supertrend.map((pt) => ({
          time: pt.time as UTCTimestamp,
          value: pt.value,
          color: pt.direction === 1 ? '#26a69a' : '#ef5350',
        })),
      );
      overlaySeriesList.push(s);
    }
    if (ov.donchian && state.overlays.has('donchian')) {
      const u = mainChart.addSeries(LineSeries, { color: '#38bdf8', lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false });
      const l = mainChart.addSeries(LineSeries, { color: '#38bdf8', lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false });
      u.setData(toUtcData(ov.donchian.upper));
      l.setData(toUtcData(ov.donchian.lower));
      overlaySeriesList.push(u, l);
    }

    if (markersPlugin) {
      const markers: SeriesMarker<Time>[] = (payload.backtest?.markers || []).map((m) => ({
        time: m.time as UTCTimestamp,
        position: m.position,
        shape: m.shape,
        color: m.color,
        text: m.text,
      }));
      markersPlugin.setMarkers(markers);
    }

    renderSubPane(payload);
    focusRecentBars(payload.candles);
    updateMainLegend(payload.candles[payload.candles.length - 1]);
  }

  drawingManager.setIctOverlay(
    payload.ict_structure ?? null,
    state.overlays.has('ict'),
    state.overlays.has('pd_ote'),
    state.overlays.has('sessions'),
    state.overlays.has('auto_setup'),
    state.overlays.has('brackets'),
    state.overlays.has('macros'),
  );
  drawingManager.setAgentAnnotations(payload.agent_annotations ?? null);
  drawingManager.resize();
  requestAnimationFrame(() => drawingManager.scheduleDraw());
  window.setTimeout(() => {
    drawingManager.resize();
    drawingManager.scheduleDraw();
  }, 180);
  renderFiveQuestions(payload);

  renderControls();
  renderWatchlist();
  void loadCrossSourceCompare(payload.display_symbol || payload.symbol, payload.precision);
}

function renderFiveQuestions(payload: ChartPayload | null) {
  const fq = payload?.five_questions;
  els.fiveQBtn.classList.toggle('active', state.showFiveQ);
  if (!state.showFiveQ || !fq) {
    els.fiveQPanel.classList.add('hidden');
    return;
  }
  const rows: Array<[string, string]> = [
    ['1. What Just Happened?', fq.what_just_happened],
    ["2. Who's In Control?", fq.whos_in_control],
    ['3. What Levels Matter?', fq.what_levels_matter],
    ['4. What Could Happen Next?', fq.what_could_happen_next],
    ['5. Where Do We Stand?', fq.where_do_we_stand],
  ];
  const checklist = payload?.ict_structure?.auto_setup?.checklist ?? [];
  const score = payload?.ict_structure?.auto_setup?.score ?? 0;
  const model = payload?.ict_structure?.auto_setup?.model ?? '';
  const clHtml =
    checklist.length > 0
      ? `<div class="fq-subhead"><span>A+ Checklist (${score}/${checklist.length})</span><span class="fq-model">${model}</span></div>` +
        checklist
          .map(
            (c) =>
              `<div class="fq-cl-row"><span class="fq-badge ${c.status === 'PASS' ? 'pass' : 'wait'}">${c.status}</span><span class="fq-cl-lbl">${c.step}. ${c.label}</span><span class="fq-cl-dtl">${c.detail}</span></div>`,
          )
          .join('')
      : '';
  const pbList = (payload?.ict_structure?.historical_brackets?.brackets ?? []).slice(-6).reverse();
  const pbHtml =
    pbList.length > 0
      ? `<div class="fq-subhead"><span>Playbook Brackets (${pbList.length})</span><span class="fq-model">Causal Historical + Live</span></div>` +
        pbList
          .map((b) => {
            const cls = b.outcome === 'WIN' ? 'pass' : b.outcome === 'LOSS' ? 'loss' : 'wait';
            const rTxt =
              b.outcome === 'WIN'
                ? `+${b.hold_r.toFixed(1)}R`
                : b.outcome === 'LOSS'
                  ? '-1.0R'
                  : b.outcome === 'TP1_THEN_SL'
                    ? '+0.5R BE'
                    : `${b.unrealized_r >= 0 ? '+' : ''}${b.unrealized_r.toFixed(1)}R`;
            return `<div class="fq-pb-row"><span class="fq-badge ${cls}">${rTxt}</span><div><strong>${b.model} ${b.side}</strong> @ ${b.entry} (SL ${b.stop} / TP2 ${b.tp2})<div class="fq-pb-f">${b.formula_proof || b.post_mortem}</div></div></div>`;
          })
          .join('')
      : '';
  const header = `<div class="fq-head"><span>5-Question Desk Read</span><button id="fq-close-btn" class="fq-close" type="button" aria-label="Close 5Q">x</button></div>`;
  els.fiveQPanel.innerHTML =
    header +
    rows
      .map(([q, a]) => `<div class="fq-row"><div class="fq-q">${q}</div><div class="fq-a">${a}</div></div>`)
      .join('') +
    clHtml +
    pbHtml;
  document.getElementById('fq-close-btn')?.addEventListener('click', () => {
    state.showFiveQ = false;
    renderFiveQuestions(state.payload);
  });
  els.fiveQPanel.classList.remove('hidden');
}

function activeIndicatorString(): string {
  const set = new Set<string>(state.overlays);
  if (state.pane === 'rsi') set.add('rsi');
  if (state.pane === 'macd') set.add('macd');
  if (state.pane === 'smart_money') set.add('smart_money');
  return Array.from(set).join(',');
}

async function fetchChart(
  overrides?: Partial<{ symbol: string; interval: string; period: string; strategy: string; source: string }>,
) {
  const nextSymbol = (overrides?.symbol ?? state.symbol).trim().toUpperCase() || 'BTC-USD';
  const nextInterval = overrides?.interval ?? state.interval;
  const nextPeriod = overrides?.period ?? state.period;
  const nextStrategy = overrides?.strategy !== undefined ? overrides.strategy : state.strategy;
  const nextSource = overrides?.source ?? state.source;

  state.symbol = nextSymbol;
  state.interval = nextInterval;
  state.period = nextPeriod;
  state.strategy = nextStrategy;
  state.source = nextSource;

  if (!state.connected) return;

  setLoading(true, `Loading ${nextSymbol} (${nextInterval} / ${nextPeriod})...`);
  try {
    const res = await app.callServerTool({
      name: 'app_chart_data',
      arguments: {
        symbol: nextSymbol,
        interval: nextInterval,
        period: nextPeriod,
        indicators: activeIndicatorString(),
        strategy: nextStrategy || undefined,
        source: nextSource,
      },
    });
    if (res.structuredContent) {
      renderPayload(res.structuredContent as unknown as ChartPayload);
    } else {
      setLoading(false);
    }
  } catch (err) {
    setLoading(false);
    showError(err instanceof Error ? err.message : String(err));
  }
}

async function loadCrossSourceCompare(symbol: string, precision: number) {
  if (!state.connected) return;
  try {
    const res = await app.callServerTool({
      name: 'app_cross_source_audit',
      arguments: { symbol },
    });
    const sc = res.structuredContent as { ok?: boolean; sources?: CompareRow[] } | undefined;
    if (!sc?.ok || !Array.isArray(sc.sources) || sc.sources.length === 0) {
      els.compareStrip.classList.add('hidden');
      return;
    }
    els.compareStrip.innerHTML = '';
    for (const row of sc.sources) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'cmp-pill';
      let targetFeed = 'auto';
      if (row.kind === 'BROKER_LIVE' || row.kind === 'BROKER_MARK' || row.kind === 'FAST_TAPE' || row.kind === 'PUBLIC_SPOT') {
        targetFeed = 'broker';
      } else if (row.kind === 'PUBLIC_PERP') {
        targetFeed = 'hyperliquid';
      } else if (row.kind === 'LSE_HISTORICAL') {
        targetFeed = 'lse';
      } else if (row.kind === 'YAHOO_FEED') {
        targetFeed = 'yahoo';
      }
      const bps = Number(row.delta_bps ?? 0);
      const bpsSign = bps >= 0 ? '+' : '';
      const bpsCls = row.status === 'MATCH' ? 'match' : row.status === 'BASIS_OFFSET' ? 'offset' : 'stale';
      const statusSuffix = row.status === 'STALE_HISTORICAL' ? ' (hist)' : '';
      btn.innerHTML =
        `<span class="cmp-name">${row.source}</span>` +
        `<span>${Number(row.price).toFixed(precision)}</span>` +
        `<span class="cmp-bps ${bpsCls}">${bpsSign}${bps.toFixed(1)}bp${statusSuffix}</span>`;
      btn.title = `Switch chart feed to ${targetFeed}`;
      btn.addEventListener('click', () => {
        void fetchChart({ source: targetFeed });
      });
      els.compareStrip.appendChild(btn);
    }
    els.compareStrip.classList.remove('hidden');
  } catch {
    els.compareStrip.classList.add('hidden');
  }
}

async function loadWatchlistQuotes() {
  if (!state.connected) return;
  try {
    const res = await app.callServerTool({
      name: 'app_watchlist_quotes',
      arguments: { symbols: WATCHLIST_DEFAULT },
    });
    const sc = res.structuredContent as { quotes?: WatchQuote[] } | undefined;
    if (sc?.quotes) {
      for (const q of sc.quotes) {
        state.quotes.set(q.display_symbol, q);
      }
      renderWatchlist();
    }
  } catch {
    // Non-fatal; watchlist still works for click switching.
  }
}

function renderWatchlist() {
  els.watchlistStrip.innerHTML = '';
  for (const sym of WATCHLIST_DEFAULT) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `watch-chip ${state.symbol === sym ? 'active' : ''}`;
    const q = state.quotes.get(sym);
    if (q && q.price !== undefined && q.change_pct !== undefined) {
      const cls = q.change_pct >= 0 ? 'up' : 'down';
      const sign = q.change_pct >= 0 ? '+' : '';
      btn.innerHTML = `<span class="chip-sym">${sym}</span><span>${q.price}</span><span class="chip-chg ${cls}">${sign}${q.change_pct.toFixed(2)}%</span>`;
    } else {
      btn.innerHTML = `<span class="chip-sym">${sym}</span>`;
    }
    btn.addEventListener('click', () => {
      void fetchChart({ symbol: sym });
    });
    els.watchlistStrip.appendChild(btn);
  }
}

function renderControls() {
  els.intervalPills.innerHTML = '';
  for (const tf of INTERVALS) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = `pill ${state.interval === tf ? 'active' : ''}`;
    b.textContent = tf;
    b.addEventListener('click', () => void fetchChart({ interval: tf }));
    els.intervalPills.appendChild(b);
  }

  els.periodPills.innerHTML = '';
  for (const p of PERIODS) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = `pill ${state.period === p ? 'active' : ''}`;
    b.textContent = p;
    b.addEventListener('click', () => void fetchChart({ period: p }));
    els.periodPills.appendChild(b);
  }

  els.overlayPills.innerHTML = '';
  for (const ov of OVERLAY_DEFS) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = `pill ${state.overlays.has(ov.id) ? 'active' : ''}`;
    b.textContent = ov.label;
    b.addEventListener('click', () => {
      if (state.overlays.has(ov.id)) {
        state.overlays.delete(ov.id);
      } else {
        state.overlays.add(ov.id);
        if (ov.id === 'brackets') {
          state.overlays.delete('auto_setup');
        } else if (ov.id === 'auto_setup') {
          state.overlays.delete('brackets');
        }
      }
      const clientOnly = new Set(['ict', 'pd_ote', 'sessions', 'macros', 'auto_setup', 'brackets']);
      if (clientOnly.has(ov.id) && state.payload?.ict_structure) {
        drawingManager.setIctOverlay(
          state.payload.ict_structure,
          state.overlays.has('ict'),
          state.overlays.has('pd_ote'),
          state.overlays.has('sessions'),
          state.overlays.has('auto_setup'),
          state.overlays.has('brackets'),
          state.overlays.has('macros'),
        );
        updateBracketsKpiStrip(state.payload);
        renderControls();
        return;
      }
      void fetchChart();
    });
    els.overlayPills.appendChild(b);
  }

  els.panePills.innerHTML = '';
  for (const pane of PANE_DEFS) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = `pill ${state.pane === pane.id ? 'active' : ''}`;
    b.textContent = pane.label;
    b.addEventListener('click', () => {
      state.pane = pane.id;
      if (pane.id === 'equity' && !state.strategy) {
        state.strategy = 'supertrend';
      }
      if (
        state.payload &&
        ((pane.id === 'rsi' && state.payload.oscillators?.rsi) ||
          (pane.id === 'macd' && state.payload.oscillators?.macd) ||
          (pane.id === 'smart_money' && state.payload.oscillators?.smart_money) ||
          (pane.id === 'equity' && state.payload.backtest))
      ) {
        renderSubPane(state.payload);
        renderControls();
      } else {
        void fetchChart();
      }
    });
    els.panePills.appendChild(b);
  }

  els.strategySelect.value = state.strategy;
  els.sourceSelect.value = state.source;
}

function setLoading(loading: boolean, message = 'Loading market data...') {
  els.loadingText.textContent = message;
  els.loadingOverlay.classList.toggle('hidden', !loading);
}

function showError(msg: string) {
  els.errorOverlay.textContent = msg;
  els.errorOverlay.classList.remove('hidden');
}

function clearError() {
  els.errorOverlay.classList.add('hidden');
}

els.symbolForm.addEventListener('submit', (e) => {
  e.preventDefault();
  const val = els.symbolInput.value.trim();
  if (val) {
    void fetchChart({ symbol: val });
  }
});

els.strategySelect.addEventListener('change', () => {
  const next = els.strategySelect.value;
  if (next && state.pane !== 'equity') {
    state.pane = 'equity';
  }
  void fetchChart({ strategy: next });
});

els.sourceSelect.addEventListener('change', () => {
  void fetchChart({ source: els.sourceSelect.value });
});

els.focusBtn.addEventListener('click', () => {
  if (state.payload) {
    focusRecentBars(state.payload.candles);
    drawingManager.scheduleDraw();
  }
});

els.fitBtn.addEventListener('click', () => {
  mainChart?.timeScale().fitContent();
  subChart?.timeScale().fitContent();
  drawingManager.scheduleDraw();
});

els.noticeClose.addEventListener('click', () => {
  els.noticeBar.classList.add('hidden');
});

els.fiveQBtn.addEventListener('click', () => {
  state.showFiveQ = !state.showFiveQ;
  renderFiveQuestions(state.payload);
});

els.attachBtn.addEventListener('click', async () => {
  if (!state.payload || !app.getHostCapabilities()?.updateModelContext) return;
  const p = state.payload;
  const summaryLines = [
    `Chart snapshot: ${p.display_symbol} (${p.symbol}) ${p.interval} / ${p.period}`,
    `Close ${p.meta.price} ${p.currency} (${p.meta.change_pct >= 0 ? '+' : ''}${p.meta.change_pct}%), Low ${p.meta.low_period} to High ${p.meta.high_period}`,
    `Overlays: ${Array.from(state.overlays).join(', ')}`,
  ];
  const userDrawSummary = drawingManager.summarizeDrawingsForAgent();
  if (userDrawSummary) {
    summaryLines.push(`Drawings: ${userDrawSummary}`);
  }
  if (p.backtest) {
    const s = p.backtest.summary;
    summaryLines.push(
      `Backtest ${s.strategy}: Return ${s.total_return_pct}%, Win ${s.win_rate_pct}%, Sharpe ${s.sharpe_ratio}, MaxDD ${s.max_drawdown_pct}%`,
    );
  }
  await app.updateModelContext({
    content: [{ type: 'text', text: summaryLines.join(' | ') }],
  });
});

els.askBtn.addEventListener('click', async () => {
  if (!state.payload || !app.getHostCapabilities()?.message) return;
  const p = state.payload;
  const userDrawSummary = drawingManager.summarizeDrawingsForAgent();
  const drawClause = userDrawSummary ? ` Also evaluate my chart drawings: ${userDrawSummary}.` : '';
  const prompt = `Analyze the ${p.display_symbol} (${p.interval}, ${p.period}) chart currently open at ${p.meta.price} ${p.currency}. Summarize trend structure, key levels, and indicator signals.${drawClause}`;
  await app.sendMessage({
    role: 'user',
    content: [{ type: 'text', text: prompt }],
  });
});

// Register all MCP App handlers BEFORE app.connect() so no notification is missed.
app.ontoolinput = ({ arguments: args }) => {
  const sym = typeof args?.symbol === 'string' && args.symbol.trim() ? args.symbol.trim().toUpperCase() : state.symbol;
  const interval = typeof args?.interval === 'string' && args.interval ? args.interval : state.interval;
  const period = typeof args?.period === 'string' && args.period ? args.period : state.period;
  const source = typeof args?.source === 'string' && args.source ? args.source : state.source;
  state.symbol = sym;
  state.interval = interval;
  state.period = period;
  state.source = source;
  els.symbolInput.value = sym;
  setLoading(true, `Loading ${sym} (${interval} / ${period})...`);
};

app.ontoolresult = (result) => {
  if (result.structuredContent) {
    renderPayload(result.structuredContent as unknown as ChartPayload);
  } else {
    setLoading(false);
  }
};

app.ontoolcancelled = () => {
  setLoading(false);
};

app.onhostcontextchanged = (ctx) => {
  applyHostContext(ctx);
};

renderControls();
renderWatchlist();
initCharts();

async function bootstrap() {
  try {
    await app.connect();
    state.connected = true;
    applyHostContext(app.getHostContext());
    syncCapabilityButtons();
    void loadWatchlistQuotes();
  } catch (err) {
    // Allow standalone preview/testing if host is absent
    console.warn('MCP App host connection unavailable:', err);
  }
}

void bootstrap();
