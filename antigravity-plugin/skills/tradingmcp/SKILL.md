---
name: tradingmcp
description: Visual interactive trading charts and market analysis via TradingMCP in Antigravity (candlesticks, technical indicators, smart money flow, strategy backtests, options chains, and sentiment).
---

# TradingMCP for Antigravity

Use the `tradingmcp_tradingmcp` MCP server whenever the user asks to view a chart, check live prices, run technical or smart money analysis, inspect options chains, backtest strategies, or read market sentiment.

## Interactive Charts Inside Antigravity

Call `trading_chart` whenever the user wants to see price action, technical levels, smart money decomposition, or backtest trade markers on an interactive chart:

1. **Inline or Side Pane**: `trading_chart` renders an interactive candlestick chart directly in Antigravity with timeframe switching (`5m`, `15m`, `1h`, `1d`, `1wk`), range switching (`5d` through `2y`), indicator overlays (`ema20`, `ema50`, `sma200`, `bollinger`, `supertrend`, `donchian`), lower panes (`rsi`, `macd`, `smart_money`, `equity`), and strategy trade markers.
2. **All Arguments Optional**: When opened from the Antigravity side pane or sidebar, `trading_chart` runs with `{}` and defaults to `BTC-USD` (`6mo`, `1d`, `ema20,ema50,volume,rsi`).
3. **Spot Metals**: Pass `XAUUSD` or `XAGUSD` directly; TradingMCP maps them to `GC=F` or `SI=F` front month futures and surfaces a clear notice.
4. **Exchange Tickers**: Pass `exchange="EGX"`, `exchange="BIST"`, or `exchange="TADAWUL"` for bare local tickers (`COMI`, `THYAO`).

## Analytical Tools

1. **Quotes and Macro**: `yahoo_price`, `market_snapshot`, `bitcoin_market_pulse`, `stock_extended_hours`.
2. **Options Flow**: `stock_options_chain`, `stock_options_unusual_activity`.
3. **Smart Money**: `smart_money_analysis`, `egx_smart_money_scanner`.
4. **Backtesting**: `backtest_strategy`, `compare_strategies`, `walk_forward_backtest_strategy`.
5. **News and Sentiment**: `market_sentiment`, `financial_news` (requires `MARKETAUX_API_KEY`).

## Response Guidelines

1. Prefer calling `trading_chart` alongside `yahoo_price` or `compare_strategies` when the user asks for visual analysis or trade setups.
2. State the exact timeframe, period, and data source (`Yahoo Finance`, or front month futures for spot metal aliases) in your summary.
3. Include the standard reminder on backtests that past performance does not guarantee future results.
