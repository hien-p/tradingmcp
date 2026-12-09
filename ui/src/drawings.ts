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

export interface IctStructurePayload {
  swings: IctSwing[];
  levels: IctLevel[];
  zones: IctZone[];
  mss: IctMss[];
  dealing_range: DealingRange | null;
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

  private drawings: UserDrawing[] = [];
  private selectedId: string | null = null;
  private draftPoints: ChartPoint[] = [];
  private hoverPoint: ChartPoint | null = null;
  private isBrushing = false;

  private ictData: IctStructurePayload | null = null;
  private agentData: AgentAnnotationsPayload | null = null;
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
  }

  public setIctOverlay(ict: IctStructurePayload | null, showIct: boolean, showPdOte: boolean) {
    this.ictData = ict;
    this.showIct = showIct;
    this.showPdOte = showPdOte;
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

  private draw() {
    const dpr = window.devicePixelRatio || 1;
    const w = this.canvas.width / dpr;
    const h = this.canvas.height / dpr;
    const ctx = this.ctx;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    if (this.hidden) return;
    if (!this.opts.getChart() || !this.opts.getSeries() || this.opts.getCandles().length === 0) return;

    // 1. Dealing Range Premium/Discount & OTE
    if (this.showPdOte && this.ictData?.dealing_range) {
      this.drawDealingRange(ctx, w, this.ictData.dealing_range);
    }

    // 2. ICT Auto-Structure (Zones, Levels, MSS, Swings)
    if (this.showIct && this.ictData) {
      for (const z of this.ictData.zones) this.drawZoneRect(ctx, w, z);
      for (const lv of this.ictData.levels) this.drawLevelLine(ctx, w, lv);
      for (const m of this.ictData.mss) this.drawMssLine(ctx, m);
      this.drawSwings(ctx, this.ictData.swings);
    }

    // 3. Agent-provided Annotations
    if (this.agentData) {
      if (this.agentData.fib) this.drawFibBox(ctx, this.agentData.fib);
      for (const z of this.agentData.zones) this.drawZoneRect(ctx, w, z);
      for (const lv of this.agentData.levels) this.drawLevelLine(ctx, w, lv);
      for (const pos of this.agentData.positions) this.drawAgentPosition(ctx, w, pos);
      for (const co of this.agentData.callouts) this.drawCallout(ctx, co, w);
    }

    // 4. User Drawings + Active Draft Preview
    for (const d of this.drawings) {
      this.drawUserItem(ctx, w, d, d.id === this.selectedId);
    }
    if (this.activeTool !== 'select' && this.draftPoints.length > 0) {
      const pts = this.hoverPoint && this.activeTool !== 'brush'
        ? [...this.draftPoints, this.hoverPoint]
        : [...this.draftPoints];
      this.drawUserItem(ctx, w, { id: 'draft', tool: this.activeTool, points: pts }, false, true);
    }
  }

  private drawZoneRect(ctx: CanvasRenderingContext2D, w: number, z: IctZone) {
    const x1 = this.timeToX(z.t1);
    const x2Raw = this.timeToX(z.t2);
    const yTop = this.priceToY(z.top);
    const yBot = this.priceToY(z.bottom);
    if (x1 === null || yTop === null || yBot === null) return;
    const x2 = x2Raw !== null ? Math.max(x1 + 16, x2Raw) : w - 68;
    const rectW = Math.max(12, Math.min(w - 64, x2) - x1);
    const rectH = Math.max(2, yBot - yTop);

    let fill = 'rgba(75, 139, 255, 0.14)';
    let stroke = 'rgba(75, 139, 255, 0.55)';
    if (z.color) {
      fill = z.color;
      stroke = z.color;
    } else if (z.kind === 'UNICORN') {
      fill = 'rgba(168, 85, 247, 0.22)';
      stroke = 'rgba(168, 85, 247, 0.78)';
    } else if (z.kind === 'BPR') {
      fill = 'rgba(236, 72, 153, 0.18)';
      stroke = 'rgba(236, 72, 153, 0.72)';
    } else if (z.kind === 'OB' || z.kind === 'BB') {
      fill = z.direction === 'BULL' ? 'rgba(245, 158, 11, 0.16)' : 'rgba(239, 83, 80, 0.15)';
      stroke = z.direction === 'BULL' ? 'rgba(245, 158, 11, 0.68)' : 'rgba(239, 83, 80, 0.65)';
    } else if (z.direction === 'BULL') {
      fill = 'rgba(38, 166, 154, 0.15)';
      stroke = 'rgba(38, 166, 154, 0.55)';
    } else if (z.direction === 'BEAR') {
      fill = 'rgba(239, 83, 80, 0.14)';
      stroke = 'rgba(239, 83, 80, 0.55)';
    }

    ctx.save();
    ctx.fillStyle = fill;
    ctx.fillRect(x1, yTop, rectW, rectH);
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1;
    ctx.strokeRect(x1, yTop, rectW, rectH);

    if (z.show_midline !== false && rectH >= 6) {
      const yMid = (yTop + yBot) / 2;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(x1, yMid);
      ctx.lineTo(x1 + rectW, yMid);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    ctx.font = '600 10px Inter, system-ui, sans-serif';
    ctx.fillStyle = this.opts.getTheme() === 'light' ? '#1f2937' : '#e5e7eb';
    ctx.fillText(z.label, x1 + 4, yTop + Math.min(11, Math.max(9, rectH - 2)));
    ctx.restore();
  }

  private drawLevelLine(ctx: CanvasRenderingContext2D, w: number, lv: IctLevel) {
    const y = this.priceToY(lv.price);
    if (y === null) return;
    const x1 = lv.t1 ? (this.timeToX(lv.t1) ?? 0) : 0;
    const x2 = lv.t2 ? Math.min(w - 64, Math.max(x1 + 30, this.timeToX(lv.t2) ?? w - 64)) : w - 64;

    ctx.save();
    ctx.strokeStyle = lv.color || '#4b8bff';
    ctx.lineWidth = 1.2;
    if (lv.style === 'dashed') ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.moveTo(x1, y);
    ctx.lineTo(x2, y);
    ctx.stroke();
    ctx.setLineDash([]);

    const label = `${lv.label} ${lv.price.toFixed(this.opts.getPrecision())}`;
    ctx.font = '600 10px Inter, system-ui, sans-serif';
    const tw = ctx.measureText(label).width;
    const lx = Math.max(4, x2 - tw - 10);
    ctx.fillStyle = lv.color || '#4b8bff';
    ctx.fillRect(lx, y - 14, tw + 8, 13);
    ctx.fillStyle = '#ffffff';
    ctx.fillText(label, lx + 4, y - 4);
    ctx.restore();
  }

  private drawMssLine(ctx: CanvasRenderingContext2D, m: IctMss) {
    const x1 = this.timeToX(m.t1);
    const x2 = this.timeToX(m.t2);
    const y = this.priceToY(m.price);
    if (x1 === null || x2 === null || y === null) return;

    const color = m.direction === 'BULL' ? '#26a69a' : '#ef5350';
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(x1, y);
    ctx.lineTo(Math.max(x1 + 18, x2), y);
    ctx.stroke();
    ctx.font = '700 10px Inter, system-ui, sans-serif';
    ctx.fillStyle = color;
    ctx.fillText(m.label, (x1 + x2) / 2 - 14, m.direction === 'BULL' ? y - 4 : y + 11);
    ctx.restore();
  }

  private drawSwings(ctx: CanvasRenderingContext2D, swings: IctSwing[]) {
    ctx.save();
    ctx.font = '600 9px Inter, system-ui, sans-serif';
    for (const s of swings) {
      const x = this.timeToX(s.time);
      const y = this.priceToY(s.price);
      if (x === null || y === null) continue;
      const isSh = s.kind === 'SH';
      ctx.fillStyle = isSh ? '#ef5350' : '#26a69a';
      ctx.beginPath();
      ctx.arc(x, y + (isSh ? -4 : 4), 2.5, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  private drawDealingRange(ctx: CanvasRenderingContext2D, w: number, dr: DealingRange) {
    const x1 = Math.max(0, this.timeToX(dr.t1) ?? 0);
    const x2 = Math.min(w - 64, this.timeToX(dr.t2) ?? w - 64);
    const yHi = this.priceToY(dr.high);
    const yLo = this.priceToY(dr.low);
    const yEq = this.priceToY(dr.equilibrium);
    const y62 = this.priceToY(dr.ote_62);
    const y705 = this.priceToY(dr.ote_705);
    const y79 = this.priceToY(dr.ote_79);
    if (yHi === null || yLo === null || yEq === null) return;

    const rw = Math.max(40, x2 - x1);
    ctx.save();
    // Premium (top 50%)
    ctx.fillStyle = 'rgba(239, 83, 80, 0.07)';
    ctx.fillRect(x1, yHi, rw, yEq - yHi);
    // Discount (bottom 50%)
    ctx.fillStyle = 'rgba(38, 166, 154, 0.07)';
    ctx.fillRect(x1, yEq, rw, yLo - yEq);

    // OTE 0.62..0.79 band
    if (y62 !== null && y79 !== null) {
      const topOte = Math.min(y62, y79);
      const hOte = Math.max(2, Math.abs(y79 - y62));
      ctx.fillStyle = 'rgba(226, 164, 59, 0.16)';
      ctx.fillRect(x1, topOte, rw, hOte);
    }

    ctx.font = '600 10px Inter, system-ui, sans-serif';
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = '#94a3b8';
    ctx.beginPath();
    ctx.moveTo(x1, yEq);
    ctx.lineTo(x1 + rw, yEq);
    ctx.stroke();
    ctx.fillStyle = '#94a3b8';
    ctx.fillText(`Eq 50% (${dr.equilibrium.toFixed(this.opts.getPrecision())})`, x1 + 6, yEq - 4);

    if (y705 !== null) {
      ctx.strokeStyle = '#e2a43b';
      ctx.beginPath();
      ctx.moveTo(x1, y705);
      ctx.lineTo(x1 + rw, y705);
      ctx.stroke();
      ctx.fillStyle = '#e2a43b';
      ctx.fillText(`OTE 0.705 (${dr.ote_705.toFixed(this.opts.getPrecision())})`, x1 + 6, y705 - 4);
    }
    ctx.setLineDash([]);
    ctx.restore();
  }

  private drawFibBox(ctx: CanvasRenderingContext2D, fib: AgentFib) {
    const x1 = this.timeToX(fib.t1);
    const x2 = this.timeToX(fib.t2);
    const yHi = this.priceToY(fib.high);
    const yLo = this.priceToY(fib.low);
    if (x1 === null || x2 === null || yHi === null || yLo === null) return;
    const span = fib.high - fib.low;
    const left = Math.min(x1, x2);
    const rw = Math.max(40, Math.abs(x2 - x1));
    const levels = [
      { ratio: 0, label: '0' },
      { ratio: 0.5, label: '0.5 Eq' },
      { ratio: 0.62, label: '0.62' },
      { ratio: 0.705, label: '0.705 OTE' },
      { ratio: 0.79, label: '0.79' },
      { ratio: 1, label: '1.0' },
    ];
    ctx.save();
    ctx.font = '600 10px Inter, system-ui, sans-serif';
    for (const lv of levels) {
      const price = fib.direction === 'BULL' ? fib.high - lv.ratio * span : fib.low + lv.ratio * span;
      const y = this.priceToY(price);
      if (y === null) continue;
      ctx.strokeStyle = lv.ratio >= 0.62 && lv.ratio <= 0.79 ? '#e2a43b' : '#94a3b8';
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(left + rw, y);
      ctx.stroke();
      ctx.fillStyle = ctx.strokeStyle;
      ctx.fillText(`${lv.label} (${price.toFixed(this.opts.getPrecision())})`, left + rw + 4, y + 3);
    }
    ctx.setLineDash([]);
    ctx.restore();
  }

  private drawAgentPosition(ctx: CanvasRenderingContext2D, w: number, pos: AgentPosition) {
    const x1 = this.timeToX(pos.t1);
    if (x1 === null) return;
    const x2 = pos.t2 ? (this.timeToX(pos.t2) ?? x1 + 120) : Math.min(w - 72, x1 + 120);
    const rw = Math.max(36, x2 - x1);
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
    // Profit box
    ctx.fillStyle = 'rgba(38, 166, 154, 0.22)';
    ctx.fillRect(x1, Math.min(yEntry, yTp), rw, Math.abs(yTp - yEntry));
    ctx.strokeStyle = '#26a69a';
    ctx.strokeRect(x1, Math.min(yEntry, yTp), rw, Math.abs(yTp - yEntry));

    // Stop box
    ctx.fillStyle = 'rgba(239, 83, 80, 0.22)';
    ctx.fillRect(x1, Math.min(yEntry, yStop), rw, Math.abs(yStop - yEntry));
    ctx.strokeStyle = '#ef5350';
    ctx.strokeRect(x1, Math.min(yEntry, yStop), rw, Math.abs(yStop - yEntry));

    const labelX = x1 + rw + 125 > w - 68 ? Math.max(6, x1 - 4) : x1 + rw + 4;
    const alignLeft = x1 + rw + 125 > w - 68;

    // Optional intermediate TP1 / TP2 lines
    for (const [tag, tpVal] of [['TP1', pos.tp1], ['TP2', pos.tp2]] as const) {
      if (tpVal == null) continue;
      const yMid = this.priceToY(tpVal);
      if (yMid === null) continue;
      ctx.strokeStyle = '#26a69a';
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(x1, yMid);
      ctx.lineTo(x1 + rw, yMid);
      ctx.stroke();
      ctx.setLineDash([]);
      const txt = `${tag} ${tpVal.toFixed(prec)}`;
      const px = alignLeft ? Math.max(6, labelX - ctx.measureText(txt).width - 12) : labelX;
      this.drawPricePill(ctx, px, yMid, txt, '#26a69a');
    }

    const entryTxt = `${pos.label || pos.side} ${pos.entry.toFixed(prec)} (1:${rr.toFixed(1)})`;
    const stopTxt = `SL ${pos.stop.toFixed(prec)}`;
    const tpTxt = `TP ${tpMain.toFixed(prec)}`;
    this.drawPricePill(ctx, alignLeft ? Math.max(6, labelX - ctx.measureText(entryTxt).width - 12) : labelX, yEntry, entryTxt, '#4b8bff');
    this.drawPricePill(ctx, alignLeft ? Math.max(6, labelX - ctx.measureText(stopTxt).width - 12) : labelX, yStop, stopTxt, '#ef5350');
    this.drawPricePill(ctx, alignLeft ? Math.max(6, labelX - ctx.measureText(tpTxt).width - 12) : labelX, yTp, tpTxt, '#26a69a');
    ctx.restore();
  }

  private drawCallout(ctx: CanvasRenderingContext2D, co: AgentCallout, maxW: number) {
    const x = this.timeToX(co.time);
    const y = this.priceToY(co.price);
    if (x === null || y === null) return;
    const color = co.color || '#4b8bff';
    ctx.save();
    if (co.target_time != null && co.target_price != null) {
      const tx = this.timeToX(co.target_time);
      const ty = this.priceToY(co.target_price);
      if (tx !== null && ty !== null) {
        this.drawArrowSegment(ctx, x, y, tx, ty, color, 1.5);
      }
    }
    ctx.font = '600 11px Inter, system-ui, sans-serif';
    const tw = ctx.measureText(co.text).width;
    const bx = Math.max(6, Math.min(maxW - tw - 82, x - 6));
    const by = Math.max(6, y - 16);
    ctx.fillStyle = this.opts.getTheme() === 'light' ? 'rgba(255,255,255,0.94)' : 'rgba(20,24,31,0.92)';
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.roundRect(bx, by, tw + 12, 18, 4);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = this.opts.getTheme() === 'light' ? '#111827' : '#f3f4f6';
    ctx.fillText(co.text, bx + 6, by + 13);
    ctx.restore();
  }

  private drawUserItem(
    ctx: CanvasRenderingContext2D,
    w: number,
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
        ctx.lineTo(w - 64, y);
        ctx.stroke();
        this.drawPricePill(ctx, w - 135, y, d.points[0].price.toFixed(prec), baseColor);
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
        this.drawArrowSegment(ctx, x1, y1, x2, y2, baseColor, selected ? 2.2 : 1.8);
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
      this.drawAgentPosition(ctx, w, {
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
      this.drawFibBox(ctx, {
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
      this.drawCallout(ctx, {
        time: d.points[0].time,
        price: d.points[0].price,
        text: d.text,
        color: baseColor,
      }, w);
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
        this.drawPricePill(ctx, left + rw / 2 - 48, top + rh / 2, label, col);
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

  private drawArrowSegment(
    ctx: CanvasRenderingContext2D,
    x1: number,
    y1: number,
    x2: number,
    y2: number,
    color: string,
    width: number,
  ) {
    const angle = Math.atan2(y2 - y1, x2 - x1);
    const headLen = 9;
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - headLen * Math.cos(angle - Math.PI / 6), y2 - headLen * Math.sin(angle - Math.PI / 6));
    ctx.lineTo(x2 - headLen * Math.cos(angle + Math.PI / 6), y2 - headLen * Math.sin(angle + Math.PI / 6));
    ctx.closePath();
    ctx.fill();
  }

  private drawPricePill(ctx: CanvasRenderingContext2D, x: number, y: number, text: string, bg: string) {
    ctx.font = '600 10px Inter, system-ui, sans-serif';
    const tw = ctx.measureText(text).width;
    ctx.fillStyle = bg;
    ctx.beginPath();
    ctx.roundRect(x, y - 8, tw + 10, 16, 3);
    ctx.fill();
    ctx.fillStyle = '#ffffff';
    ctx.fillText(text, x + 5, y + 3.5);
  }
}
