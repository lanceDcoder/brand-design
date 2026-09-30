import { db } from "@/db";
import {
  accounts,
  auditLogs,
  backtestRuns,
  bots,
  orders,
  positions,
  riskEvents,
  signals,
  strategies,
  symbols,
  trades,
} from "@/db/schema";
import { desc, eq } from "drizzle-orm";
import {
  calculateCurrencyExposure,
  calculateLotSize,
  getActiveSessionsUTC,
  INITIAL_FOREX_SYMBOLS,
  resolveCanonicalSymbol,
  runBacktestSimulation,
  STRATEGY_CATALOG,
} from "./engine";

let seedPromise: Promise<void> | null = null;

export async function ensureSeeded(): Promise<void> {
  if (seedPromise) {
    return seedPromise;
  }
  seedPromise = (async () => {
    try {
      const existingAccounts = await db.select().from(accounts).limit(1);
      if (existingAccounts.length > 0) {
        return;
      }

      // 1. Seed Account (DEMO by default; LIVE locked)
      await db.insert(accounts).values({
        broker: "MetaQuotes-MT5-Demo",
        accountNumber: "10049281",
        environment: "DEMO",
        balance: 101245.5,
        initialBalance: 100000.0,
        highWaterMark: 101680.0,
        startingDailyEquity: 100890.0,
        equity: 101432.8,
        margin: 3185.0,
        freeMargin: 98247.8,
        currency: "USD",
        leverage: 100,
        mt5Connected: true,
        mt5TerminalMode: "MT5_ADAPTER_SIM_BRIDGE",
        emergencyStop: false,
        drawdownLocked: false,
        dailyLossHalted: false,
        liveUnlocked: false,
        maxRiskPerTradePct: 1.0,
        maxDailyLossPct: 3.0,
        maxDrawdownPct: 10.0,
        maxOpenPositions: 8,
        maxPositionsPerSymbol: 2,
        maxCurrencyExposurePct: 25.0,
        defaultMaxSpreadPips: 2.5,
        staleTickSeconds: 30,
      });

      // 2. Seed 20 Forex Symbols (7 Majors + 13 Crosses)
      await db.insert(symbols).values(
        INITIAL_FOREX_SYMBOLS.map((s) => ({
          canonicalSymbol: s.canonicalSymbol,
          brokerSymbol: s.brokerSymbol,
          baseCurrency: s.baseCurrency,
          quoteCurrency: s.quoteCurrency,
          category: s.category,
          digits: s.digits,
          point: s.point,
          pipSize: s.pipSize,
          tickSize: s.tickSize,
          tickValue: s.tickValue,
          contractSize: s.contractSize,
          minVolume: s.minVolume,
          maxVolume: s.maxVolume,
          volumeStep: s.volumeStep,
          maxSpreadPips: s.maxSpreadPips,
          bid: s.bid,
          ask: s.ask,
          spreadPips: s.spreadPips,
          dailyChangePct: s.dailyChangePct,
          enabled: true,
        }))
      );

      // 3. Seed 5 Strategies with Schemas
      await db.insert(strategies).values(
        STRATEGY_CATALOG.map((st) => ({
          id: st.id,
          name: st.name,
          version: st.version,
          description: st.description,
          configuration: st.configuration,
          schema: st.schema,
          enabled: true,
        }))
      );

      // 4. Seed Initial Bots
      await db.insert(bots).values([
        {
          id: "BOT-EURUSD-TREND",
          name: "EURUSD H1 Trend Follower",
          strategy: "TREND_FOLLOWING",
          strategyVersion: "1.2.0",
          configVersion: 2,
          symbol: "EURUSD",
          brokerSymbol: "EURUSDm",
          timeframe: "H1",
          environment: "DEMO",
          status: "RUNNING",
          riskPerTradePct: 0.5,
          maxPositions: 2,
          maxDailyLossPct: 2.0,
          maxSpreadPips: 1.6,
          allowedSessions: ["LONDON", "NEW_YORK", "LONDON_NY_OVERLAP"],
          configuration: STRATEGY_CATALOG[0].configuration,
          todayPnl: 342.5,
          totalPnl: 845.2,
          openPositionsCount: 1,
          lastSignal: "BUY: EMA(9/21) bullish alignment with ADX=26.4",
        },
        {
          id: "BOT-GBPUSD-BRK",
          name: "GBPUSD M15 London Breakout",
          strategy: "BREAKOUT",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "GBPUSD",
          brokerSymbol: "GBPUSDm",
          timeframe: "M15",
          environment: "DEMO",
          status: "RUNNING",
          riskPerTradePct: 0.5,
          maxPositions: 2,
          maxDailyLossPct: 2.0,
          maxSpreadPips: 1.8,
          allowedSessions: ["LONDON", "LONDON_NY_OVERLAP"],
          configuration: STRATEGY_CATALOG[1].configuration,
          todayPnl: 195.0,
          totalPnl: 512.8,
          openPositionsCount: 1,
          lastSignal: "BUY: Bullish breakout above 20-bar high (1.26690)",
        },
        {
          id: "BOT-USDJPY-MR",
          name: "USDJPY H1 Mean Reversion",
          strategy: "MEAN_REVERSION",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "USDJPY",
          brokerSymbol: "USDJPYm",
          timeframe: "H1",
          environment: "DEMO",
          status: "RUNNING",
          riskPerTradePct: 0.4,
          maxPositions: 2,
          maxDailyLossPct: 1.5,
          maxSpreadPips: 1.6,
          allowedSessions: ["ASIAN", "LONDON", "NEW_YORK"],
          configuration: STRATEGY_CATALOG[2].configuration,
          todayPnl: -84.2,
          totalPnl: 215.4,
          openPositionsCount: 1,
          lastSignal: "SELL: Overbought Mean Reversion RSI=72.4 & Upper BB touch",
        },
        {
          id: "BOT-AUDUSD-GRID",
          name: "AUDUSD H1 Bounded Grid",
          strategy: "GRID",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "AUDUSD",
          brokerSymbol: "AUDUSDm",
          timeframe: "H1",
          environment: "PAPER",
          status: "RUNNING",
          riskPerTradePct: 0.35,
          maxPositions: 4,
          maxDailyLossPct: 1.5,
          maxSpreadPips: 1.8,
          allowedSessions: ["ALL"],
          configuration: STRATEGY_CATALOG[3].configuration,
          todayPnl: 68.4,
          totalPnl: 194.0,
          openPositionsCount: 1,
          lastSignal: "BUY: Grid lower level #1 triggered (-15.0 pips from anchor)",
        },
        {
          id: "BOT-EURJPY-DCA",
          name: "EURJPY H4 Controlled DCA",
          strategy: "DCA",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "EURJPY",
          brokerSymbol: "EURJPYm",
          timeframe: "H4",
          environment: "PAPER",
          status: "PAUSED",
          riskPerTradePct: 0.4,
          maxPositions: 3,
          maxDailyLossPct: 2.0,
          maxSpreadPips: 2.2,
          allowedSessions: ["LONDON", "NEW_YORK"],
          configuration: STRATEGY_CATALOG[4].configuration,
          todayPnl: 0.0,
          totalPnl: -127.9,
          openPositionsCount: 0,
          lastSignal: "HOLD: Paused by operator after volatility spike",
        },
      ]);

      // 5. Seed Open Positions (DEMO + PAPER)
      await db.insert(positions).values([
        {
          id: "MT5-POS-884120A",
          brokerPositionId: "MT5-POS-884120A",
          botId: "BOT-EURUSD-TREND",
          botName: "EURUSD H1 Trend Follower",
          strategy: "TREND_FOLLOWING",
          configVersion: 2,
          symbol: "EURUSD",
          brokerSymbol: "EURUSDm",
          timeframe: "H1",
          side: "BUY",
          volume: 1.25,
          entryPrice: 1.08310,
          currentPrice: 1.08452,
          stopLoss: 1.08110,
          takeProfit: 1.08750,
          unrealizedPnl: 177.5,
          commission: 8.75,
          swap: -1.2,
          riskAtEntry: 0.5,
          equityAtEntry: 100890.0,
          environment: "DEMO",
        },
        {
          id: "MT5-POS-884155B",
          brokerPositionId: "MT5-POS-884155B",
          botId: "BOT-GBPUSD-BRK",
          botName: "GBPUSD M15 London Breakout",
          strategy: "BREAKOUT",
          configVersion: 1,
          symbol: "GBPUSD",
          brokerSymbol: "GBPUSDm",
          timeframe: "M15",
          side: "BUY",
          volume: 1.0,
          entryPrice: 1.26740,
          currentPrice: 1.26834,
          stopLoss: 1.26540,
          takeProfit: 1.27190,
          unrealizedPnl: 94.0,
          commission: 7.0,
          swap: 0.0,
          riskAtEntry: 0.5,
          equityAtEntry: 101050.0,
          environment: "DEMO",
        },
        {
          id: "MT5-POS-884192C",
          brokerPositionId: "MT5-POS-884192C",
          botId: "BOT-USDJPY-MR",
          botName: "USDJPY H1 Mean Reversion",
          strategy: "MEAN_REVERSION",
          configVersion: 1,
          symbol: "USDJPY",
          brokerSymbol: "USDJPYm",
          timeframe: "H1",
          side: "SELL",
          volume: 0.9,
          entryPrice: 151.290,
          currentPrice: 151.437,
          stopLoss: 151.550,
          takeProfit: 150.850,
          unrealizedPnl: -84.2,
          commission: 6.3,
          swap: -2.1,
          riskAtEntry: 0.4,
          equityAtEntry: 101245.5,
          environment: "DEMO",
        },
        {
          id: "PAPER-POS-30911F",
          brokerPositionId: "PAPER-POS-30911F",
          botId: "BOT-AUDUSD-GRID",
          botName: "AUDUSD H1 Bounded Grid",
          strategy: "GRID",
          configVersion: 1,
          symbol: "AUDUSD",
          brokerSymbol: "AUDUSDm",
          timeframe: "H1",
          side: "BUY",
          volume: 0.6,
          entryPrice: 0.65290,
          currentPrice: 0.65382,
          stopLoss: 0.64840,
          takeProfit: 0.65470,
          unrealizedPnl: 55.2,
          commission: 4.2,
          swap: 0.0,
          riskAtEntry: 0.35,
          equityAtEntry: 101100.0,
          environment: "PAPER",
        },
      ]);

      // 6. Seed Recent Orders (including filled & rejected by risk engine)
      await db.insert(orders).values([
        {
          id: "ORD-9001A",
          executionRequestId: "REQ-SIG-9001A",
          botId: "BOT-EURUSD-TREND",
          botName: "EURUSD H1 Trend Follower",
          signalId: "SIG-9001A",
          brokerOrderId: "MT5-ORD-771201",
          symbol: "EURUSD",
          brokerSymbol: "EURUSDm",
          side: "BUY",
          volume: 1.25,
          price: 1.08310,
          stopLoss: 1.08110,
          takeProfit: 1.08750,
          status: "FILLED",
          configVersion: 2,
          environment: "DEMO",
        },
        {
          id: "ORD-9002B",
          executionRequestId: "REQ-SIG-9002B",
          botId: "BOT-GBPUSD-BRK",
          botName: "GBPUSD M15 London Breakout",
          signalId: "SIG-9002B",
          brokerOrderId: "MT5-ORD-771248",
          symbol: "GBPUSD",
          brokerSymbol: "GBPUSDm",
          side: "BUY",
          volume: 1.0,
          price: 1.26740,
          stopLoss: 1.26540,
          takeProfit: 1.27190,
          status: "FILLED",
          configVersion: 1,
          environment: "DEMO",
        },
        {
          id: "ORD-9003R",
          executionRequestId: "REQ-SIG-9003R",
          botId: "BOT-GBPUSD-BRK",
          botName: "GBPUSD M15 London Breakout",
          signalId: "SIG-9003R",
          brokerOrderId: null,
          symbol: "GBPUSD",
          brokerSymbol: "GBPUSDm",
          side: "BUY",
          volume: 0.0,
          price: 1.26810,
          stopLoss: 1.26610,
          takeProfit: 1.27250,
          status: "REJECTED",
          rejectionReason: "Rejected by Risk Engine: Current spread (2.4 pips) exceeds limit (1.8 pips) during news release",
          configVersion: 1,
          environment: "DEMO",
        },
        {
          id: "ORD-9004C",
          executionRequestId: "REQ-SIG-9004C",
          botId: "BOT-USDJPY-MR",
          botName: "USDJPY H1 Mean Reversion",
          signalId: "SIG-9004C",
          brokerOrderId: "MT5-ORD-771309",
          symbol: "USDJPY",
          brokerSymbol: "USDJPYm",
          side: "SELL",
          volume: 0.9,
          price: 151.290,
          stopLoss: 151.550,
          takeProfit: 150.850,
          status: "FILLED",
          configVersion: 1,
          environment: "DEMO",
        },
        {
          id: "ORD-9005P",
          executionRequestId: "REQ-SIG-9005P",
          botId: "BOT-AUDUSD-GRID",
          botName: "AUDUSD H1 Bounded Grid",
          signalId: "SIG-9005P",
          brokerOrderId: "PAPER-ORD-30911",
          symbol: "AUDUSD",
          brokerSymbol: "AUDUSDm",
          side: "BUY",
          volume: 0.6,
          price: 0.65290,
          stopLoss: 0.64840,
          takeProfit: 0.65470,
          status: "FILLED",
          configVersion: 1,
          environment: "PAPER",
        },
      ]);

      // 7. Seed Completed Trade Journal Records (realistic wins AND losses — never hiding drawdowns)
      const now = Date.now();
      const journalEntries = [
        {
          id: "TRD-1001",
          bot: "BOT-EURUSD-TREND",
          botName: "EURUSD H1 Trend Follower",
          strategy: "TREND_FOLLOWING",
          strategyVersion: "1.2.0",
          configVersion: 1,
          symbol: "EURUSD",
          timeframe: "H1",
          direction: "BUY",
          entry: 1.07920,
          exit: 1.08280,
          stopLoss: 1.07720,
          takeProfit: 1.08300,
          volume: 1.2,
          pnl: 423.6,
          commission: 8.4,
          swap: 0.0,
          duration: 14400,
          reason: "EMA(9/21) bullish crossover + ADX=24.8 in London open",
          marketSession: "LONDON",
          riskAtEntry: 0.5,
          accountEquityAtEntry: 100000.0,
          environment: "DEMO",
          notes: "Clean impulse follow-through into NY overlap",
          tags: "trend,london,A-setup",
          timestamp: new Date(now - 86400_000 * 6),
        },
        {
          id: "TRD-1002",
          bot: "BOT-GBPUSD-BRK",
          botName: "GBPUSD M15 London Breakout",
          strategy: "BREAKOUT",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "GBPUSD",
          timeframe: "M15",
          direction: "SELL",
          entry: 1.26450,
          exit: 1.26650,
          stopLoss: 1.26650,
          takeProfit: 1.26000,
          volume: 1.0,
          pnl: -207.0,
          commission: 7.0,
          swap: 0.0,
          duration: 5400,
          reason: "20-bar channel low breakdown",
          marketSession: "LONDON",
          riskAtEntry: 0.5,
          accountEquityAtEntry: 100423.6,
          environment: "DEMO",
          notes: "False breakdown reversed at UK PMI print; SL respected",
          tags: "breakout,stop-loss,news-whipsaw",
          timestamp: new Date(now - 86400_000 * 5),
        },
        {
          id: "TRD-1003",
          bot: "BOT-USDJPY-MR",
          botName: "USDJPY H1 Mean Reversion",
          strategy: "MEAN_REVERSION",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "USDJPY",
          timeframe: "H1",
          direction: "BUY",
          entry: 150.620,
          exit: 151.040,
          stopLoss: 150.380,
          takeProfit: 151.050,
          volume: 1.1,
          pnl: 299.6,
          commission: 7.7,
          swap: 1.5,
          duration: 18000,
          reason: "RSI(14)=27.2 oversold + Lower Bollinger Band pierce",
          marketSession: "ASIAN",
          riskAtEntry: 0.4,
          accountEquityAtEntry: 100216.6,
          environment: "DEMO",
          notes: "Tokyo fix mean reversion back to 20-SMA",
          tags: "mean-reversion,asian-session",
          timestamp: new Date(now - 86400_000 * 4),
        },
        {
          id: "TRD-1004",
          bot: "BOT-EURUSD-TREND",
          botName: "EURUSD H1 Trend Follower",
          strategy: "TREND_FOLLOWING",
          strategyVersion: "1.2.0",
          configVersion: 2,
          symbol: "EURUSD",
          timeframe: "H1",
          direction: "SELL",
          entry: 1.08410,
          exit: 1.08590,
          stopLoss: 1.08590,
          takeProfit: 1.08050,
          volume: 1.1,
          pnl: -205.7,
          commission: 7.7,
          swap: 0.0,
          duration: 10800,
          reason: "EMA bearish alignment",
          marketSession: "NEW_YORK",
          riskAtEntry: 0.5,
          accountEquityAtEntry: 100516.2,
          environment: "DEMO",
          notes: "Stopped out on US Treasury yield pullback",
          tags: "trend,stop-loss",
          timestamp: new Date(now - 86400_000 * 3),
        },
        {
          id: "TRD-1005",
          bot: "BOT-GBPUSD-BRK",
          botName: "GBPUSD M15 London Breakout",
          strategy: "BREAKOUT",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "GBPUSD",
          timeframe: "M15",
          direction: "BUY",
          entry: 1.26120,
          exit: 1.26660,
          stopLoss: 1.25920,
          takeProfit: 1.26660,
          volume: 1.35,
          pnl: 719.8,
          commission: 9.45,
          swap: 0.25,
          duration: 9200,
          reason: "London/NY Overlap 20-bar range expansion breakout",
          marketSession: "LONDON_NY_OVERLAP",
          riskAtEntry: 0.5,
          accountEquityAtEntry: 100310.5,
          environment: "DEMO",
          notes: "Full 45-pip target hit during overlap momentum",
          tags: "breakout,overlap,tp-hit",
          timestamp: new Date(now - 86400_000 * 2),
        },
        {
          id: "TRD-1006",
          bot: "BOT-AUDUSD-GRID",
          botName: "AUDUSD H1 Bounded Grid",
          strategy: "GRID",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "AUDUSD",
          timeframe: "H1",
          direction: "BUY",
          entry: 0.65140,
          exit: 0.65375,
          stopLoss: 0.64700,
          takeProfit: 0.65375,
          volume: 0.85,
          pnl: 194.0,
          commission: 5.95,
          swap: 0.2,
          duration: 21600,
          reason: "Grid level #2 mean-reversion target hit",
          marketSession: "ASIAN",
          riskAtEntry: 0.35,
          accountEquityAtEntry: 101030.3,
          environment: "PAPER",
          notes: "Paper trading verification of bounded grid spacing",
          tags: "grid,paper-verified",
          timestamp: new Date(now - 86400_000 * 1),
        },
        {
          id: "TRD-1007",
          bot: "BOT-EURJPY-DCA",
          botName: "EURJPY H4 Controlled DCA",
          strategy: "DCA",
          strategyVersion: "1.1.0",
          configVersion: 1,
          symbol: "EURJPY",
          timeframe: "H4",
          direction: "BUY",
          entry: 164.450,
          exit: 164.190,
          stopLoss: 164.190,
          takeProfit: 164.950,
          volume: 0.75,
          pnl: -127.9,
          commission: 5.25,
          swap: -0.9,
          duration: 28800,
          reason: "DCA basket stop-loss triggered at 1.5% cap",
          marketSession: "LONDON",
          riskAtEntry: 0.4,
          accountEquityAtEntry: 101224.3,
          environment: "PAPER",
          notes: "Controlled DCA prevented runaway averaging as designed",
          tags: "dca,risk-cap-saved,paper",
          timestamp: new Date(now - 43200_000),
        },
        {
          id: "TRD-1008",
          bot: "BOT-EURUSD-TREND",
          botName: "EURUSD H1 Trend Follower",
          strategy: "TREND_FOLLOWING",
          strategyVersion: "1.2.0",
          configVersion: 2,
          symbol: "EURUSD",
          timeframe: "H1",
          direction: "BUY",
          entry: 1.08040,
          exit: 1.08460,
          stopLoss: 1.07860,
          takeProfit: 1.08480,
          volume: 1.5,
          pnl: 627.3,
          commission: 10.5,
          swap: -2.2,
          duration: 16200,
          reason: "EMA(9/21) trend continuation with ADX=29.1",
          marketSession: "LONDON_NY_OVERLAP",
          riskAtEntry: 0.5,
          accountEquityAtEntry: 100890.0,
          environment: "DEMO",
          notes: "Strong institutional bid in EURUSD",
          tags: "trend,overlap,winner",
          timestamp: new Date(now - 14400_000),
        },
      ];
      await db.insert(trades).values(journalEntries);

      // 8. Seed Initial Backtest Run
      const eurusdSpec = INITIAL_FOREX_SYMBOLS[0];
      const btSim = runBacktestSimulation({
        strategyCode: "TREND_FOLLOWING",
        symbolSpec: eurusdSpec,
        timeframe: "H1",
        initialBalance: 100000,
        riskPerTradePct: 0.5,
        spreadPips: 1.1,
        slippagePips: 0.2,
        commissionPerLot: 7.0,
        barsCount: 140,
      });

      await db.insert(backtestRuns).values({
        id: "BT-RUN-EURUSD-H1-01",
        name: "EURUSD H1 Trend Following (Walk-Forward Verified)",
        strategy: "TREND_FOLLOWING",
        symbol: "EURUSD",
        timeframe: "H1",
        initialBalance: btSim.initialBalance,
        finalBalance: btSim.finalBalance,
        totalTrades: btSim.metrics.totalTrades,
        winRate: btSim.metrics.winRate,
        profitFactor: btSim.metrics.profitFactor,
        expectancy: btSim.metrics.expectancy,
        maxDrawdownPct: btSim.metrics.maxDrawdownPct,
        netProfit: btSim.metrics.netProfit,
        sharpeRatio: btSim.metrics.sharpeRatio,
        sortinoRatio: btSim.metrics.sortinoRatio,
        spreadPips: 1.1,
        slippagePips: 0.2,
        commissionPerLot: 7.0,
        walkForwardJson: btSim.walkForward,
        equityCurveJson: btSim.equityCurve,
        drawdownCurveJson: btSim.drawdownCurve,
        tradesJson: btSim.trades,
        monthlyJson: btSim.monthlyPerformance,
      });

      // 9. Seed Risk Events & Audit Logs
      await db.insert(riskEvents).values([
        {
          botId: "BOT-EURUSD-TREND",
          botName: "EURUSD H1 Trend Follower",
          symbol: "EURUSD",
          ruleName: "RISK_APPROVED",
          decision: "APPROVED",
          severity: "INFO",
          reason: "Trade approved: BUY 1.25 lots EURUSD (effective risk 0.50%, USD exposure 14.2%)",
        },
        {
          botId: "BOT-GBPUSD-BRK",
          botName: "GBPUSD M15 London Breakout",
          symbol: "GBPUSD",
          ruleName: "EXCESSIVE_SPREAD",
          decision: "REJECTED",
          severity: "WARNING",
          reason: "Rejected BUY GBPUSD: Current spread (2.4 pips) exceeds bot max_spread_pips (1.8 pips)",
        },
        {
          botId: "BOT-EURJPY-DCA",
          botName: "EURJPY H4 Controlled DCA",
          symbol: "EURJPY",
          ruleName: "DCA_BASKET_STOP",
          decision: "PAUSED",
          severity: "WARNING",
          reason: "DCA basket stop-loss triggered at -1.5% cap; uncontrolled averaging prevented",
        },
      ]);

      await db.insert(auditLogs).values([
        {
          category: "MT5",
          severity: "INFO",
          subsystem: "MT5Adapter",
          action: "Connected to MetaQuotes-MT5-Demo (#10049281) — Symbol Registry synced (20 canonical pairs)",
          environment: "DEMO",
        },
        {
          category: "security",
          severity: "INFO",
          subsystem: "LiveSafeguardGate",
          action: "Startup safety check complete: LIVE trading mode is LOCKED by default",
          environment: "DEMO",
        },
        {
          category: "audit",
          severity: "INFO",
          subsystem: "ReconciliationService",
          action: "Startup reconciliation complete: 3 DEMO positions & 1 PAPER position verified in sync",
          environment: "DEMO",
        },
        {
          category: "trading",
          severity: "INFO",
          subsystem: "BotManager",
          action: "Started 4 active bots (EURUSD Trend, GBPUSD Breakout, USDJPY MeanRev, AUDUSD Grid)",
          environment: "DEMO",
        },
      ]);
    } catch (err) {
      console.error("Seed error:", err);
      seedPromise = null;
      throw err;
    }
  })();
  return seedPromise;
}

export async function getSystemSnapshot() {
  await ensureSeeded();

  const [
    acctRows,
    symbolRows,
    strategyRows,
    botRows,
    positionRows,
    orderRows,
    tradeRows,
    backtestRows,
    riskEventRows,
    logRows,
  ] = await Promise.all([
    db.select().from(accounts).limit(1),
    db.select().from(symbols),
    db.select().from(strategies),
    db.select().from(bots),
    db.select().from(positions).orderBy(desc(positions.openedAt)),
    db.select().from(orders).orderBy(desc(orders.createdAt)).limit(50),
    db.select().from(trades).orderBy(desc(trades.timestamp)).limit(100),
    db.select().from(backtestRuns).orderBy(desc(backtestRuns.createdAt)).limit(10),
    db.select().from(riskEvents).orderBy(desc(riskEvents.createdAt)).limit(40),
    db.select().from(auditLogs).orderBy(desc(auditLogs.createdAt)).limit(80),
  ]);

  const account = acctRows[0];
  const symMap = new Map(
    symbolRows.map((s) => [
      s.canonicalSymbol,
      {
        baseCurrency: s.baseCurrency,
        quoteCurrency: s.quoteCurrency,
        contractSize: s.contractSize,
      },
    ])
  );

  const currencyExposure = calculateCurrencyExposure(
    positionRows.map((p) => ({
      symbol: p.symbol,
      side: p.side,
      volume: p.volume,
    })),
    symMap,
    account?.equity || 100000
  );

  return {
    account,
    symbols: symbolRows,
    strategies: strategyRows,
    bots: botRows,
    positions: positionRows,
    orders: orderRows,
    trades: tradeRows,
    backtests: backtestRows,
    riskEvents: riskEventRows,
    logs: logRows,
    currencyExposure,
    activeSessions: getActiveSessionsUTC(),
  };
}

/**
 * Simulates a live market tick & executes one full pipeline pass:
 * Market Data -> Strategy -> Signal -> Risk Engine -> Execution Engine -> Position -> Trade -> Database
 */
export async function executePipelineCycle(options?: {
  botId?: string;
  forceSignalDirection?: "BUY" | "SELL" | "EXIT";
}) {
  await ensureSeeded();

  const [acct] = await db.select().from(accounts).limit(1);
  if (!acct) throw new Error("Account not initialized");

  if (acct.environment === "LIVE") {
    return { executed: false, reason: "Real broker execution is not implemented. Use the read-only live terminal or PAPER simulation." };
  }

  if (acct.emergencyStop) {
    return {
      executed: false,
      reason: "Global Emergency Stop is active — all trading & execution disabled",
    };
  }

  // 1. Update live market ticks slightly on all symbols
  const allSymbols = await db.select().from(symbols);
  const symMap = new Map(allSymbols.map((s) => [s.canonicalSymbol, s]));

  for (const sym of allSymbols) {
    const deltaPips = (Math.random() - 0.48) * 1.6;
    const newBid = Number((sym.bid + deltaPips * sym.pipSize).toFixed(sym.digits));
    const spreadPips = Number(
      Math.max(0.8, Math.min(sym.maxSpreadPips - 0.1, sym.spreadPips + (Math.random() - 0.5) * 0.2)).toFixed(2)
    );
    const newAsk = Number((newBid + spreadPips * sym.pipSize).toFixed(sym.digits));
    await db
      .update(symbols)
      .set({
        bid: newBid,
        ask: newAsk,
        spreadPips,
        lastTickAt: new Date(),
      })
      .where(eq(symbols.canonicalSymbol, sym.canonicalSymbol));
    sym.bid = newBid;
    sym.ask = newAsk;
    sym.spreadPips = spreadPips;
  }

  // 2. Update unrealized P/L on all open positions
  const openPos = await db.select().from(positions);
  let totalUnrealized = 0;
  let totalUsedMargin = 0;

  for (const pos of openPos) {
    const spec = symMap.get(resolveCanonicalSymbol(pos.symbol));
    if (!spec) continue;
    const currentPrice = pos.side === "BUY" ? spec.bid : spec.ask;
    const diff = pos.side === "BUY" ? currentPrice - pos.entryPrice : pos.entryPrice - currentPrice;
    const pnl = Number(((diff / spec.tickSize) * spec.tickValue * pos.volume - pos.commission + pos.swap).toFixed(2));
    await db
      .update(positions)
      .set({ currentPrice, unrealizedPnl: pnl, updatedAt: new Date() })
      .where(eq(positions.id, pos.id));
    if (pos.environment !== "PAPER") {
      totalUnrealized += pnl;
      totalUsedMargin += (pos.volume * spec.contractSize) / acct.leverage;
    }
  }

  const newEquity = Number((acct.balance + totalUnrealized).toFixed(2));
  const newHwm = Math.max(acct.highWaterMark, newEquity);
  const newMargin = Number(totalUsedMargin.toFixed(2));
  const newFreeMargin = Number((newEquity - newMargin).toFixed(2));

  await db
    .update(accounts)
    .set({
      equity: newEquity,
      highWaterMark: newHwm,
      margin: newMargin,
      freeMargin: newFreeMargin,
      updatedAt: new Date(),
    })
    .where(eq(accounts.id, acct.id));

  // 3. Select target RUNNING bot
  const allBots = await db.select().from(bots);
  const targetBot = options?.botId
    ? allBots.find((b) => b.id === options.botId)
    : allBots.find((b) => b.status === "RUNNING");

  if (!targetBot) {
    return { executed: false, reason: "No running bot available for cycle evaluation" };
  }
  if (targetBot.status !== "RUNNING") {
    return {
      executed: false,
      reason: `Bot ${targetBot.name} is ${targetBot.status} (must be RUNNING)`,
    };
  }

  const spec = symMap.get(resolveCanonicalSymbol(targetBot.symbol));
  if (!spec) {
    return { executed: false, reason: `Invalid symbol ${targetBot.symbol}` };
  }

  const direction = options?.forceSignalDirection || (Math.random() > 0.45 ? "BUY" : "SELL");
  const entryPrice = direction === "BUY" ? spec.ask : spec.bid;
  const slPips = 20;
  const tpPips = 38;
  const stopLoss =
    direction === "BUY"
      ? Number((entryPrice - slPips * spec.pipSize).toFixed(spec.digits))
      : Number((entryPrice + slPips * spec.pipSize).toFixed(spec.digits));
  const takeProfit =
    direction === "BUY"
      ? Number((entryPrice + tpPips * spec.pipSize).toFixed(spec.digits))
      : Number((entryPrice - tpPips * spec.pipSize).toFixed(spec.digits));

  const sigId = `SIG-${Date.now().toString(36).toUpperCase()}`;
  const reqId = `REQ-${sigId}`;

  // 4. Risk Engine Validation (Stricter of Bot vs Global wins)
  const effectiveRiskPct = Math.min(targetBot.riskPerTradePct, acct.maxRiskPerTradePct);
  const effectiveMaxSpread = Math.min(targetBot.maxSpreadPips, spec.maxSpreadPips, acct.defaultMaxSpreadPips);
  const botOpenPos = openPos.filter((p) => p.botId === targetBot.id);
  const symbolOpenPos = openPos.filter((p) => resolveCanonicalSymbol(p.symbol) === spec.canonicalSymbol);

  let rejectionRule: string | null = null;
  let rejectionReason: string | null = null;

  if (!acct.mt5Connected && targetBot.environment !== "PAPER") {
    rejectionRule = "MT5_DISCONNECTED";
    rejectionReason = "MT5 terminal connection is offline";
  } else if (targetBot.environment === "LIVE" && !acct.liveUnlocked) {
    rejectionRule = "LIVE_SAFEGUARD_LOCKED";
    rejectionReason = "LIVE mode is locked by safety controls";
  } else if (spec.spreadPips > effectiveMaxSpread) {
    rejectionRule = "EXCESSIVE_SPREAD";
    rejectionReason = `Spread (${spec.spreadPips} pips) exceeds limit (${effectiveMaxSpread} pips)`;
  } else if (openPos.length >= acct.maxOpenPositions) {
    rejectionRule = "MAX_GLOBAL_POSITIONS";
    rejectionReason = `Global open positions (${openPos.length}) reached limit (${acct.maxOpenPositions})`;
  } else if (botOpenPos.length >= targetBot.maxPositions) {
    rejectionRule = "MAX_BOT_POSITIONS";
    rejectionReason = `Bot open positions (${botOpenPos.length}) reached bot limit (${targetBot.maxPositions})`;
  } else if (symbolOpenPos.length >= acct.maxPositionsPerSymbol) {
    rejectionRule = "MAX_SYMBOL_POSITIONS";
    rejectionReason = `Open positions on ${spec.canonicalSymbol} (${symbolOpenPos.length}) reached limit (${acct.maxPositionsPerSymbol})`;
  }

  const volume = calculateLotSize({
    accountEquity: newEquity,
    riskPct: effectiveRiskPct,
    entryPrice,
    stopLossPrice: stopLoss,
    spec,
  });

  if (!rejectionRule && volume < spec.minVolume) {
    rejectionRule = "INVALID_LOT_SIZE";
    rejectionReason = `Calculated volume (${volume}) below minimum lot (${spec.minVolume})`;
  }

  // Currency exposure check
  if (!rejectionRule) {
    const expMap = calculateCurrencyExposure(
      openPos.map((p) => ({ symbol: p.symbol, side: p.side, volume: p.volume })),
      new Map(
        allSymbols.map((s) => [
          s.canonicalSymbol,
          { baseCurrency: s.baseCurrency, quoteCurrency: s.quoteCurrency, contractSize: s.contractSize },
        ])
      ),
      newEquity,
      { symbol: spec.canonicalSymbol, side: direction, volume }
    );

    for (const ccy of [spec.baseCurrency, spec.quoteCurrency]) {
      if ((expMap[ccy]?.exposurePct || 0) > acct.maxCurrencyExposurePct) {
        rejectionRule = "EXCESSIVE_CURRENCY_EXPOSURE";
        rejectionReason = `${ccy} exposure (${expMap[ccy].exposurePct}%) would exceed max limit (${acct.maxCurrencyExposurePct}%)`;
        break;
      }
    }
  }

  const signalReason = `${targetBot.strategy} ${direction} signal on ${spec.canonicalSymbol} (${targetBot.timeframe}) @ ${entryPrice}`;

  await db.insert(signals).values({
    id: sigId,
    botId: targetBot.id,
    botName: targetBot.name,
    symbol: spec.canonicalSymbol,
    timeframe: targetBot.timeframe,
    direction,
    price: entryPrice,
    stopLoss,
    takeProfit,
    confidence: 0.84,
    reason: signalReason,
    status: rejectionRule ? "REJECTED" : "EXECUTED",
    rejectionReason,
    environment: targetBot.environment,
  });

  if (rejectionRule) {
    const ordId = `ORD-REJ-${Date.now().toString(36).toUpperCase()}`;
    await db.insert(orders).values({
      id: ordId,
      executionRequestId: reqId,
      botId: targetBot.id,
      botName: targetBot.name,
      signalId: sigId,
      brokerOrderId: null,
      symbol: spec.canonicalSymbol,
      brokerSymbol: spec.brokerSymbol,
      side: direction,
      volume: 0,
      price: entryPrice,
      stopLoss,
      takeProfit,
      status: "REJECTED",
      rejectionReason,
      configVersion: targetBot.configVersion,
      environment: targetBot.environment,
    });

    await db.insert(riskEvents).values({
      botId: targetBot.id,
      botName: targetBot.name,
      symbol: spec.canonicalSymbol,
      ruleName: rejectionRule,
      decision: "REJECTED",
      severity: "WARNING",
      reason: rejectionReason || "Rejected by Risk Engine",
    });

    await db
      .update(bots)
      .set({
        lastSignal: `REJECTED (${rejectionRule}): ${rejectionReason}`,
        lastSignalAt: new Date(),
        updatedAt: new Date(),
      })
      .where(eq(bots.id, targetBot.id));

    return {
      executed: false,
      status: "REJECTED",
      rule: rejectionRule,
      reason: rejectionReason,
      signalId: sigId,
    };
  }

  // 5. Approved -> Execute Order via MT5 Adapter / Paper Simulator
  const isPaper = targetBot.environment === "PAPER";
  const ordId = `ORD-${Date.now().toString(36).toUpperCase()}`;
  const brokerOrdId = isPaper
    ? `PAPER-ORD-${Math.floor(100000 + Math.random() * 900000)}`
    : `MT5-ORD-${Math.floor(100000 + Math.random() * 900000)}`;
  const posId = isPaper
    ? `PAPER-POS-${Math.floor(100000 + Math.random() * 900000)}`
    : `MT5-POS-${Math.floor(100000 + Math.random() * 900000)}`;

  await db.insert(orders).values({
    id: ordId,
    executionRequestId: reqId,
    botId: targetBot.id,
    botName: targetBot.name,
    signalId: sigId,
    brokerOrderId: brokerOrdId,
    symbol: spec.canonicalSymbol,
    brokerSymbol: spec.brokerSymbol,
    side: direction,
    volume,
    price: entryPrice,
    stopLoss,
    takeProfit,
    status: "FILLED",
    configVersion: targetBot.configVersion,
    environment: targetBot.environment,
  });

  await db.insert(positions).values({
    id: posId,
    brokerPositionId: posId,
    botId: targetBot.id,
    botName: targetBot.name,
    strategy: targetBot.strategy,
    configVersion: targetBot.configVersion,
    symbol: spec.canonicalSymbol,
    brokerSymbol: spec.brokerSymbol,
    timeframe: targetBot.timeframe,
    side: direction,
    volume,
    entryPrice,
    currentPrice: entryPrice,
    stopLoss,
    takeProfit,
    unrealizedPnl: 0,
    commission: Number((volume * 7.0).toFixed(2)),
    swap: 0,
    riskAtEntry: effectiveRiskPct,
    equityAtEntry: newEquity,
    environment: targetBot.environment,
  });

  await db.insert(riskEvents).values({
    botId: targetBot.id,
    botName: targetBot.name,
    symbol: spec.canonicalSymbol,
    ruleName: "RISK_APPROVED",
    decision: "APPROVED",
    severity: "INFO",
    reason: `Approved ${direction} ${volume} lots ${spec.canonicalSymbol} (${targetBot.environment}) at ${effectiveRiskPct}% risk`,
  });

  await db.insert(auditLogs).values({
    category: "execution",
    severity: "INFO",
    subsystem: "ExecutionEngine",
    action: `Executed ${targetBot.environment} order ${ordId} (${direction} ${volume} ${spec.canonicalSymbol} @ ${entryPrice})`,
    botId: targetBot.id,
    strategy: targetBot.strategy,
    environment: targetBot.environment,
  });

  await db
    .update(bots)
    .set({
      openPositionsCount: botOpenPos.length + 1,
      lastSignal: `${direction} ${volume} lots @ ${entryPrice} (SL ${stopLoss} / TP ${takeProfit})`,
      lastSignalAt: new Date(),
      updatedAt: new Date(),
    })
    .where(eq(bots.id, targetBot.id));

  return {
    executed: true,
    status: "FILLED",
    orderId: ordId,
    positionId: posId,
    symbol: spec.canonicalSymbol,
    side: direction,
    volume,
    price: entryPrice,
    environment: targetBot.environment,
  };
}

export async function closePositionById(positionId: string, notes?: string) {
  await ensureSeeded();
  const [pos] = await db.select().from(positions).where(eq(positions.id, positionId)).limit(1);
  if (!pos) {
    throw new Error(`Position ${positionId} not found`);
  }

  const [spec] = await db
    .select()
    .from(symbols)
    .where(eq(symbols.canonicalSymbol, resolveCanonicalSymbol(pos.symbol)))
    .limit(1);

  const exitPrice = spec
    ? pos.side === "BUY"
      ? spec.bid
      : spec.ask
    : pos.currentPrice;

  const tickSize = spec?.tickSize || 0.00001;
  const tickValue = spec?.tickValue || 1.0;
  const diff = pos.side === "BUY" ? exitPrice - pos.entryPrice : pos.entryPrice - exitPrice;
  const grossPnl = (diff / tickSize) * tickValue * pos.volume;
  const netPnl = Number((grossPnl - pos.commission + pos.swap).toFixed(2));
  const durationSec = Math.max(
    60,
    Math.round((Date.now() - new Date(pos.openedAt).getTime()) / 1000)
  );

  await db.delete(positions).where(eq(positions.id, positionId));

  const tradeId = `TRD-${Date.now().toString(36).toUpperCase()}`;
  const session = getActiveSessionsUTC()[0] || "LONDON";

  await db.insert(trades).values({
    id: tradeId,
    bot: pos.botId,
    botName: pos.botName,
    strategy: pos.strategy,
    strategyVersion: "1.1.0",
    configVersion: pos.configVersion,
    symbol: pos.symbol,
    timeframe: pos.timeframe,
    direction: pos.side,
    entry: pos.entryPrice,
    exit: exitPrice,
    stopLoss: pos.stopLoss,
    takeProfit: pos.takeProfit,
    volume: pos.volume,
    pnl: netPnl,
    commission: pos.commission,
    swap: pos.swap,
    duration: durationSec,
    reason: notes || "Closed via Terminal Position Manager",
    marketSession: session,
    riskAtEntry: pos.riskAtEntry,
    accountEquityAtEntry: pos.equityAtEntry,
    environment: pos.environment,
    notes: notes || "Position closed and journaled",
    tags: `${pos.environment.toLowerCase()},closed`,
  });

  if (pos.environment !== "PAPER") {
    const [acct] = await db.select().from(accounts).limit(1);
    if (acct) {
      const newBalance = Number((acct.balance + netPnl).toFixed(2));
      const newEquity = Number((newBalance).toFixed(2));
      await db
        .update(accounts)
        .set({
          balance: newBalance,
          equity: newEquity,
          highWaterMark: Math.max(acct.highWaterMark, newEquity),
          updatedAt: new Date(),
        })
        .where(eq(accounts.id, acct.id));
    }
  }

  await db.insert(auditLogs).values({
    category: "trading",
    severity: "INFO",
    subsystem: "FillHandler",
    action: `Closed position ${positionId} on ${pos.symbol} (${pos.side} ${pos.volume} lots) | Net P/L: $${netPnl.toFixed(2)}`,
    botId: pos.botId,
    strategy: pos.strategy,
    environment: pos.environment,
  });

  return { tradeId, netPnl, exitPrice, symbol: pos.symbol };
}
