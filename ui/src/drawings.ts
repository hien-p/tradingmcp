import type { IChartApi, ISeriesApi, Logical, Time } from 'lightweight-charts';

export type DrawTool =
  | 'select'
  | 'line'
  | 'hline'
  | 'zone'
  | 'long'
  | 'short'
  | 'fib'
  | 'arrow'
  | 'path'
  | 'brush'
  | 'text'
  | 'measure';

export interface ChartPoint {
  time: number;
  price: number;
}

export interface UserDrawing {
  id: string;
  tool: Exclude<DrawTool, 'select'>;
  points: ChartPoint[];
  text?: string;
  color?: string;
}

export interface IctSwing {
  kind: 'SH' | 'SL';
  time: number;
  price: number;
}

export interface IctLevel {
  price: number;
  label: string;
  t1?: number | null;
  t2?: number | null;
  color?: string;
  style?: 'solid' | 'dashed';
}

export interface IctZone {
  kind: string;
  direction?: string;
  label: string;
  t1: number;
  t2: number;
  top: number;
  bottom: number;
  mid?: number;
  color?: string | null;
  show_midline?: boolean;
  inverted?: boolean;
  unicorn?: boolean;
}

export interface IctMss {
  t1: number;
  t2: number;
  price: number;
  direction: string;
  label: string;
}

export interface DealingRange {
  t1: number;
  t2: number;
  high: number;
  low: number;
  equilibrium: number;
  direction: 'BULL' | 'BEAR';
  ote_62: number;
  ote_705: number;
  ote_79: number;
  position_pct: number;
  current_zone: string;
}

export interface AgentPosition {
  side: 'LONG' | 'SHORT';
  t1: number;
  t2?: number | null;
  entry: number;
  stop: number;
  tp1?: number | null;
  tp2?: number | null;
  tp3?: number | null;
  label?: string;
}

export interface AgentCallout {
  time: number;
  price: number;
  text: string;
  target_time?: number | null;
  target_price?: number | null;
  color?: string;
}

export interface AgentFib {
  t1: number;
  t2: number;
  high: number;
  low: number;
  direction: 'BULL' | 'BEAR';
  label?: string;
}

export interface IctSession {
  name: string;
  kind: 'ASIA' | 'LONDON' | 'NY' | 'NY_PM';
  t1: number;
  t2: number;
  high: number;
  low: number;
  hi_ext_t2?: number;
  lo_ext_t2?: number;
}

export interface IctMacro {
  name: string;
  kind: 'LONDON' | 'NY_AM' | 'NY_LUNCH' | 'NY_PM';
  t1: number;
  t2: number;
  high: number;
  low: number;
  hi_ext_t2?: number;
  lo_ext_t2?: number;
}

export interface IctChecklistItem {
  step: number;
  label: string;
  status: 'PASS' | 'WAIT';
  detail: string;
}

export interface IctAutoSetup {
  model: string;
  side: 'LONG' | 'SHORT';
  position: AgentPosition;
  cisd?: IctLevel | null;
  callouts: AgentCallout[];
  checklist: IctChecklistItem[];
  score: number;
}

export interface HistoricalBracket {
  id: number;
  model: string;
  side: 'LONG' | 'SHORT';
  signal_time: number;
  entry_time: number;
  exit_time: number;
  sweep_time?: number | null;
  sweep_price?: number | null;
  swept_label?: string;
  formula_proof?: string;
  entry: number;
  stop: number;
  tp1: number;
  tp2: number;
  rr: number;
  outcome: 'WIN' | 'TP1_THEN_SL' | 'LOSS' | 'OPEN';
  hold_r: number;
  be_r: number;
  unrealized_r: number;
  hit_tp1: boolean;
  post_mortem: string;
}

export interface HistoricalBracketsSummary {
  total: number;
  closed: number;
  open: number;
  wins: number;
  tp1_then_sl: number;
  losses: number;
  win_rate_hold_pct: number;
  win_rate_be_pct: number;
  hold_total_r: number;
  be_after_tp1_total_r: number;
  profit_factor_hold: number;
  profit_factor_be: number;
}

export interface HistoricalBracketsPayload {
  brackets: HistoricalBracket[];
  all_count: number;
  summary: HistoricalBracketsSummary;
}

export interface IctStructurePayload {
  swings: IctSwing[];
  levels: IctLevel[];
  zones: IctZone[];
  mss: IctMss[];
  sessions?: IctSession[];
  macros?: IctMacro[];
  dealing_range: DealingRange | null;
  auto_setup?: IctAutoSetup | null;
  historical_brackets?: HistoricalBracketsPayload | null;
}

export interface AgentAnnotationsPayload {
  zones: IctZone[];
  levels: IctLevel[];
  positions: AgentPosition[];
  callouts: AgentCallout[];
  fib: AgentFib | null;
}

interface CandleLike {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
}

export interface DrawingManagerOptions {
  paneEl: HTMLElement;
  toolbarEl: HTMLElement;
  getChart: () => IChartApi | null;
  getSeries: () => ISeriesApi<'Candlestick'> | null;
  getCandles: () => CandleLike[];
  getPrecision: () => number;
  getTheme: () => 'dark' | 'light';
  onStatusChange?: () => void;
}

const TOOL_ITEMS: ReadonlyArray<{ id: DrawTool; title: string; svg: string }> = [
  {
    id: 'select',
    title: 'Pointer / Select (Esc)',
    svg: '<path d="M5 3l12 7-5 2-2 5z" stroke="currentColor" stroke-width="1.5" fill="none" stroke-linejoin="round"/>',
  },
  {
    id: 'line',
    title: 'Trend Line',
    svg: '<line x1="4" y1="16" x2="16" y2="4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><circle cx="4" cy="16" r="1.6" fill="currentColor"/><circle cx="16" cy="4" r="1.6" fill="currentColor"/>',
  },
  {
    id: 'hline',
    title: 'Horizontal Level',
    svg: '<line x1="2.5" y1="10" x2="17.5" y2="10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><circle cx="10" cy="10" r="1.8" fill="currentColor"/>',
  },
  {
    id: 'zone',
    title: 'Zone Box (FVG / OB + 50% C.E.)',
    svg: '<rect x="3" y="5" width="14" height="10" rx="1" stroke="currentColor" stroke-width="1.4" fill="currentColor" fill-opacity="0.16"/><line x1="3" y1="10" x2="17" y2="10" stroke="currentColor" stroke-width="1.1" stroke-dasharray="2 2"/>',
  },
  {
    id: 'long',
    title: 'Long Position (Entry / SL / TP)',
    svg: '<rect x="3" y="4" width="14" height="7" fill="#26a69a" fill-opacity="0.32" stroke="#26a69a" stroke-width="1.2"/><rect x="3" y="11" width="14" height="5" fill="#ef5350" fill-opacity="0.32" stroke="#ef5350" stroke-width="1.2"/>',
  },
  {
    id: 'short',
    title: 'Short Position (Entry / SL / TP)',
    svg: '<rect x="3" y="4" width="14" height="5" fill="#ef5350" fill-opacity="0.32" stroke="#ef5350" stroke-width="1.2"/><rect x="3" y="9" width="14" height="7" fill="#26a69a" fill-opacity="0.32" stroke="#26a69a" stroke-width="1.2"/>',
  },
  {
    id: 'fib',
    title: 'Fib OTE (0.62 / 0.705 / 0.79) & P/D',
    svg: '<line x1="3" y1="4.5" x2="17" y2="4.5" stroke="currentColor" stroke-width="1.3"/><line x1="3" y1="10" x2="17" y2="10" stroke="currentColor" stroke-width="1.3" stroke-dasharray="2 1.5"/><line x1="3" y1="15.5" x2="17" y2="15.5" stroke="currentColor" stroke-width="1.3"/><rect x="3" y="11.5" width="14" height="2.6" fill="#e2a43b" fill-opacity="0.45"/>',
  },
  {
    id: 'arrow',
    title: 'Arrow Marker',
    svg: '<line x1="4" y1="16" x2="15.5" y2="4.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><polyline points="10,4.5 15.5,4.5 15.5,10" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  },
  {
    id: 'path',
    title: 'Multi-Point Path (Double-click to finish)',
    svg: '<polyline points="3,15 7.5,7 12,12.5 16.5,4.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/><circle cx="7.5" cy="7" r="1.4" fill="currentColor"/><circle cx="12" cy="12.5" r="1.4" fill="currentColor"/>',
  },
  {
    id: 'brush',
    title: 'Freehand Brush',
    svg: '<path d="M4 14c2-4 5-8 8-6s2 5 5 1" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  },
  {
    id: 'text',
    title: 'Callout Note',
    svg: '<path d="M5 5h10M10 5v10M7.5 15h5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
  },
  {
    id: 'measure',
    title: 'Price / Bar Ruler',
    svg: '<rect x="3" y="7" width="14" height="6" rx="1" stroke="currentColor" stroke-width="1.4" fill="none"/><line x1="6.5" y1="7" x2="6.5" y2="10" stroke="currentColor" stroke-width="1.2"/><line x1="10" y1="7" x2="10" y2="11" stroke="currentColor" stroke-width="1.2"/><line x1="13.5" y1="7" x2="13.5" y2="10" stroke="currentColor" stroke-width="1.2"/>',
  },
];

export class ChartDrawingManager {
  private opts: DrawingManagerOptions;
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D;
  private textPopover: HTMLDivElement;
  private textInput: HTMLInputElement;
  private pendingTextPt: ChartPoint | null = null;

  private activeTool: DrawTool = 'select';
  private magnet = true;
  private hidden = false;
  private showIct = true;
  private showPdOte = false;
  private showSessions = false;
  private showMacros = false;
  private showAutoSetup = true;
  private showBrackets = true;

  private drawings: UserDrawing[] = [];
  private selectedId: string | null = null;
  private draftPoints: ChartPoint[] = [];
  private hoverPoint: ChartPoint | null = null;
  private isBrushing = false;

  private ictData: IctStructurePayload | null = null;
  private agentData: AgentAnnotationsPayload | null = null;
  private occupiedRects: Array<{ x: number; y: number; w: number; h: number }> = [];
  private readonly RIGHT_GUTTER = 74;
  private rafId = 0;

  constructor(opts: DrawingManagerOptions) {
    this.opts = opts;
    this.canvas = document.createElement('canvas');
    this.canvas.className = 'draw-canvas';
    this.opts.paneEl.appendChild(this.canvas);
    const context = this.canvas.getContext('2d');
    if (!context) {
      throw new Error('Canvas 2D context unavailable');
    }
    this.ctx = context;

    this.textPopover = document.createElement('div');
    this.textPopover.className = 'text-popover hidden';
    this.textInput = document.createElement('input');
    this.textInput.type = 'text';
    this.textInput.placeholder = 'Note (Enter to place, Esc cancel)';
    this.textInput.className = 'text-popover-input';
    this.textPopover.appendChild(this.textInput);
    this.opts.paneEl.appendChild(this.textPopover);

    this.buildToolbar();
    this.bindEvents();
    if (typeof ResizeObserver !== 'undefined') {
      const ro = new ResizeObserver(() => this.resize());
      ro.observe(this.opts.paneEl);
    }
  }

  public setIctOverlay(
    ict: IctStructurePayload | null,
    showIct: boolean,
    showPdOte: boolean,
    showSessions = false,
    showAutoSetup = true,
    showBrackets = true,
    showMacros = false,
  ) {
    this.ictData = ict;
    this.showIct = showIct;
    this.showPdOte = showPdOte;
    this.showSessions = showSessions;
    this.showAutoSetup = showAutoSetup;
    this.showBrackets = showBrackets;
    this.showMacros = showMacros;
    this.scheduleDraw();
  }

  public setAgentAnnotations(ann: AgentAnnotationsPayload | null) {
    this.agentData = ann;
    this.scheduleDraw();
  }

  public getUserDrawingCount(): number {
    return this.drawings.length;
  }

  public summarizeDrawingsForAgent(): string {
    const parts: string[] = [];
    for (const d of this.drawings) {
      const p = this.opts.getPrecision();
      if (d.tool === 'hline' && d.points[0]) {
        parts.push(`User HLine @ ${d.points[0].price.toFixed(p)}`);
      } else if (d.tool === 'zone' && d.points.length >= 2) {
        const hi = Math.max(d.points[0].price, d.points[1].price);
        const lo = Math.min(d.points[0].price, d.points[1].price);
        parts.push(`User Zone ${lo.toFixed(p)}..${hi.toFixed(p)} (50% ${((hi + lo) / 2).toFixed(p)})`);
      } else if ((d.tool === 'long' || d.tool === 'short') && d.points.length >= 2) {
        const box = this.computeRrBox(d.tool, d.points[0], d.points[1]);
        parts.push(
          `User ${d.tool.toUpperCase()} Entry ${box.entry.toFixed(p)} / SL ${box.stop.toFixed(p)} / TP ${box.tp.toFixed(p)} (R:R ${box.rr.toFixed(2)})`,
        );
      } else if (d.tool === 'text' && d.text && d.points[0]) {
        parts.push(`User Note "${d.text}" @ ${d.points[0].price.toFixed(p)}`);
      }
    }
    return parts.join('; ');
  }

  public scheduleDraw() {
    if (this.rafId) return;
    this.rafId = requestAnimationFrame(() => {
      this.rafId = 0;
      this.draw();
    });
  }

  public resize() {
    const rect = this.opts.paneEl.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(1, Math.floor(rect.width));
    const h = Math.max(1, Math.floor(rect.height));
    if (this.canvas.width !== Math.floor(w * dpr) || this.canvas.height !== Math.floor(h * dpr)) {
      this.canvas.width = Math.floor(w * dpr);
      this.canvas.height = Math.floor(h * dpr);
      this.canvas.style.width = `${w}px`;
      this.canvas.style.height = `${h}px`;
    }
    this.scheduleDraw();
  }

  private buildToolbar() {
    const el = this.opts.toolbarEl;
    el.innerHTML = '';

    for (const item of TOOL_ITEMS) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `draw-btn ${this.activeTool === item.id ? 'active' : ''}`;
      btn.dataset.tool = item.id;
      btn.title = item.title;
      btn.setAttribute('aria-label', item.title);
      btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 20 20">${item.svg}</svg>`;
      btn.addEventListener('click', () => this.setTool(item.id));
      el.appendChild(btn);
    }

    const sep = document.createElement('div');
    sep.className = 'draw-sep';
    el.appendChild(sep);

    const magBtn = document.createElement('button');
    magBtn.type = 'button';
    magBtn.className = `draw-btn ${this.magnet ? 'active' : ''}`;
    magBtn.title = 'Magnet Snap (OHLC)';
    magBtn.innerHTML =
      '<svg width="16" height="16" viewBox="0 0 20 20"><path d="M5 4v6a5 5 0 0 0 10 0V4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><line x1="5" y1="6.5" x2="7.2" y2="6.5" stroke="currentColor" stroke-width="1.6"/><line x1="12.8" y1="6.5" x2="15" y2="6.5" stroke="currentColor" stroke-width="1.6"/></svg>';
    magBtn.addEventListener('click', () => {
      this.magnet = !this.magnet;
      magBtn.classList.toggle('active', this.magnet);
    });
    el.appendChild(magBtn);

    const eyeBtn = document.createElement('button');
    eyeBtn.type = 'button';
    eyeBtn.className = `draw-btn ${this.hidden ? 'active' : ''}`;
    eyeBtn.title = 'Hide / Show Drawings';
    eyeBtn.innerHTML =
      '<svg width="16" height="16" viewBox="0 0 20 20"><path d="M2.5 10s3-5 7.5-5 7.5 5 7.5 5-3 5-7.5 5-7.5-5-7.5-5z" fill="none" stroke="currentColor" stroke-width="1.4"/><circle cx="10" cy="10" r="2.1" fill="currentColor"/></svg>';
    eyeBtn.addEventListener('click', () => {
      this.hidden = !this.hidden;
      eyeBtn.classList.toggle('active', this.hidden);
      this.scheduleDraw();
    });
    el.appendChild(eyeBtn);

    const undoBtn = document.createElement('button');
    undoBtn.type = 'button';
    undoBtn.className = 'draw-btn';
    undoBtn.title = 'Undo Last Drawing';
    undoBtn.innerHTML =
      '<svg width="16" height="16" viewBox="0 0 20 20"><path d="M7 6L3.5 9.5 7 13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M4 9.5h8.5a4 4 0 0 1 0 8H10" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>';
    undoBtn.addEventListener('click', () => {
      this.drawings.pop();
      this.selectedId = null;
      this.scheduleDraw();
      this.opts.onStatusChange?.();
    });
    el.appendChild(undoBtn);

    const clearBtn = document.createElement('button');
    clearBtn.type = 'button';
    clearBtn.className = 'draw-btn';
    clearBtn.title = 'Clear All User Drawings';
    clearBtn.innerHTML =
      '<svg width="16" height="16" viewBox="0 0 20 20"><path d="M4 6h12M8 6V4h4v2M6 6l1 10h6l1-10" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    clearBtn.addEventListener('click', () => {
      this.drawings = [];
      this.draftPoints = [];
      this.selectedId = null;
      this.scheduleDraw();
      this.opts.onStatusChange?.();
    });
    el.appendChild(clearBtn);
  }

  public setTool(tool: DrawTool) {
    this.activeTool = tool;
    this.draftPoints = [];
    this.hoverPoint = null;
    this.isBrushing = false;
    this.canvas.classList.toggle('drawing-active', tool !== 'select');
    this.opts.toolbarEl.querySelectorAll<HTMLButtonElement>('.draw-btn[data-tool]').forEach((b) => {
      b.classList.toggle('active', b.dataset.tool === tool);
    });
    this.scheduleDraw();
  }

  private bindEvents() {
    window.addEventListener('keydown', (e) => {
      if (document.activeElement === this.textInput) return;
      if (e.key === 'Escape') {
        if (this.draftPoints.length > 0 && this.activeTool === 'path' && this.draftPoints.length >= 2) {
          this.commitDrawing('path', [...this.draftPoints]);
        }
        this.draftPoints = [];
        this.setTool('select');
      } else if ((e.key === 'Delete' || e.key === 'Backspace') && this.selectedId) {
        if (document.activeElement && ['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;
        this.drawings = this.drawings.filter((d) => d.id !== this.selectedId);
        this.selectedId = null;
        this.scheduleDraw();
        this.opts.onStatusChange?.();
      }
    });

    this.textInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        const txt = this.textInput.value.trim();
        if (txt && this.pendingTextPt) {
          this.commitDrawing('text', [this.pendingTextPt], txt);
        }
        this.closeTextPopover();
        this.setTool('select');
      } else if (e.key === 'Escape') {
        this.closeTextPopover();
        this.setTool('select');
      }
    });

    this.canvas.addEventListener('pointerdown', (e) => this.handlePointerDown(e));
    this.canvas.addEventListener('pointermove', (e) => this.handlePointerMove(e));
    this.canvas.addEventListener('pointerup', () => this.handlePointerUp());
    this.canvas.addEventListener('dblclick', () => {
      if (this.activeTool === 'path' && this.draftPoints.length >= 2) {
        this.commitDrawing('path', [...this.draftPoints]);
        this.draftPoints = [];
        this.setTool('select');
      }
    });

    this.opts.paneEl.addEventListener('click', (e) => {
      if (this.activeTool !== 'select') return;
      const rect = this.canvas.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      const hit = this.hitTest(x, y);
      if (hit !== this.selectedId) {
        this.selectedId = hit;
        this.scheduleDraw();
      }
    });
  }

  private closeTextPopover() {
    this.textPopover.classList.add('hidden');
    this.textInput.value = '';
    this.pendingTextPt = null;
  }

  private openTextPopover(x: number, y: number, pt: ChartPoint) {
    this.pendingTextPt = pt;
    const rect = this.opts.paneEl.getBoundingClientRect();
    const left = Math.max(8, Math.min(rect.width - 210, x));
    const top = Math.max(8, Math.min(rect.height - 40, y - 16));
    this.textPopover.style.left = `${left}px`;
    this.textPopover.style.top = `${top}px`;
    this.textPopover.classList.remove('hidden');
    this.textInput.value = '';
    this.textInput.focus();
  }

  private handlePointerDown(e: PointerEvent) {
    if (this.activeTool === 'select' || e.button !== 0) return;
    const rect = this.canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const pt = this.xyToPoint(x, y, this.magnet);
    if (!pt) return;

    if (this.activeTool === 'hline') {
      this.commitDrawing('hline', [pt]);
      this.setTool('select');
      return;
    }

    if (this.activeTool === 'text') {
      this.openTextPopover(x, y, pt);
      return;
    }

    if (this.activeTool === 'brush') {
      this.isBrushing = true;
      this.draftPoints = [pt];
      this.canvas.setPointerCapture(e.pointerId);
      this.scheduleDraw();
      return;
    }

    if (this.activeTool === 'path') {
      this.draftPoints.push(pt);
      this.scheduleDraw();
      return;
    }

    // 2-point tools: line, zone, long, short, fib, arrow, measure
    if (this.draftPoints.length === 0) {
      this.draftPoints = [pt];
      this.hoverPoint = pt;
      this.scheduleDraw();
    } else {
      const p1 = this.draftPoints[0];
      this.commitDrawing(this.activeTool, [p1, pt]);
      this.draftPoints = [];
      this.hoverPoint = null;
      this.setTool('select');
    }
  }

  private handlePointerMove(e: PointerEvent) {
    if (this.activeTool === 'select') return;
    const rect = this.canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const pt = this.xyToPoint(x, y, this.magnet && this.activeTool !== 'brush');
    if (!pt) return;

    if (this.isBrushing && this.activeTool === 'brush') {
      const prev = this.draftPoints[this.draftPoints.length - 1];
      const prevX = prev ? this.timeToX(prev.time) : null;
      const prevY = prev ? this.priceToY(prev.price) : null;
      if (prevX === null || prevY === null || Math.hypot(x - prevX, y - prevY) >= 4) {
        this.draftPoints.push(pt);
        this.scheduleDraw();
      }
      return;
    }

    if (this.draftPoints.length > 0) {
      this.hoverPoint = pt;
      this.scheduleDraw();
    }
  }

  private handlePointerUp() {
    if (this.isBrushing && this.activeTool === 'brush') {
      this.isBrushing = false;
      if (this.draftPoints.length >= 2) {
        this.commitDrawing('brush', [...this.draftPoints]);
      }
      this.draftPoints = [];
      this.setTool('select');
    }
  }

  private commitDrawing(tool: Exclude<DrawTool, 'select'>, points: ChartPoint[], text?: string) {
    const id = `d_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    this.drawings.push({ id, tool, points, text });
    this.selectedId = id;
    this.scheduleDraw();
    this.opts.onStatusChange?.();
  }

  private xyToPoint(x: number, y: number, snapMagnet: boolean): ChartPoint | null {
    const chart = this.opts.getChart();
    const series = this.opts.getSeries();
    const candles = this.opts.getCandles();
    if (!chart || !series || candles.length === 0) return null;

    let price = series.coordinateToPrice(y);
    if (price === null) return null;

    const ts = chart.timeScale();
    const rawTime = ts.coordinateToTime(x);
    let timeVal: number;
    if (rawTime !== null) {
      timeVal = Number(rawTime);
    } else {
      const logical = ts.coordinateToLogical(x);
      if (logical === null) return null;
      const idx = Math.round(Number(logical));
      if (idx >= 0 && idx < candles.length) {
        timeVal = candles[idx].time;
      } else {
        const step = candles.length >= 2 ? candles[candles.length - 1].time - candles[candles.length - 2].time : 300;
        if (idx < 0) {
          timeVal = candles[0].time + idx * step;
        } else {
          timeVal = candles[candles.length - 1].time + (idx - (candles.length - 1)) * step;
        }
      }
    }

    if (snapMagnet) {
      let bestBar: CandleLike | null = null;
      let bestDt = Infinity;
      for (const b of candles) {
        const dt = Math.abs(b.time - timeVal);
        if (dt < bestDt) {
          bestDt = dt;
          bestBar = b;
        }
      }
      if (bestBar) {
        const candidates = [bestBar.high, bestBar.low, bestBar.open, bestBar.close];
        let bestDist = 26;
        let snapped = Number(price);
        for (const c of candidates) {
          const cy = series.priceToCoordinate(c);
          if (cy !== null && Math.abs(cy - y) < bestDist) {
            bestDist = Math.abs(cy - y);
            snapped = c;
          }
        }
        price = snapped as typeof price;
      }
    }

    return { time: timeVal, price: Number(price) };
  }

  private timeToX(timeSec: number): number | null {
    const chart = this.opts.getChart();
    const candles = this.opts.getCandles();
    if (!chart || candles.length === 0) return null;
    const ts = chart.timeScale();
    const direct = ts.timeToCoordinate(timeSec as Time);
    if (direct !== null) return Number(direct);

    // Extrapolate smoothly relative to candle timestamps
    const first = candles[0];
    const last = candles[candles.length - 1];
    const step = candles.length >= 2 ? (last.time - first.time) / Math.max(1, candles.length - 1) : 300;
    if (step <= 0) return null;

    if (timeSec <= first.time) {
      const idxOffset = (timeSec - first.time) / step;
      const c = ts.logicalToCoordinate(idxOffset as Logical);
      return c !== null ? Number(c) : null;
    }
    if (timeSec >= last.time) {
      const idxOffset = candles.length - 1 + (timeSec - last.time) / step;
      const c = ts.logicalToCoordinate(idxOffset as Logical);
      return c !== null ? Number(c) : null;
    }
    // Nearest bar interpolation inside data bounds
    let lo = 0;
    let hi = candles.length - 1;
    while (lo + 1 < hi) {
      const mid = (lo + hi) >> 1;
      if (candles[mid].time <= timeSec) lo = mid;
      else hi = mid;
    }
    const span = candles[hi].time - candles[lo].time;
    const frac = span > 0 ? (timeSec - candles[lo].time) / span : 0;
    const c = ts.logicalToCoordinate((lo + frac) as Logical);
    return c !== null ? Number(c) : null;
  }

  private priceToY(price: number): number | null {
    const series = this.opts.getSeries();
    if (!series) return null;
    const y = series.priceToCoordinate(price);
    return y !== null ? Number(y) : null;
  }

  private computeRrBox(side: 'long' | 'short', p1: ChartPoint, p2: ChartPoint) {
    const entry = p1.price;
    let stop: number;
    let tp: number;
    if (side === 'long') {
      if (p2.price >= entry) {
        tp = p2.price;
        const risk = Math.max(1e-6, (tp - entry) / 2.0);
        stop = entry - risk;
      } else {
        stop = p2.price;
        const risk = Math.max(1e-6, entry - stop);
        tp = entry + risk * 2.0;
      }
    } else {
      if (p2.price <= entry) {
        tp = p2.price;
        const risk = Math.max(1e-6, (entry - tp) / 2.0);
        stop = entry + risk;
      } else {
        stop = p2.price;
        const risk = Math.max(1e-6, stop - entry);
        tp = entry - risk * 2.0;
      }
    }
    const risk = Math.abs(entry - stop);
    const reward = Math.abs(tp - entry);
    const rr = risk > 0 ? reward / risk : 2.0;
    return { entry, stop, tp, rr };
  }

  private hitTest(x: number, y: number): string | null {
    for (let idx = this.drawings.length - 1; idx >= 0; idx--) {
      const d = this.drawings[idx];
      if (d.tool === 'hline' && d.points[0]) {
        const py = this.priceToY(d.points[0].price);
        if (py !== null && Math.abs(py - y) <= 7) return d.id;
      } else if (d.tool === 'text' && d.points[0]) {
        const px = this.timeToX(d.points[0].time);
        const py = this.priceToY(d.points[0].price);
        if (px !== null && py !== null && Math.abs(x - px) <= 70 && Math.abs(y - py) <= 18) return d.id;
      } else if (d.points.length >= 2) {
        const x1 = this.timeToX(d.points[0].time);
        const y1 = this.priceToY(d.points[0].price);
        const x2 = this.timeToX(d.points[d.points.length - 1].time);
        const y2 = this.priceToY(d.points[d.points.length - 1].price);
        if (x1 === null || y1 === null || x2 === null || y2 === null) continue;
        if (d.tool === 'zone' || d.tool === 'long' || d.tool === 'short' || d.tool === 'fib') {
          const minX = Math.min(x1, x2) - 6;
          const maxX = Math.max(x1, x2) + 6;
          if (x >= minX && x <= maxX && Math.abs(y - (y1 + y2) / 2) <= Math.max(36, Math.abs(y2 - y1) + 12)) {
            return d.id;
          }
        } else {
          // Point-to-segment distance
          const dx = x2 - x1;
          const dy = y2 - y1;
          const len2 = dx * dx + dy * dy || 1;
          const t = Math.max(0, Math.min(1, ((x - x1) * dx + (y - y1) * dy) / len2));
          const dist = Math.hypot(x - (x1 + t * dx), y - (y1 + t * dy));
          if (dist <= 8) return d.id;
        }
      }
    }
    return null;
  }

  private reserveLabelRect(
    x: number,
    y: number,
    w: number,
    h: number,
    minY: number,
    maxY: number,
    maxShift = 48,
  ): { x: number; y: number } | null {
    const margin = 3;
    const shifts = [0, -16, 16, -32, 32, -48, 48].filter((s) => Math.abs(s) <= maxShift);
    for (const dy of shifts) {
      const cy = Math.max(minY, Math.min(maxY - h, y + dy));
      let collides = false;
      for (const r of this.occupiedRects) {
        if (
          x < r.x + r.w + margin &&
          x + w + margin > r.x &&
          cy < r.y + r.h + margin &&
          cy + h + margin > r.y
        ) {
          collides = true;
          break;
        }
      }
      if (!collides) {
        this.occupiedRects.push({ x, y: cy, w, h });
        return { x, y: cy };
      }
    }
    return null;
  }

  private draw() {
    const dpr = window.devicePixelRatio || 1;
    const w = this.canvas.width / dpr;
    const h = this.canvas.height / dpr;
    const ctx = this.ctx;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    this.occupiedRects = [];

    if (this.hidden) return;
    if (!this.opts.getChart() || !this.opts.getSeries() || this.opts.getCandles().length === 0) return;

    const maxDrawW = Math.max(40, w - this.RIGHT_GUTTER);
    const maxY = Math.max(40, h - 18);

    const showHistoricalActive = Boolean(
      this.showBrackets && this.ictData?.historical_brackets && this.ictData.historical_brackets.brackets.length > 0,
    );
    const visibleBrackets = showHistoricalActive && this.ictData?.historical_brackets
      ? this.selectVisibleBrackets(maxDrawW, this.ictData.historical_brackets)
      : [];

    const visibleIctZones = this.showIct && this.ictData ? this.ictData.zones : [];

    // 1. Background Layers (Killzones, ICT Macros, Dealing Range & Localized PDA Zones)
    if (this.showSessions && this.ictData?.sessions) {
      this.drawSessions(ctx, maxDrawW, h, this.ictData.sessions);
    }
    if (this.showMacros && this.ictData?.macros) {
      this.drawMacros(ctx, maxDrawW, h, this.ictData.macros);
    }
    if (this.showPdOte && this.ictData?.dealing_range) {
      this.drawDealingRangeBg(ctx, maxDrawW, this.ictData.dealing_range);
    }
    for (const z of visibleIctZones) this.drawZoneBox(ctx, maxDrawW, z);
    if (this.agentData) {
      for (const z of this.agentData.zones) this.drawZoneBox(ctx, maxDrawW, z);
    }

    // 2. High-Priority Agent Annotations or Playbook Brackets / Auto A+ Setup
    const hasCustomPos = Boolean(this.agentData && this.agentData.positions.length > 0);
    const hasCustomCallouts = Boolean(this.agentData && this.agentData.callouts.length > 0);

    if (this.agentData) {
      for (const pos of this.agentData.positions) this.drawAgentPosition(ctx, maxDrawW, maxY, pos);
      for (const co of this.agentData.callouts) this.drawCallout(ctx, co, maxDrawW, maxY);
      for (const lv of this.agentData.levels) this.drawLevelLine(ctx, maxDrawW, maxY, lv);
      if (this.agentData.fib) this.drawFibBox(ctx, maxDrawW, maxY, this.agentData.fib);
    }

    if (this.showAutoSetup && this.ictData?.auto_setup) {
      const setup = this.ictData.auto_setup;
      if (!showHistoricalActive) {
        if (!hasCustomPos && setup.position) {
          this.drawAgentPosition(ctx, maxDrawW, maxY, setup.position);
        }
        if (!hasCustomCallouts && setup.callouts) {
          for (const co of setup.callouts) this.drawCallout(ctx, co, maxDrawW, maxY);
        }
      }
      if (setup.cisd) {
        this.drawLevelLine(ctx, maxDrawW, maxY, setup.cisd);
      }
    }

    if (visibleBrackets.length > 0) {
      this.drawHistoricalBrackets(ctx, maxDrawW, maxY, visibleBrackets);
    }

    // 3. Auto ICT Lines & Deferred Non-Colliding Labels
    if (this.showPdOte && this.ictData?.dealing_range) {
      this.drawDealingRangeLabels(ctx, maxDrawW, maxY, this.ictData.dealing_range);
    }
    if (this.showIct && this.ictData) {
      for (const lv of this.ictData.levels) this.drawLevelLine(ctx, maxDrawW, maxY, lv);
      for (const m of this.ictData.mss) this.drawMssLine(ctx, maxDrawW, maxY, m);
      for (const z of visibleIctZones) this.drawZoneLabel(ctx, maxDrawW, maxY, z);
    }
    if (this.agentData) {
      for (const z of this.agentData.zones) this.drawZoneLabel(ctx, maxDrawW, maxY, z);
    }

    // 4. User Drawings + Active Draft Preview
    for (const d of this.drawings) {
      this.drawUserItem(ctx, maxDrawW, maxY, d, d.id === this.selectedId);
    }
    if (this.activeTool !== 'select' && this.draftPoints.length > 0) {
      const pts = this.hoverPoint && this.activeTool !== 'brush'
        ? [...this.draftPoints, this.hoverPoint]
        : [...this.draftPoints];
      this.drawUserItem(ctx, maxDrawW, maxY, { id: 'draft', tool: this.activeTool, points: pts }, false, true);
    }
  }

  private selectVisibleBrackets(
    maxDrawW: number,
    payload: HistoricalBracketsPayload,
  ): Array<{ bracket: HistoricalBracket; x1: number; right: number }> {
    const candles = this.opts.getCandles();
    const lastTime = candles.length ? candles[candles.length - 1].time : 0;
    const step = candles.length >= 2 ? Math.max(60, lastTime - candles[candles.length - 2].time) : 300;
    const placedX: Array<[number, number]> = [];
    const selected: Array<{ bracket: HistoricalBracket; x1: number; right: number }> = [];
    const maxVisible = 3;

    for (let idx = payload.brackets.length - 1; idx >= 0; idx--) {
      if (selected.length >= maxVisible) break;
      const b = payload.brackets[idx];
      const x1Raw = this.timeToX(b.entry_time);
      const x2Raw = b.outcome === 'OPEN' ? this.timeToX(lastTime + step * 8) : this.timeToX(b.exit_time);
      if (x1Raw === null || x2Raw === null) continue;
      if (x2Raw < 0 || x1Raw > maxDrawW) continue;
      const x1 = Math.max(0, x1Raw);
      const uncappedRight = Math.min(maxDrawW - 4, Math.max(x1 + 22, x2Raw));
      const right = b.outcome === 'OPEN' ? Math.min(uncappedRight, x1 + 125) : Math.min(uncappedRight, x1 + 125);
      const rw = right - x1;
      if (rw < 8) continue;

      let overlaps = false;
      for (const [px1, px2] of placedX) {
        const ov = Math.min(right, px2) - Math.max(x1, px1);
        if (ov > 0 && ov / Math.max(1, Math.min(rw, px2 - px1)) > 0.25) {
          overlaps = true;
          break;
        }
      }
      if (overlaps) continue;
      placedX.push([x1, right]);
      selected.push({ bracket: b, x1, right });
    }
    return selected;
  }

  private drawHistoricalBrackets(
    ctx: CanvasRenderingContext2D,
    maxDrawW: number,
    maxY: number,
    visible: Array<{ bracket: HistoricalBracket; x1: number; right: number }>,
  ) {
    const isLight = this.opts.getTheme() === 'light';
    const clampY = (y: number) => Math.max(4, Math.min(maxY + 12, y));

    for (const item of visible) {
      const b = item.bracket;
      const x1 = item.x1;
      const right = item.right;
      const rw = right - x1;

      const yEntry = this.priceToY(b.entry);
      const yStop = this.priceToY(b.stop);
      const yTp2 = this.priceToY(b.tp2);
      if (yEntry === null || yStop === null || yTp2 === null) continue;

      ctx.save();
      const tpTop = Math.min(clampY(yEntry), clampY(yTp2));
      const tpBot = Math.max(clampY(yEntry), clampY(yTp2));
      ctx.fillStyle = isLight ? 'rgba(38, 166, 154, 0.28)' : 'rgba(38, 166, 154, 0.22)';
      ctx.fillRect(x1, tpTop, rw, Math.max(2, tpBot - tpTop));

      const slTop = Math.min(clampY(yEntry), clampY(yStop));
      const slBot = Math.max(clampY(yEntry), clampY(yStop));
      ctx.fillStyle = isLight ? 'rgba(239, 83, 80, 0.18)' : 'rgba(239, 83, 80, 0.17)';
      ctx.fillRect(x1, slTop, rw, Math.max(2, slBot - slTop));

      ctx.strokeStyle = isLight ? 'rgba(30, 41, 59, 0.65)' : 'rgba(148, 163, 184, 0.65)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x1, yEntry);
      ctx.lineTo(x1 + rw, yEntry);
      ctx.stroke();

      // Subtle diagonal target line matching GTrader TradingView position tool
      ctx.strokeStyle = isLight ? 'rgba(71, 85, 105, 0.45)' : 'rgba(148, 163, 184, 0.45)';
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(x1, yEntry);
      ctx.lineTo(x1 + rw, clampY(yTp2));
      ctx.stroke();
      ctx.setLineDash([]);

      // Clean thin swept-liquidity hairline linking sweep candle to entry
      if (b.sweep_time && b.sweep_price != null) {
        const sx = this.timeToX(b.sweep_time);
        const sy = this.priceToY(b.sweep_price);
        if (sx !== null && sy !== null && sy >= 12 && sy <= maxY) {
          const lx1 = Math.max(0, Math.min(sx, x1));
          if (x1 - lx1 >= 6) {
            ctx.strokeStyle = '#dc2626';
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(lx1, sy);
            ctx.lineTo(x1, sy);
            ctx.stroke();
            if (b.swept_label && x1 - lx1 >= 36) {
              ctx.font = '600 9px Inter, system-ui, sans-serif';
              const sw = ctx.measureText(b.swept_label).width;
              const sPos = this.reserveLabelRect(Math.max(4, lx1 + 2), sy - 11, sw + 4, 11, 18, maxY, 12);
              if (sPos) {
                ctx.fillStyle = isLight ? '#111827' : '#e2e8f0';
                ctx.fillText(b.swept_label, sPos.x + 2, sPos.y + 9);
              }
            }
          }
        }
      }

      const shortModel =
        b.model === 'Judas / Turtle Soup' ? 'Judas' : b.model === 'Venom (BPR)' ? 'Venom' : b.model === 'OTE 0.705' ? 'OTE' : b.model;
      let textCol = isLight ? '#1e293b' : '#cbd5e1';
      let badge = `${shortModel} OPEN`;
      if (b.outcome === 'WIN') {
        textCol = isLight ? '#0f766e' : '#34d399';
        badge = `${shortModel} +${b.hold_r.toFixed(1)}R`;
      } else if (b.outcome === 'TP1_THEN_SL') {
        textCol = isLight ? '#b45309' : '#fbbf24';
        badge = `${shortModel} +0.5R BE`;
      } else if (b.outcome === 'LOSS') {
        textCol = isLight ? '#b91c1c' : '#f87171';
        badge = `${shortModel} -1.0R`;
      }

      // Clean plain micro-caption anchored along top edge of bracket box with subtle borderless backing
      ctx.font = '600 9.5px Inter, system-ui, sans-serif';
      const tw = ctx.measureText(badge).width;
      const bx = Math.max(6, Math.min(maxDrawW - tw - 6, x1 + 2));
      const boxTopY = Math.min(tpTop, slTop);
      const slot = this.reserveLabelRect(bx, Math.max(18, boxTopY - 12), tw + 4, 12, 16, maxY, 24);
      if (slot) {
        ctx.fillStyle = isLight ? 'rgba(255, 255, 255, 0.78)' : 'rgba(17, 19, 23, 0.78)';
        ctx.fillRect(slot.x, slot.y, tw + 3, 12);
        ctx.fillStyle = textCol;
        ctx.fillText(badge, slot.x + 1, slot.y + 9.5);
      }
      ctx.restore();
    }
  }

  private drawSessions(ctx: CanvasRenderingContext2D, maxDrawW: number, h: number, sessions: IctSession[]) {
    const isLight = this.opts.getTheme() === 'light';
    for (const s of sessions) {
      const x1 = this.timeToX(s.t1);
      const x2Raw = this.timeToX(s.t2);
      const yTop = this.priceToY(s.high);
      const yBot = this.priceToY(s.low);
      if (x1 === null || x2Raw === null || yTop === null || yBot === null) continue;
      if (x2Raw < 0 || x1 > maxDrawW) continue;
      const left = Math.max(0, x1);
      const right = Math.min(maxDrawW, Math.max(left + 12, x2Raw));
      const rw = right - left;
      const rh = Math.max(8, Math.min(h - 10, yBot) - yTop);
      if (rw < 8) continue;

      let fill = 'rgba(236, 72, 153, 0.06)';
      let stroke = 'rgba(236, 72, 153, 0.42)';
      let textCol = '#db2777';
      if (s.kind === 'LONDON') {
        fill = 'rgba(59, 130, 246, 0.06)';
        stroke = 'rgba(59, 130, 246, 0.42)';
        textCol = '#2563eb';
      } else if (s.kind === 'NY') {
        fill = 'rgba(245, 158, 11, 0.07)';
        stroke = 'rgba(245, 158, 11, 0.45)';
        textCol = '#d97706';
      } else if (s.kind === 'NY_PM') {
        fill = 'rgba(139, 92, 246, 0.06)';
        stroke = 'rgba(139, 92, 246, 0.40)';
        textCol = '#7c3aed';
      }
      if (!isLight) {
        textCol = s.kind === 'LONDON' ? '#60a5fa' : s.kind === 'NY' ? '#fbbf24' : s.kind === 'NY_PM' ? '#a78bfa' : '#f472b6';
      }

      ctx.save();
      ctx.fillStyle = fill;
      ctx.fillRect(left, yTop, rw, rh);
      ctx.strokeStyle = stroke;
      ctx.lineWidth = 1;
      ctx.setLineDash([2, 2]);
      ctx.strokeRect(left, yTop, rw, rh);

      // Dashed H/L extension lines up to sweep (tradeforopp / GTrader Killzones)
      if (s.hi_ext_t2 && s.hi_ext_t2 > s.t2) {
        const hx = Math.min(maxDrawW, this.timeToX(s.hi_ext_t2) ?? right);
        if (hx > right + 4) {
          ctx.beginPath();
          ctx.moveTo(right, yTop);
          ctx.lineTo(hx, yTop);
          ctx.stroke();
        }
      }
      if (s.lo_ext_t2 && s.lo_ext_t2 > s.t2) {
        const lx = Math.min(maxDrawW, this.timeToX(s.lo_ext_t2) ?? right);
        if (lx > right + 4) {
          ctx.beginPath();
          ctx.moveTo(right, yBot);
          ctx.lineTo(lx, yBot);
          ctx.stroke();
        }
      }
      ctx.setLineDash([]);

      if (rw >= 30) {
        ctx.font = '600 9.5px Inter, system-ui, sans-serif';
        ctx.fillStyle = textCol;
        const tw = ctx.measureText(s.name).width;
        const tx = Math.max(left + 2, Math.min(right - tw - 2, left + rw / 2 - tw / 2));
        const pos = this.reserveLabelRect(tx, yTop - 13, tw + 4, 12, 18, h - 20, 16);
        if (pos) ctx.fillText(s.name, pos.x, pos.y + 9);
      }
      ctx.restore();
    }
  }

  private drawMacros(ctx: CanvasRenderingContext2D, maxDrawW: number, h: number, macros: IctMacro[]) {
    const isLight = this.opts.getTheme() === 'light';
    for (const m of macros) {
      const x1 = this.timeToX(m.t1);
      const x2Raw = this.timeToX(m.t2);
      const yTop = this.priceToY(m.high);
      const yBot = this.priceToY(m.low);
      if (x1 === null || x2Raw === null || yTop === null || yBot === null) continue;
      if (x2Raw < 0 || x1 > maxDrawW) continue;
      const left = Math.max(0, x1);
      const right = Math.min(maxDrawW, Math.max(left + 10, x2Raw));
      const rw = right - left;
      const rh = Math.max(6, Math.min(h - 10, yBot) - yTop);
      if (rw < 6) continue;

      let fill = 'rgba(34, 211, 238, 0.14)';
      let stroke = 'rgba(14, 165, 233, 0.45)';
      let textCol = isLight ? '#0369a1' : '#38bdf8';
      if (m.name.includes('AM 2') || m.name.includes('Open')) {
        fill = 'rgba(244, 63, 94, 0.14)';
        stroke = 'rgba(244, 63, 94, 0.42)';
        textCol = isLight ? '#be123c' : '#fb7185';
      } else if (m.kind === 'NY_LUNCH') {
        fill = 'rgba(129, 140, 248, 0.14)';
        stroke = 'rgba(99, 102, 241, 0.42)';
        textCol = isLight ? '#4338ca' : '#a5b4fc';
      } else if (m.kind === 'NY_PM') {
        fill = 'rgba(34, 197, 94, 0.14)';
        stroke = 'rgba(22, 163, 74, 0.42)';
        textCol = isLight ? '#15803d' : '#4ade80';
      } else if (m.kind === 'LONDON') {
        fill = 'rgba(56, 189, 248, 0.14)';
        stroke = 'rgba(2, 132, 199, 0.42)';
        textCol = isLight ? '#0284c7' : '#7dd3fc';
      }

      ctx.save();
      ctx.fillStyle = fill;
      ctx.fillRect(left, yTop, rw, rh);
      ctx.strokeStyle = stroke;
      ctx.lineWidth = 0.9;
      ctx.setLineDash([2, 2]);
      ctx.strokeRect(left, yTop, rw, rh);

      ctx.setLineDash([3, 3]);
      if (m.hi_ext_t2 && m.hi_ext_t2 > m.t2) {
        const hx = Math.min(maxDrawW, this.timeToX(m.hi_ext_t2) ?? right);
        if (hx > right + 4) {
          ctx.beginPath();
          ctx.moveTo(right, yTop);
          ctx.lineTo(hx, yTop);
          ctx.stroke();
        }
      }
      if (m.lo_ext_t2 && m.lo_ext_t2 > m.t2) {
        const lx = Math.min(maxDrawW, this.timeToX(m.lo_ext_t2) ?? right);
        if (lx > right + 4) {
          ctx.beginPath();
          ctx.moveTo(right, yBot);
          ctx.lineTo(lx, yBot);
          ctx.stroke();
        }
      }
      ctx.setLineDash([]);

      if (rw >= 18) {
        ctx.font = '600 9px Inter, system-ui, sans-serif';
        ctx.fillStyle = textCol;
        const tw = ctx.measureText(m.name).width;
        const tx = Math.max(left, Math.min(maxDrawW - tw - 2, left + rw / 2 - tw / 2));
        const pos = this.reserveLabelRect(tx, yTop - 12, tw + 4, 11, 18, h - 20, 16);
        if (pos) ctx.fillText(m.name, pos.x, pos.y + 9);
      }
      ctx.restore();
    }
  }

  private drawZoneBox(ctx: CanvasRenderingContext2D, maxDrawW: number, z: IctZone) {
    const x1 = this.timeToX(z.t1);
    const x2Raw = this.timeToX(z.t2);
    const yTop = this.priceToY(z.top);
    const yBot = this.priceToY(z.bottom);
    if (x1 === null || yTop === null || yBot === null) return;
    const x2 = x2Raw !== null ? Math.max(x1 + 14, x2Raw) : maxDrawW;
    const left = Math.max(0, x1);
    const right = Math.min(maxDrawW, x2);
    const rectW = right - left;
    const rectH = Math.max(2, yBot - yTop);
    if (rectW < 6) return;

    const isLight = this.opts.getTheme() === 'light';
    let fill = 'rgba(245, 180, 120, 0.22)';
    let border = 'rgba(217, 119, 6, 0.55)';
    let midCol = isLight ? 'rgba(71, 85, 105, 0.65)' : 'rgba(203, 213, 225, 0.60)';
    if (z.color) {
      fill = z.color;
    } else if (z.kind === 'UNICORN') {
      fill = 'rgba(56, 189, 248, 0.22)';
      border = 'rgba(14, 165, 233, 0.65)';
    } else if (z.kind === 'BPR') {
      fill = 'rgba(139, 92, 246, 0.22)';
      border = 'rgba(124, 58, 237, 0.65)';
    } else if (z.kind === 'OB' || z.kind === 'BB') {
      fill = 'rgba(244, 114, 182, 0.20)';
      border = 'rgba(219, 39, 119, 0.60)';
    } else if (z.direction === 'BULL') {
      fill = 'rgba(59, 130, 246, 0.22)';
      border = 'rgba(37, 99, 235, 0.60)';
    } else if (z.direction === 'BEAR') {
      fill = 'rgba(239, 68, 68, 0.20)';
      border = 'rgba(220, 38, 38, 0.58)';
    }

    ctx.save();
    ctx.fillStyle = fill;
    ctx.fillRect(left, yTop, rectW, rectH);
    ctx.strokeStyle = border;
    ctx.lineWidth = 1;
    ctx.strokeRect(left, yTop, rectW, rectH);
    if (z.show_midline !== false && rectH >= 10) {
      const yMid = (yTop + yBot) / 2;
      ctx.strokeStyle = midCol;
      ctx.lineWidth = 0.85;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(left, yMid);
      ctx.lineTo(left + rectW, yMid);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    ctx.restore();
  }

  private shortZoneTag(z: IctZone): string {
    const raw = (z.label || z.kind || '').trim();
    if (raw.includes('Unicorn')) return 'Unicorn';
    if (raw.includes('BPR')) return 'Venom';
    if (raw.includes('iFVG')) return 'iFVG';
    if (raw.includes('FVG')) return 'FVG';
    if (raw.includes('BB')) return 'BB';
    if (raw.includes('OB')) return 'OB';
    return raw || z.kind;
  }

  private drawZoneLabel(ctx: CanvasRenderingContext2D, maxDrawW: number, maxY: number, z: IctZone) {
    const x1 = this.timeToX(z.t1);
    const x2Raw = this.timeToX(z.t2);
    const yTop = this.priceToY(z.top);
    const yBot = this.priceToY(z.bottom);
    if (x1 === null || yTop === null || yBot === null) return;
    const left = Math.max(0, x1);
    const right = Math.min(maxDrawW, x2Raw !== null ? Math.max(left + 14, x2Raw) : maxDrawW);
    const rectW = right - left;
    const rectH = yBot - yTop;
    if (rectH < 10 || rectW < 28) return;

    const shortLabel = this.shortZoneTag(z);
    ctx.save();
    ctx.font = '600 9.5px Inter, system-ui, sans-serif';
    const tw = ctx.measureText(shortLabel).width;
    const lx = Math.max(left + 4, right - tw - 6);
    const ly = (yTop + yBot) / 2 - 6;
    const slot = this.reserveLabelRect(lx, ly, tw + 4, 12, 20, maxY, 16);
    if (slot) {
      ctx.fillStyle = this.opts.getTheme() === 'light' ? 'rgba(17, 24, 39, 0.85)' : 'rgba(229, 231, 235, 0.85)';
      ctx.fillText(shortLabel, slot.x + 2, slot.y + 9.5);
    }
    ctx.restore();
  }

  private drawLevelLine(ctx: CanvasRenderingContext2D, maxDrawW: number, maxY: number, lv: IctLevel) {
    const y = this.priceToY(lv.price);
    if (y === null || y < 12 || y > maxY) return;
    const candles = this.opts.getCandles();
    const lastCandleT = candles.length ? candles[candles.length - 1].time : 0;
    const x1 = Math.max(0, lv.t1 ? (this.timeToX(lv.t1) ?? 0) : 0);
    const rawX2 = lv.t2 ? (this.timeToX(lv.t2) ?? maxDrawW) : maxDrawW;
    // Extend active unswept levels cleanly into rightOffset whitespace away from latest candle
    const isActiveEnd = !lv.t2 || (lastCandleT > 0 && lv.t2 >= lastCandleT);
    const x2 = isActiveEnd
      ? Math.min(maxDrawW - 2, Math.max(x1 + 24, rawX2 + 54))
      : Math.min(maxDrawW - 2, Math.max(x1 + 24, rawX2));
    if (x2 <= x1 + 6) return;

    const isLight = this.opts.getTheme() === 'light';
    const label = lv.label;
    const col = lv.color || '#dc2626';
    ctx.save();
    ctx.font = '600 9.5px Inter, system-ui, sans-serif';
    const tw = ctx.measureText(label).width;
    const lineEnd = Math.max(x1 + 12, x2 - tw - 8);

    ctx.strokeStyle = col;
    ctx.lineWidth = 1;
    if (lv.style === 'dashed') ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(x1, y);
    ctx.lineTo(lineEnd, y);
    ctx.stroke();
    ctx.setLineDash([]);

    const slot = this.reserveLabelRect(lineEnd + 4, y - 6, tw + 4, 12, 18, maxY, 24);
    if (slot) {
      ctx.fillStyle = isLight ? 'rgba(255, 255, 255, 0.78)' : 'rgba(17, 19, 23, 0.78)';
      ctx.fillRect(slot.x, slot.y, tw + 3, 12);
      ctx.fillStyle = isLight ? '#111827' : '#e2e8f0';
      ctx.fillText(label, slot.x + 1, slot.y + 9.5);
    }
    ctx.restore();
  }

  private drawMssLine(ctx: CanvasRenderingContext2D, maxDrawW: number, maxY: number, m: IctMss) {
    const x1Raw = this.timeToX(m.t1);
    const x2Raw = this.timeToX(m.t2);
    const y = this.priceToY(m.price);
    if (x1Raw === null || x2Raw === null || y === null || y < 14 || y > maxY) return;
    const x1 = Math.max(0, x1Raw);
    const x2 = Math.min(maxDrawW, Math.max(x1 + 16, x2Raw));
    if (x2 - x1 < 8 || x1 > maxDrawW) return;

    const isLight = this.opts.getTheme() === 'light';
    const isBull = m.direction === 'BULL';
    const color = isLight ? '#111827' : '#e2e8f0';
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x1, y + (isBull ? 4 : -4));
    ctx.lineTo(x1, y);
    ctx.lineTo(x2, y);
    ctx.stroke();

    const shortTag = m.label.replace('Bull ', '').replace('Bear ', '');
    ctx.font = '600 9.5px Inter, system-ui, sans-serif';
    const tw = ctx.measureText(shortTag).width;
    const tx = Math.min(maxDrawW - tw - 4, x2 + 3);
    const slot = this.reserveLabelRect(tx, y - 6, tw + 4, 12, 16, maxY, 16);
    if (slot) {
      ctx.fillStyle = color;
      ctx.fillText(shortTag, slot.x + 1, slot.y + 9.5);
    }
    ctx.restore();
  }

  private drawDealingRangeBg(ctx: CanvasRenderingContext2D, maxDrawW: number, dr: DealingRange) {
    const x1 = Math.max(0, this.timeToX(dr.t1) ?? 0);
    const x2 = Math.min(maxDrawW, this.timeToX(dr.t2) ?? maxDrawW);
    const yHi = this.priceToY(dr.high);
    const yLo = this.priceToY(dr.low);
    const yEq = this.priceToY(dr.equilibrium);
    const y62 = this.priceToY(dr.ote_62);
    const y705 = this.priceToY(dr.ote_705);
    const y79 = this.priceToY(dr.ote_79);
    if (yHi === null || yLo === null || yEq === null) return;

    const rw = Math.max(40, x2 - x1);
    ctx.save();
    ctx.fillStyle = 'rgba(239, 83, 80, 0.045)';
    ctx.fillRect(x1, yHi, rw, yEq - yHi);
    ctx.fillStyle = 'rgba(38, 166, 154, 0.045)';
    ctx.fillRect(x1, yEq, rw, yLo - yEq);

    if (y62 !== null && y79 !== null) {
      const topOte = Math.min(y62, y79);
      const hOte = Math.max(2, Math.abs(y79 - y62));
      ctx.fillStyle = 'rgba(226, 164, 59, 0.10)';
      ctx.fillRect(x1, topOte, rw, hOte);
    }

    ctx.lineWidth = 0.85;
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.55)';
    ctx.beginPath();
    ctx.moveTo(x1, yEq);
    ctx.lineTo(x1 + rw, yEq);
    ctx.stroke();

    if (y705 !== null) {
      ctx.strokeStyle = 'rgba(226, 164, 59, 0.65)';
      ctx.beginPath();
      ctx.moveTo(x1, y705);
      ctx.lineTo(x1 + rw, y705);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.restore();
  }

  private drawDealingRangeLabels(ctx: CanvasRenderingContext2D, maxDrawW: number, maxY: number, dr: DealingRange) {
    const x2 = Math.min(maxDrawW, this.timeToX(dr.t2) ?? maxDrawW);
    const yEq = this.priceToY(dr.equilibrium);
    const y705 = this.priceToY(dr.ote_705);
    const prec = this.opts.getPrecision();
    ctx.save();
    ctx.font = '600 9.5px Inter, system-ui, sans-serif';
    if (yEq !== null && yEq > 16 && yEq < maxY) {
      const eqTxt = `Eq 50% ${dr.equilibrium.toFixed(prec)}`;
      const tw = ctx.measureText(eqTxt).width;
      const slot = this.reserveLabelRect(Math.max(8, x2 - tw - 6), yEq - 13, tw + 4, 12, 18, maxY, 16);
      if (slot) {
        ctx.fillStyle = this.opts.getTheme() === 'light' ? '#64748b' : '#94a3b8';
        ctx.fillText(eqTxt, slot.x + 2, slot.y + 9.5);
      }
    }
    if (y705 !== null && y705 > 16 && y705 < maxY) {
      const oteTxt = `OTE 0.705 ${dr.ote_705.toFixed(prec)}`;
      const tw = ctx.measureText(oteTxt).width;
      const slot = this.reserveLabelRect(Math.max(8, x2 - tw - 6), y705 - 13, tw + 4, 12, 18, maxY, 16);
      if (slot) {
        ctx.fillStyle = '#d97706';
        ctx.fillText(oteTxt, slot.x + 2, slot.y + 9.5);
      }
    }
    ctx.restore();
  }

  private drawFibBox(ctx: CanvasRenderingContext2D, maxDrawW: number, maxY: number, fib: AgentFib) {
    const x1 = this.timeToX(fib.t1);
    const x2 = this.timeToX(fib.t2);
    const yHi = this.priceToY(fib.high);
    const yLo = this.priceToY(fib.low);
    if (x1 === null || x2 === null || yHi === null || yLo === null) return;
    const span = fib.high - fib.low;
    const left = Math.max(0, Math.min(x1, x2));
    const rw = Math.min(maxDrawW - left, Math.max(40, Math.abs(x2 - x1)));
    const levels = [
      { ratio: 0, label: '0' },
      { ratio: 0.5, label: '0.5 Eq' },
      { ratio: 0.62, label: '0.62' },
      { ratio: 0.705, label: '0.705 OTE' },
      { ratio: 0.79, label: '0.79' },
      { ratio: 1, label: '1.0' },
    ];
    ctx.save();
    ctx.font = '600 9.5px Inter, system-ui, sans-serif';
    for (const lv of levels) {
      const price = fib.direction === 'BULL' ? fib.high - lv.ratio * span : fib.low + lv.ratio * span;
      const y = this.priceToY(price);
      if (y === null || y < 14 || y > maxY) continue;
      const col = lv.ratio >= 0.62 && lv.ratio <= 0.79 ? '#d97706' : '#94a3b8';
      ctx.strokeStyle = col;
      ctx.lineWidth = 0.85;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(left + rw, y);
      ctx.stroke();
      const txt = `${lv.label} (${price.toFixed(this.opts.getPrecision())})`;
      const tw = ctx.measureText(txt).width;
      const tx = Math.min(maxDrawW - tw - 4, left + rw + 4);
      const slot = this.reserveLabelRect(tx, y - 6, tw + 4, 12, 18, maxY, 16);
      if (slot) {
        ctx.fillStyle = col;
        ctx.fillText(txt, slot.x + 2, slot.y + 9.5);
      }
    }
    ctx.setLineDash([]);
    ctx.restore();
  }

  private drawAgentPosition(ctx: CanvasRenderingContext2D, maxDrawW: number, maxY: number, pos: AgentPosition) {
    const x1Raw = this.timeToX(pos.t1);
    if (x1Raw === null) return;
    const x1 = Math.max(0, x1Raw);
    const x2Raw = pos.t2 ? (this.timeToX(pos.t2) ?? x1 + 96) : Math.min(maxDrawW - 8, x1 + 96);
    const right = Math.min(maxDrawW - 4, Math.max(x1 + 32, x2Raw));
    const rw = right - x1;
    const yEntry = this.priceToY(pos.entry);
    const yStop = this.priceToY(pos.stop);
    const tpMain = pos.tp3 ?? pos.tp2 ?? pos.tp1 ?? (pos.side === 'LONG' ? pos.entry + 2 * Math.abs(pos.entry - pos.stop) : pos.entry - 2 * Math.abs(pos.entry - pos.stop));
    const yTp = this.priceToY(tpMain);
    if (yEntry === null || yStop === null || yTp === null) return;

    const prec = this.opts.getPrecision();
    const risk = Math.abs(pos.entry - pos.stop);
    const reward = Math.abs(tpMain - pos.entry);
    const rr = risk > 0 ? reward / risk : 2.0;

    ctx.save();
    const clampY = (y: number) => Math.max(4, Math.min(maxY + 12, y));
    // Clean borderless TradingView-style Profit & Stop boxes clamped to viewport
    const tpBoxTop = Math.min(clampY(yEntry), clampY(yTp));
    const tpBoxBot = Math.max(clampY(yEntry), clampY(yTp));
    ctx.fillStyle = 'rgba(38, 166, 154, 0.24)';
    ctx.fillRect(x1, tpBoxTop, rw, Math.max(2, tpBoxBot - tpBoxTop));

    const slBoxTop = Math.min(clampY(yEntry), clampY(yStop));
    const slBoxBot = Math.max(clampY(yEntry), clampY(yStop));
    ctx.fillStyle = 'rgba(239, 83, 80, 0.18)';
    ctx.fillRect(x1, slBoxTop, rw, Math.max(2, slBoxBot - slBoxTop));

    // Entry divider + subtle diagonal target projection (like GTrader Position tool)
    ctx.strokeStyle = 'rgba(100, 116, 139, 0.7)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x1, yEntry);
    ctx.lineTo(x1 + rw, yEntry);
    ctx.stroke();

    ctx.strokeStyle = 'rgba(100, 116, 139, 0.42)';
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(x1, yEntry);
    ctx.lineTo(x1 + rw, clampY(yTp));
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.font = '600 10px Inter, system-ui, sans-serif';
    const placeTag = (yRef: number, txt: string, accent: string) => {
      const clampedRef = Math.max(18, Math.min(maxY - 2, yRef));
      const tw = ctx.measureText(txt).width;
      const pw = tw + 10;
      const placeRight = x1 + rw + pw + 8 <= maxDrawW;
      const rawX = placeRight ? x1 + rw + 4 : Math.max(6, x1 - pw - 4);
      const slot = this.reserveLabelRect(rawX, clampedRef - 8, pw, 16, 18, maxY, 32);
      if (slot) {
        this.drawCompactTag(ctx, slot.x, slot.y + 8, txt, accent);
      }
    };

    for (const [tag, tpVal] of [['TP1', pos.tp1], ['TP2', pos.tp2]] as const) {
      if (tpVal == null || Math.abs(tpVal - tpMain) < 1e-6) continue;
      const yMid = this.priceToY(tpVal);
      if (yMid === null) continue;
      if (yMid >= 4 && yMid <= maxY + 8) {
        ctx.strokeStyle = 'rgba(38, 166, 154, 0.6)';
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(x1, yMid);
        ctx.lineTo(x1 + rw, yMid);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      placeTag(yMid, `${tag} ${tpVal.toFixed(prec)}`, '#10b981');
    }

    placeTag(yTp, `TP ${tpMain.toFixed(prec)}`, '#10b981');
    placeTag(yEntry, `${pos.label || pos.side} ${pos.entry.toFixed(prec)} · 1:${rr.toFixed(1)}`, '#3b82f6');
    placeTag(yStop, `SL ${pos.stop.toFixed(prec)}`, '#ef4444');
    ctx.restore();
  }

  private drawCallout(ctx: CanvasRenderingContext2D, co: AgentCallout, maxDrawW: number, maxY: number) {
    const x = this.timeToX(co.time);
    const y = this.priceToY(co.price);
    if (x === null || y === null) return;
    const isLight = this.opts.getTheme() === 'light';
    const accent = co.color || (isLight ? '#475569' : '#94a3b8');

    ctx.save();
    ctx.font = '500 10.5px Inter, system-ui, sans-serif';
    const tw = ctx.measureText(co.text).width;
    const bw = tw + 12;
    const bh = 18;
    const rawX = Math.max(8, Math.min(maxDrawW - bw - 6, x - bw / 2));
    const slot = this.reserveLabelRect(rawX, Math.max(20, y - 18), bw, bh, 18, maxY, 48);
    if (!slot) {
      ctx.restore();
      return;
    }

    if (co.target_time != null && co.target_price != null) {
      const tx = this.timeToX(co.target_time);
      const ty = this.priceToY(co.target_price);
      if (tx !== null && ty !== null) {
        const ax = Math.max(slot.x + 6, Math.min(slot.x + bw - 6, tx));
        const ay = ty >= slot.y + bh / 2 ? slot.y + bh : slot.y;
        this.drawCurvedArrow(ctx, ax, ay, Math.min(maxDrawW, tx), ty, accent, 1.25);
      }
    }

    ctx.fillStyle = isLight ? 'rgba(255, 255, 255, 0.92)' : 'rgba(17, 19, 23, 0.88)';
    ctx.strokeStyle = isLight ? 'rgba(148, 163, 184, 0.55)' : 'rgba(148, 163, 184, 0.40)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(slot.x, slot.y, bw, bh, 4);
    ctx.fill();
    ctx.stroke();

    // Subtle colored left accent bar
    ctx.fillStyle = accent;
    ctx.fillRect(slot.x, slot.y + 3, 2.5, bh - 6);

    ctx.fillStyle = isLight ? '#1e293b' : '#f1f5f9';
    ctx.fillText(co.text, slot.x + 7, slot.y + 12.5);
    ctx.restore();
  }

  private drawUserItem(
    ctx: CanvasRenderingContext2D,
    maxDrawW: number,
    maxY: number,
    d: UserDrawing,
    selected: boolean,
    isDraft = false,
  ) {
    const prec = this.opts.getPrecision();
    const baseColor = selected ? '#f59e0b' : '#4b8bff';
    ctx.save();
    if (isDraft) ctx.globalAlpha = 0.82;

    if (d.tool === 'hline' && d.points[0]) {
      const y = this.priceToY(d.points[0].price);
      if (y !== null) {
        ctx.strokeStyle = baseColor;
        ctx.lineWidth = selected ? 2 : 1.5;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(maxDrawW, y);
        ctx.stroke();
        this.drawCompactTag(ctx, maxDrawW - 64, y, d.points[0].price.toFixed(prec), baseColor);
      }
    } else if (d.tool === 'line' && d.points.length >= 2) {
      const x1 = this.timeToX(d.points[0].time);
      const y1 = this.priceToY(d.points[0].price);
      const x2 = this.timeToX(d.points[1].time);
      const y2 = this.priceToY(d.points[1].price);
      if (x1 !== null && y1 !== null && x2 !== null && y2 !== null) {
        ctx.strokeStyle = baseColor;
        ctx.lineWidth = selected ? 2.2 : 1.7;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
        this.drawHandle(ctx, x1, y1, baseColor);
        this.drawHandle(ctx, x2, y2, baseColor);
      }
    } else if (d.tool === 'arrow' && d.points.length >= 2) {
      const x1 = this.timeToX(d.points[0].time);
      const y1 = this.priceToY(d.points[0].price);
      const x2 = this.timeToX(d.points[1].time);
      const y2 = this.priceToY(d.points[1].price);
      if (x1 !== null && y1 !== null && x2 !== null && y2 !== null) {
        this.drawCurvedArrow(ctx, x1, y1, x2, y2, baseColor, selected ? 2.1 : 1.6);
      }
    } else if (d.tool === 'zone' && d.points.length >= 2) {
      const x1 = this.timeToX(d.points[0].time);
      const y1 = this.priceToY(d.points[0].price);
      const x2 = this.timeToX(d.points[1].time);
      const y2 = this.priceToY(d.points[1].price);
      if (x1 !== null && y1 !== null && x2 !== null && y2 !== null) {
        const left = Math.min(x1, x2);
        const top = Math.min(y1, y2);
        const rw = Math.max(4, Math.abs(x2 - x1));
        const rh = Math.max(4, Math.abs(y2 - y1));
        ctx.fillStyle = 'rgba(75, 139, 255, 0.16)';
        ctx.fillRect(left, top, rw, rh);
        ctx.strokeStyle = baseColor;
        ctx.lineWidth = selected ? 2 : 1.2;
        ctx.strokeRect(left, top, rw, rh);
        ctx.setLineDash([4, 3]);
        ctx.beginPath();
        ctx.moveTo(left, top + rh / 2);
        ctx.lineTo(left + rw, top + rh / 2);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    } else if ((d.tool === 'long' || d.tool === 'short') && d.points.length >= 2) {
      const box = this.computeRrBox(d.tool, d.points[0], d.points[1]);
      this.drawAgentPosition(ctx, maxDrawW, maxY, {
        side: d.tool === 'long' ? 'LONG' : 'SHORT',
        t1: Math.min(d.points[0].time, d.points[1].time),
        t2: Math.max(d.points[0].time, d.points[1].time),
        entry: box.entry,
        stop: box.stop,
        tp1: box.tp,
        label: d.tool.toUpperCase(),
      });
    } else if (d.tool === 'fib' && d.points.length >= 2) {
      const hi = Math.max(d.points[0].price, d.points[1].price);
      const lo = Math.min(d.points[0].price, d.points[1].price);
      const dir = d.points[0].price <= d.points[1].price ? 'BULL' : 'BEAR';
      this.drawFibBox(ctx, maxDrawW, maxY, {
        t1: d.points[0].time,
        t2: d.points[1].time,
        high: hi,
        low: lo,
        direction: dir,
      });
    } else if ((d.tool === 'path' || d.tool === 'brush') && d.points.length >= 2) {
      ctx.strokeStyle = d.tool === 'brush' ? '#e2a43b' : baseColor;
      ctx.lineWidth = d.tool === 'brush' ? 2.2 : 1.6;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.beginPath();
      let started = false;
      for (const pt of d.points) {
        const px = this.timeToX(pt.time);
        const py = this.priceToY(pt.price);
        if (px === null || py === null) continue;
        if (!started) {
          ctx.moveTo(px, py);
          started = true;
        } else {
          ctx.lineTo(px, py);
        }
      }
      ctx.stroke();
    } else if (d.tool === 'text' && d.points[0] && d.text) {
      this.drawCallout(
        ctx,
        {
          time: d.points[0].time,
          price: d.points[0].price,
          text: d.text,
          color: baseColor,
        },
        maxDrawW,
        maxY,
      );
    } else if (d.tool === 'measure' && d.points.length >= 2) {
      const p1 = d.points[0];
      const p2 = d.points[1];
      const x1 = this.timeToX(p1.time);
      const y1 = this.priceToY(p1.price);
      const x2 = this.timeToX(p2.time);
      const y2 = this.priceToY(p2.price);
      if (x1 !== null && y1 !== null && x2 !== null && y2 !== null) {
        const up = p2.price >= p1.price;
        const col = up ? '#26a69a' : '#ef5350';
        const left = Math.min(x1, x2);
        const top = Math.min(y1, y2);
        const rw = Math.max(4, Math.abs(x2 - x1));
        const rh = Math.max(4, Math.abs(y2 - y1));
        ctx.fillStyle = up ? 'rgba(38, 166, 154, 0.16)' : 'rgba(239, 83, 80, 0.16)';
        ctx.fillRect(left, top, rw, rh);
        ctx.strokeStyle = col;
        ctx.strokeRect(left, top, rw, rh);
        const dp = p2.price - p1.price;
        const pct = p1.price ? (dp / p1.price) * 100 : 0;
        const label = `${dp >= 0 ? '+' : ''}${dp.toFixed(prec)} (${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%)`;
        this.drawCompactTag(ctx, left + rw / 2 - 48, top + rh / 2, label, col);
      }
    }

    ctx.restore();
  }

  private drawHandle(ctx: CanvasRenderingContext2D, x: number, y: number, color: string) {
    ctx.fillStyle = '#ffffff';
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(x, y, 3.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }

  private drawCurvedArrow(
    ctx: CanvasRenderingContext2D,
    x1: number,
    y1: number,
    x2: number,
    y2: number,
    color: string,
    width: number,
  ) {
    const dx = x2 - x1;
    const dy = y2 - y1;
    const dist = Math.hypot(dx, dy);
    if (dist < 4) return;
    // Slight perpendicular curve reminiscent of handwritten chart callout arrows
    const curveOffset = Math.min(28, dist * 0.22) * (dx >= 0 ? -1 : 1);
    const nx = -dy / dist;
    const ny = dx / dist;
    const cx = (x1 + x2) / 2 + nx * curveOffset;
    const cy = (y1 + y2) / 2 + ny * curveOffset;

    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.quadraticCurveTo(cx, cy, x2, y2);
    ctx.stroke();

    // Open V-chevron tip aligned with tangent at t=1
    const angle = Math.atan2(y2 - cy, x2 - cx);
    const headLen = 7.5;
    ctx.beginPath();
    ctx.moveTo(x2 - headLen * Math.cos(angle - Math.PI / 6), y2 - headLen * Math.sin(angle - Math.PI / 6));
    ctx.lineTo(x2, y2);
    ctx.lineTo(x2 - headLen * Math.cos(angle + Math.PI / 6), y2 - headLen * Math.sin(angle + Math.PI / 6));
    ctx.stroke();
  }

  private drawCompactTag(ctx: CanvasRenderingContext2D, x: number, y: number, text: string, accent: string) {
    const isLight = this.opts.getTheme() === 'light';
    ctx.font = '600 10px Inter, system-ui, sans-serif';
    const tw = ctx.measureText(text).width;
    ctx.fillStyle = isLight ? 'rgba(255, 255, 255, 0.92)' : 'rgba(17, 19, 23, 0.88)';
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(x, y - 8, tw + 10, 16, 3);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = isLight ? '#111827' : '#f3f4f6';
    ctx.fillText(text, x + 5, y + 3.5);
  }
}
