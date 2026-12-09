---
name: tradingmcp
description: Visual interactive trading charts, cross-source broker price audits, OpenBB macro and fundamentals, US Congress stock disclosures, smart money flow, and strategy backtests via TradingMCP in Antigravity.
---

# TradingMCP for Antigravity

Use the `tradingmcp_tradingmcp` MCP server whenever the user asks to view a chart, cross check broker prices against Spot and LSE Terminal datasets, read OpenBB style macro regimes or fundamentals, track US Congress stock trades, inspect options chains, backtest strategies, or check news sentiment.

## Interactive Charts Inside Antigravity

Call `trading_chart` whenever the user wants to see price action, technical levels, smart money decomposition, or backtest trade markers on an interactive chart:

1. **Inline or Side Pane**: `trading_chart` renders an interactive candlestick chart directly in Antigravity with a left TradingView drawing toolbar (trendline, H line, zone box with 50% midline, Long/Short R:R box, Fib OTE, arrow, multi point path, brush, callout note, ruler, magnet snap), timeframe switching (`5m`, `15m`, `1h`, `4h`, `1d`, `1wk`), range switching (`5d` through `2y`), selectable candle feeds (`auto`, `broker`, `hyperliquid`, `lse`, `yahoo`), an in chart cross source comparison strip, indicator overlays (`ema20`, `ema50`, `sma200`, `bollinger`, `supertrend`, `donchian`, `ict`, `pd_ote`), a `5Q` desk read overlay, lower panes (`rsi`, `macd`, `smart_money`, `equity`), and agent drawn `annotations` (zones, levels, Entry/SL/TP boxes, and numbered post mortem callouts).
2. **All Arguments Optional**: When opened from the Antigravity side pane or sidebar, `trading_chart` runs with `{}` and defaults to `BTC-USD` (`6mo`, `1d`, `ema20,ema50,volume,rsi`).
3. **Spot Metals**: Pass `XAUUSD` or `XAGUSD` directly; `auto` and `broker` align candles to live local MT5 broker or `Swissquote` Spot, `hyperliquid` loads `xyz:GOLD` / `xyz:SILVER` candles on demand, `lse` loads local LSE Terminal CSVs, and `yahoo` shows raw `GC=F` / `SI=F` front month futures.
4. **Exchange Tickers**: Pass `exchange="EGX"`, `exchange="BIST"`, or `exchange="TADAWUL"` for bare local tickers (`COMI`, `THYAO`).

## Analytical, Macro, Cross Audit & Congress Tools

1. **Cross Source Price Audit**: `cross_source_price_audit` compares live quotes across optional local MT5 brokers, Propr marks, Hyperliquid WS tape, Swissquote Interbank Spot, Hyperliquid candles, Yahoo Finance, and LSE Terminal CSV history.
2. **OpenBB Macro and Fundamentals**: `openbb_macro_fundamentals` reports VIX term structure, US Treasury yields, DXY, HYG/LQD credit, Spot vs COMEX Gold basis, and optional equity fundamentals (zero key public feeds or `TRADINGMCP_OPENBB_API_URL` bridge).
3. **US Congress Disclosures**: `congress_trades` queries Capitol API (`https://api.capitol.crnicholson.com` or `TRADINGMCP_CAPITOL_API_URL`) for US House PTR stock filings, lag days, dollar ranges, and net buy/sell bias.
4. **Quotes and Macro**: `yahoo_price`, `market_snapshot`, `bitcoin_market_pulse`, `stock_extended_hours`.
5. **Options Flow**: `stock_options_chain`, `stock_options_unusual_activity`.
6. **Smart Money**: `smart_money_analysis`, `egx_smart_money_scanner`.
7. **Backtesting**: `backtest_strategy`, `compare_strategies`, `walk_forward_backtest_strategy`.
8. **News and Sentiment**: `market_sentiment`, `financial_news` (requires `MARKETAUX_API_KEY`).

## Response Guidelines

1. Prefer calling `trading_chart` alongside `cross_source_price_audit`, `openbb_macro_fundamentals`, or `congress_trades` when the user asks for multi source market context.
2. State the exact timeframe, period, and feed (`Spot`, `LSE Terminal`, `MT5`, `OpenBB`, `Capitol API`, or `Yahoo Finance`) in your summary.
3. Include the standard reminder on backtests and Congress filings that past disclosures or backtest performance do not guarantee future results.
