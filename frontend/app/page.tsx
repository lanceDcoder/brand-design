'use client'

import { useState, useEffect } from 'react'
import { 
  Activity, Power, Pause, Play, AlertTriangle, 
  TrendingUp, TrendingDown, DollarSign, Shield, BarChart3
} from 'lucide-react'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8001'
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || API_URL.replace(/^http/, 'ws')

interface BotStatus {
  status: string
  is_running: boolean
  is_trading_active: boolean
  is_connected: boolean
  is_authenticated: boolean
  is_reconciled: boolean
  symbol: string
  strategy_key?: string
  strategy_name?: string
  strategy_status?: {
    strategy_key: string
    strategy_name: string
    bars_seen?: Record<string, number>
    warmup_bars?: Record<string, number>
    total_signals?: number
    wins?: number
    losses?: number
    win_rate?: number
    input_basis?: string
    multiplier?: number
    stake?: number
    stop_loss?: number
    take_profit?: number
    max_open_positions?: number
    last_signal_reason?: string | null
  }
  tick_count?: number
  bar_counts?: Record<string, number>
  current_price?: number
  balance: number
  currency: string
}

interface RiskSummary {
  start_of_day_balance: number
  current_balance: number
  realized_pnl: number
  unrealized_pnl: number
  total_pnl: number
  total_trades: number
  winning_trades: number
  losing_trades: number
  win_rate: number
  open_contracts: number
  max_open_contracts: number
  total_exposure: number
  max_total_exposure: number
  daily_loss_limit: number
  is_breaker_tripped: boolean
  breaker_reason: string
  trading_enabled: boolean
}

interface UnresolvedOrder {
  id: number
  symbol: string
  contract_type: string
  stake: number
  duration: number
  duration_unit?: string
  created_at: string | null
  error_message: string | null
}

interface BoomMarketConfig {
  symbol: string
  name: string
  product: string
  contract_types: string[]
  strategy_key: string
  strategy_name: string
  timeframes: string[]
  signal_source: string
  stake: number
  multiplier: number
  stop_loss_usd: number
  take_profit_usd: number
  max_open_positions: number
}

const CONTROL_HEADERS = { 'X-Local-Control': 'dashboard-control-v1' }

export default function Dashboard() {
  const [botStatus, setBotStatus] = useState<BotStatus | null>(null)
  const [riskSummary, setRiskSummary] = useState<RiskSummary | null>(null)
  const [unresolvedOrders, setUnresolvedOrders] = useState<UnresolvedOrder[]>([])
  const [contractIds, setContractIds] = useState<Record<number, string>>({})
  const [resolvingOrderId, setResolvingOrderId] = useState<number | null>(null)
  const [isConnected, setIsConnected] = useState(false)
  const [apiToken, setApiToken] = useState('')
  const [derivAccountId, setDerivAccountId] = useState('')
  const [isStarting, setIsStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [marketConfig, setMarketConfig] = useState<BoomMarketConfig | null>(null)

  useEffect(() => {
    let cancelled = false
    fetch(`${API_URL}/api/market/boom1000`)
      .then(async (response) => {
        if (!response.ok) throw new Error('Could not load the Boom 1000 setup')
        return response.json()
      })
      .then((config) => { if (!cancelled) setMarketConfig(config) })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Could not load the Boom 1000 setup')
      })
    return () => { cancelled = true }
  }, [])

  // WebSocket connection for real-time updates
  useEffect(() => {
    if (!botStatus?.is_running) return

    const ws = new WebSocket(`${WS_URL}/ws/dashboard`)
    
    ws.onopen = () => {
      setIsConnected(true)
      console.log('WebSocket connected')
    }
    
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data)
      if (data.type === 'status') {
        setBotStatus(data.data)
      }
    }
    
    ws.onclose = () => {
      setIsConnected(false)
      console.log('WebSocket disconnected')
    }
    
    ws.onerror = (error) => {
      console.error('WebSocket error:', error)
      setIsConnected(false)
    }
    
    return () => {
      ws.close()
    }
  }, [botStatus?.is_running])

  // Poll for status updates
  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const [statusRes, riskRes, unresolvedRes] = await Promise.all([
          fetch(`${API_URL}/api/bot/status`),
          fetch(`${API_URL}/api/risk/summary`),
          fetch(`${API_URL}/api/orders/unresolved`),
        ])
        
        if (statusRes.ok) {
          const status = await statusRes.json()
          setBotStatus(status)
        }
        
        if (riskRes.ok) {
          const risk = await riskRes.json()
          setRiskSummary(risk)
        }
        if (unresolvedRes.ok) setUnresolvedOrders(await unresolvedRes.json())
      } catch (err) {
        console.error('Failed to fetch status:', err)
      }
    }
    
    fetchStatus()
    const interval = setInterval(fetchStatus, 2000)
    
    return () => clearInterval(interval)
  }, [])

  const handleStartBot = async () => {
    if (!apiToken || !derivAccountId) {
      setError('Enter your Deriv demo API token and demo account ID')
      return
    }
    
    setIsStarting(true)
    setError(null)
    
    try {
      const res = await fetch(`${API_URL}/api/bot/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...CONTROL_HEADERS },
        body: JSON.stringify({
          api_token: apiToken,
          deriv_account_id: derivAccountId,
        }),
      })
      
      if (!res.ok) {
        const error = await res.json()
        throw new Error(error.detail || 'Failed to start bot')
      }
      
      await res.json()
      setApiToken('') // Clear token after use
    } catch (err: any) {
      setError(err.message)
    } finally {
      setIsStarting(false)
    }
  }

  const handleStopBot = async () => {
    try {
      const res = await fetch(`${API_URL}/api/bot/stop`, { method: 'POST', headers: CONTROL_HEADERS })
      if (!res.ok) throw new Error((await res.json()).detail || 'Failed to stop bot')
      setBotStatus(null)
      setRiskSummary(null)
    } catch (err: any) {
      setError(err.message)
    }
  }

  const handleToggleTrading = async () => {
    if (!botStatus) return
    
    try {
      const enabled = !botStatus.is_trading_active
      const res = await fetch(`${API_URL}/api/bot/enable-trading?enabled=${enabled}`, {
        method: 'POST', headers: CONTROL_HEADERS
      })
      if (!res.ok) throw new Error((await res.json()).detail || 'Could not change trading state')
    } catch (err: any) {
      setError(err.message)
    }
  }

  const handleResetBreaker = async () => {
    if (!confirm('Reset circuit breaker? This will allow trading to resume.')) return
    
    try {
      const res = await fetch(`${API_URL}/api/risk/reset-breaker`, { method: 'POST', headers: CONTROL_HEADERS })
      if (!res.ok) throw new Error((await res.json()).detail || 'Could not reset circuit breaker')
    } catch (err: any) {
      setError(err.message)
    }
  }

  const resolveOrder = async (orderId: number, body: { contract_id?: number; confirmed_not_executed?: boolean }) => {
    setResolvingOrderId(orderId)
    setError(null)
    try {
      const res = await fetch(`${API_URL}/api/orders/${orderId}/resolve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...CONTROL_HEADERS },
        body: JSON.stringify(body),
      })
      if (!res.ok) throw new Error((await res.json()).detail || 'Could not resolve order')
      const result = await res.json()
      if (result.remaining_unresolved === 0) {
        setError(null)
      }
      const refreshed = await fetch(`${API_URL}/api/orders/unresolved`)
      if (refreshed.ok) setUnresolvedOrders(await refreshed.json())
      setContractIds((current) => ({ ...current, [orderId]: '' }))
    } catch (err: any) {
      setError(err.message)
    } finally {
      setResolvingOrderId(null)
    }
  }

  const confirmOrderNotExecuted = async (orderId: number) => {
    const confirmed = confirm(
      'Check your Deriv demo account statement first. Confirm only if it shows that this order was not bought. The bot may place a new trade after you confirm.'
    )
    if (confirmed) await resolveOrder(orderId, { confirmed_not_executed: true })
  }

  return (
    <main className="min-h-screen bg-dark-950 px-4 py-5 sm:px-6 sm:py-7 lg:px-10">
      <div className="mx-auto flex min-h-[calc(100vh-2.5rem)] w-full max-w-[1360px] flex-col sm:min-h-[calc(100vh-3.5rem)]">
        {/* Header */}
        <header className="mb-7 flex flex-wrap items-center justify-between gap-4 border-b border-dark-700/80 pb-5 sm:mb-10 sm:pb-6">
          <div className="flex min-w-0 items-center gap-3">
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-dark-600 bg-dark-800 text-signal shadow-inner">
              <BarChart3 size={21} strokeWidth={1.8} />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                <h1 className="text-lg font-semibold tracking-tight text-dark-50">Boom 1000</h1>
                <span className="font-mono text-[10px] font-medium uppercase tracking-[0.2em] text-dark-400">Trading console</span>
              </div>
              <p className="mt-0.5 text-xs text-dark-400">Multipliers · Demo environment</p>
            </div>
          </div>
          <div className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 ${
            botStatus?.is_running
              ? isConnected ? 'border-profit/30 bg-profit/10 text-profit' : 'border-warning/30 bg-warning/10 text-warning'
              : 'border-dark-600 bg-dark-900/80 text-dark-300'
          }`} aria-live="polite">
            <span className={`h-1.5 w-1.5 rounded-full ${
              botStatus?.is_running ? isConnected ? 'bg-profit' : 'bg-warning' : 'bg-dark-500'
            }`} />
            <span className="text-xs font-medium tracking-wide">
              {!botStatus?.is_running ? 'Engine stopped' : isConnected ? 'Engine running · dashboard synced' : 'Engine running · dashboard reconnecting'}
            </span>
          </div>
        </header>

        {/* Error Message */}
        {error && (
          <div className="mb-6 flex items-center gap-3 rounded-lg border border-loss/30 bg-loss/10 p-4" role="alert">
            <AlertTriangle className="text-loss" size={20} />
            <span className="text-loss">{error}</span>
          </div>
        )}

        {/* Start Bot Panel */}
        {!botStatus?.is_running && (
          <div className="grid items-stretch gap-4 lg:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.65fr)] lg:gap-6">
            <section className="relative overflow-hidden rounded-2xl border border-dark-700 bg-dark-900/95 p-5 shadow-2xl shadow-black/20 sm:p-8" aria-labelledby="connect-title">
              <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-signal/70 via-info/30 to-transparent" />
              <div className="mb-7 flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="mb-3 flex items-center gap-2 font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-signal">
                    <span className="h-1.5 w-1.5 rounded-full bg-signal" /> Account connection
                  </p>
                  <h2 id="connect-title" className="text-2xl font-semibold tracking-tight text-dark-50 sm:text-[1.8rem]">Connect your demo account</h2>
                  <p className="mt-2 max-w-xl text-sm leading-6 text-dark-300">
                    Connect a Deriv demo account to start the Boom 1000 confirmed-breakout strategy. Startup checks can block entries if recovery is needed.
                  </p>
                </div>
                <span className="rounded-md border border-warning/30 bg-warning/10 px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-warning">
                  Demo only
                </span>
              </div>

              <form onSubmit={(event) => { event.preventDefault(); void handleStartBot() }}>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="deriv-account-id" className="mb-2 block text-xs font-medium text-dark-200">
                      Deriv demo account ID
                    </label>
                    <input
                      id="deriv-account-id"
                      name="deriv-account-id"
                      type="text"
                      value={derivAccountId}
                      onChange={(e) => setDerivAccountId(e.target.value.trim())}
                      placeholder="DOT123456"
                      autoComplete="off"
                      className="w-full rounded-lg border border-dark-600 bg-dark-950 px-3.5 py-3 text-sm text-dark-50 placeholder:text-dark-500 focus:border-info"
                    />
                  </div>
                  <div>
                    <label htmlFor="deriv-api-token" className="mb-2 block text-xs font-medium text-dark-200">
                      Demo API token
                    </label>
                    <input
                      id="deriv-api-token"
                      name="deriv-api-token"
                      type="password"
                      autoComplete="new-password"
                      value={apiToken}
                      onChange={(e) => setApiToken(e.target.value)}
                      placeholder="Paste a token with trading access"
                      className="w-full rounded-lg border border-dark-600 bg-dark-950 px-3.5 py-3 text-sm text-dark-50 placeholder:text-dark-500 focus:border-info"
                    />
                  </div>
                </div>
                <section className="mt-5 rounded-xl border border-dark-700 bg-dark-950/60 p-4" aria-label="Fixed market and strategy">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-dark-400">Only market</p>
                      <h3 className="mt-1 text-base font-semibold text-dark-100">{marketConfig?.name || 'Boom 1000 Index'}</h3>
                  <p className="mt-1 font-mono text-xs text-signal">{marketConfig?.symbol || 'BOOM1000'} · Multipliers</p>
                    </div>
                    <span className="rounded-md border border-info/30 bg-info/10 px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-info">One strategy</span>
                  </div>
                  <p className="mt-3 text-xs leading-5 text-dark-300">
                    {marketConfig?.strategy_name || 'Confirmed 15-minute breakout'}: support/resistance break, next-bar confirmation, and EMA 9/21 alignment on 15m, 1h, and 4h. Live ticks build the bars.
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-dark-200">
                    <span className="rounded-md border border-dark-700 px-2 py-1">Stake ${marketConfig?.stake?.toFixed(2) || '1.00'}</span>
                    <span className="rounded-md border border-dark-700 px-2 py-1">{marketConfig?.multiplier ?? 100}x multiplier</span>
                    <span className="rounded-md border border-dark-700 px-2 py-1">Stop loss ${marketConfig?.stop_loss_usd?.toFixed(2) || '0.50'}</span>
                    <span className="rounded-md border border-dark-700 px-2 py-1">Take profit ${marketConfig?.take_profit_usd?.toFixed(2) || '1.00'}</span>
                    <span className="rounded-md border border-dark-700 px-2 py-1">Up to {marketConfig?.max_open_positions?.toLocaleString() || '1,001'} open positions</span>
                  </div>
                </section>
                <div className="mt-3 flex flex-col gap-4 border-t border-dark-700 pt-4 sm:flex-row sm:items-center sm:justify-between">
                  <p className="max-w-md text-xs leading-5 text-dark-400">
                    Create a demo token in Deriv Settings → API Token and enter its matching demo account ID.
                  </p>
                  <button
                    type="submit"
                    disabled={isStarting}
                    className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-lg bg-signal px-5 py-2.5 text-sm font-semibold text-dark-950 transition-colors hover:bg-[#d0eb93] disabled:cursor-not-allowed disabled:bg-dark-600 disabled:text-dark-300"
                  >
                    <Power size={16} />
                    {isStarting ? 'Connecting…' : 'Connect and start'}
                  </button>
                </div>
              </form>
            </section>

            <aside className="rounded-2xl border border-dark-700 bg-dark-900/70 p-5 sm:p-6" aria-label="Startup sequence">
              <div className="flex items-center justify-between border-b border-dark-700 pb-4">
                <div>
                  <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-dark-400">Startup sequence</p>
                  <h3 className="mt-1 text-sm font-semibold text-dark-100">What happens next</h3>
                </div>
                <Activity size={18} className="text-dark-400" aria-hidden="true" />
              </div>
              <ol className="mt-5 space-y-0">
                {[
                  ['01', 'Verify demo account', 'Authenticate token and account'],
                  ['02', 'Reconcile positions', 'Check balance and open contracts'],
                  ['03', 'Activate strategy', 'Trade only when safety checks pass'],
                ].map(([step, title, description], index) => (
                  <li key={step} className="relative flex gap-3 pb-5 last:pb-0">
                    {index < 2 && <span className="absolute left-[13px] top-7 h-[calc(100%-8px)] w-px bg-dark-700" aria-hidden="true" />}
                    <span className={`relative z-10 grid h-7 w-7 shrink-0 place-items-center rounded-full border font-mono text-[10px] ${index === 0 ? 'border-signal/40 bg-signal/10 text-signal' : 'border-dark-600 bg-dark-800 text-dark-400'}`}>
                      {step}
                    </span>
                    <span className="min-w-0 pt-0.5">
                      <span className="block text-sm font-medium text-dark-100">{title}</span>
                      <span className="mt-0.5 block text-xs leading-5 text-dark-400">{description}</span>
                    </span>
                  </li>
                ))}
              </ol>
              <div className="mt-6 rounded-lg border border-dark-700 bg-dark-950/70 p-3.5">
                <p className="flex items-center gap-2 text-xs font-medium text-dark-200"><Shield size={14} className="text-info" /> Risk controls stay enabled</p>
                <p className="mt-1.5 pl-[22px] text-xs leading-5 text-dark-400">Daily loss, stake, exposure, and open-contract limits apply; risk limits can block entries before the position ceiling.</p>
              </div>
            </aside>
          </div>
        )}

        {/* Bot Running */}
        {botStatus?.is_running && (
          <>
            {/* Control Panel */}
            <section className="mb-5 rounded-2xl border border-dark-700 bg-dark-900/90 p-5 sm:p-6" aria-labelledby="controls-title">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-dark-400">Engine</p>
                  <h2 id="controls-title" className="mt-1 text-lg font-semibold">Trading controls</h2>
                </div>
                <button
                  onClick={handleStopBot}
                  className="rounded-lg border border-loss/30 bg-loss/10 px-4 py-2 text-sm font-medium text-loss transition-colors hover:bg-loss/20"
                >
                  Stop Bot
                </button>
              </div>
              
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <button
                  onClick={handleToggleTrading}
                  disabled={!botStatus.is_trading_active && unresolvedOrders.length > 0}
                  aria-describedby={!botStatus.is_trading_active && unresolvedOrders.length > 0 ? 'trading-blocked-note' : undefined}
                  className={`min-h-12 rounded-lg border font-medium transition-colors flex items-center justify-center gap-2 disabled:cursor-not-allowed disabled:border-dark-700 disabled:bg-dark-950 disabled:text-dark-500 ${
                    botStatus.is_trading_active
                      ? 'border-warning/30 bg-warning/10 text-warning hover:bg-warning/20'
                      : 'border-profit/30 bg-profit/10 text-profit hover:bg-profit/20'
                  }`}
                >
                  {botStatus.is_trading_active ? (
                    <>
                      <Pause size={20} />
                      Pause Trading
                    </>
                  ) : (
                    <>
                      <Play size={20} />
                      {unresolvedOrders.length > 0 ? 'Resolve order to resume' : 'Resume Trading'}
                    </>
                  )}
                </button>
                
                <div className="rounded-lg border border-dark-700 bg-dark-950/60 p-3.5">
                  <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-dark-400">Status</div>
                  <div className="flex items-center gap-2 mt-1">
                    <div className={`w-3 h-3 rounded-full ${
                      botStatus.is_trading_active ? 'bg-profit status-online' : 'bg-dark-500'
                    }`} />
                    <span className="font-medium">
                      {botStatus.is_trading_active ? 'Trading Active' : 'Trading Paused'}
                    </span>
                  </div>
                </div>
                
                <div className="rounded-lg border border-dark-700 bg-dark-950/60 p-3.5">
                  <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-dark-400">Symbol</div>
                  <div className="mt-1 font-mono text-base font-semibold">
                    BOOM1000
                  </div>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-2" aria-label="Configured market and product">
                <span className="rounded-md border border-dark-700 bg-dark-950 px-2 py-1 font-mono text-[10px] text-dark-200">BOOM1000</span>
                <span className="rounded-md border border-dark-700 bg-dark-950 px-2 py-1 font-mono text-[10px] text-dark-200">MULTUP / MULTDOWN</span>
                <span className="rounded-md border border-dark-700 bg-dark-950 px-2 py-1 font-mono text-[10px] text-dark-200">Broker-side stop loss and take profit</span>
              </div>
            </section>

            {botStatus.strategy_status && (
              <section className="mb-5 rounded-2xl border border-dark-700 bg-dark-900/80 p-5 sm:p-6" aria-labelledby="strategy-status-title">
                <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
                  <h3 id="strategy-status-title" className="text-sm font-semibold">
                    {botStatus.strategy_name || botStatus.strategy_status.strategy_name}
                  </h3>
                  <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-dark-400">
                    {botStatus.strategy_status.input_basis || 'Minute-candle signals'}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <MetricCard icon={<Activity className="text-info" />} label="Live ticks" value={`${botStatus.tick_count ?? 0}`} />
                  <MetricCard icon={<BarChart3 className="text-info" />} label="Closed bars · 15m / 1h / 4h" value={`${botStatus.strategy_status.bars_seen?.['15m'] ?? 0} / ${botStatus.strategy_status.bars_seen?.['1h'] ?? 0} / ${botStatus.strategy_status.bars_seen?.['4h'] ?? 0}`} />
                  <MetricCard icon={<TrendingUp className="text-profit" />} label="Signals" value={`${botStatus.strategy_status.total_signals ?? 0}`} />
                  <MetricCard icon={<Shield className="text-warning" />} label="Settled win rate" value={`${(botStatus.strategy_status.win_rate ?? 0).toFixed(1)}%`} subtitle={`${botStatus.strategy_status.wins ?? 0}W / ${botStatus.strategy_status.losses ?? 0}L`} />
                </div>
              </section>
            )}

            {unresolvedOrders.length > 0 && (
            <section className="mb-5 rounded-2xl border border-warning/35 bg-dark-900 p-5 sm:p-6" aria-labelledby="recovery-title">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                  <h3 id="recovery-title" className="text-base font-semibold text-warning">Review an uncertain order</h3>
                  <span className="rounded-md border border-warning/30 bg-warning/10 px-2 py-1 font-mono text-[10px] uppercase tracking-[0.14em] text-warning">Trading paused</span>
                </div>
                <p id="trading-blocked-note" role="alert" className="mb-4 max-w-3xl text-sm leading-6 text-dark-300">
                  New trades are paused because Deriv did not confirm whether a buy completed. Check the demo account statement first. Link the exact contract ID if the buy appears, or confirm it did not execute if it is absent.
                </p>
                <div className="space-y-4">
                  {unresolvedOrders.map((order) => (
                    <div key={order.id} className="border-t border-dark-700 pt-4 first:border-t-0 first:pt-0">
                      <p className="font-medium">
                        Order #{order.id}: {order.symbol} {order.contract_type}, ${order.stake.toFixed(2)}, {order.duration_unit === 'open' ? 'open-ended' : `${order.duration} ${order.duration_unit === 'm' ? 'min' : order.duration_unit}`}
                      </p>
                      {order.error_message && <p className="text-sm text-dark-300 mt-1">{order.error_message}</p>}
                      <label htmlFor={`contract-id-${order.id}`} className="block text-sm text-dark-200 mt-4 mb-2">
                        Deriv contract ID from the account statement
                      </label>
                      <input
                        id={`contract-id-${order.id}`}
                        inputMode="numeric"
                        value={contractIds[order.id] || ''}
                        onChange={(event) => setContractIds((current) => ({ ...current, [order.id]: event.target.value.replace(/\D/g, '') }))}
                        className="w-full rounded-lg border border-dark-600 bg-dark-950 px-3 py-2.5 text-sm text-dark-50 placeholder:text-dark-500 focus:border-info"
                        placeholder="Enter contract ID"
                      />
                      <div className="flex flex-col sm:flex-row gap-3 mt-3">
                        <button
                          type="button"
                          disabled={resolvingOrderId !== null || !contractIds[order.id]}
                          onClick={() => void resolveOrder(order.id, { contract_id: Number(contractIds[order.id]) })}
                          className="rounded-lg bg-signal px-4 py-2.5 text-sm font-semibold text-dark-950 transition-colors hover:bg-[#d0eb93] disabled:bg-dark-600 disabled:text-dark-300"
                        >
                          Verify and link contract
                        </button>
                        <button
                          type="button"
                          disabled={resolvingOrderId !== null}
                          onClick={() => void confirmOrderNotExecuted(order.id)}
                          className="rounded-lg border border-dark-600 px-4 py-2.5 text-sm font-medium text-dark-200 transition-colors hover:bg-dark-800 disabled:opacity-50"
                        >
                          Confirm no buy executed
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Metrics Grid */}
            <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {/* Balance */}
              <MetricCard
                icon={<DollarSign className="text-info" />}
                label="Balance"
                value={`${riskSummary?.current_balance?.toFixed(2) || '0.00'} ${botStatus.currency}`}
              />
              
              {/* PnL */}
              <MetricCard
                icon={riskSummary?.realized_pnl !== undefined && riskSummary.realized_pnl < 0
                  ? <TrendingDown className="text-loss" />
                  : <TrendingUp className="text-profit" />}
                label="Daily PnL"
                value={`${riskSummary?.realized_pnl?.toFixed(2) || '0.00'}`}
                tone={riskSummary?.realized_pnl !== undefined && riskSummary.realized_pnl < 0 ? 'negative' : 'positive'}
              />
              
              {/* Open Contracts */}
              <MetricCard
                icon={<Activity className="text-warning" />}
                label="Open Contracts"
                value={`${riskSummary?.open_contracts ?? 0} / ${riskSummary?.max_open_contracts ?? 1001}`}
              />
              
              {/* Win Rate */}
              <MetricCard
                icon={<BarChart3 className="text-info" />}
                label="Win Rate"
                value={`${riskSummary?.win_rate?.toFixed(1) || '0.0'}%`}
                subtitle={`${riskSummary?.total_trades || 0} trades`}
              />
            </div>

            {/* Risk Panel */}
            {riskSummary?.is_breaker_tripped && (
              <div className="mb-5 rounded-xl border border-loss/30 bg-loss/5 p-5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <AlertTriangle className="text-loss" size={24} />
                    <div>
                      <h3 className="text-lg font-semibold text-loss">Circuit Breaker Tripped</h3>
                      <p className="text-dark-300 text-sm mt-1">{riskSummary.breaker_reason}</p>
                    </div>
                  </div>
                  <button
                    onClick={handleResetBreaker}
                    className="rounded-lg border border-loss/30 bg-loss/10 px-5 py-2 text-sm font-medium text-loss transition-colors hover:bg-loss/20"
                  >
                    Reset Breaker
                  </button>
                </div>
              </div>
            )}

            {/* Exposure Bar */}
            <section className="mb-5 rounded-2xl border border-dark-700 bg-dark-900/80 p-5 sm:p-6" aria-labelledby="risk-title">
              <h3 id="risk-title" className="mb-5 flex items-center gap-2 text-sm font-semibold">
                <Shield className="text-info" />
                Risk Management
              </h3>
              
              <div className="grid gap-5 md:grid-cols-2 md:gap-8">
                <div>
                  <div className="flex justify-between text-sm mb-2">
                    <span className="text-dark-400">Total Exposure</span>
                    <span className="font-mono text-xs font-medium tabular-nums">
                      ${riskSummary?.total_exposure?.toFixed(2) || '0.00'} / ${riskSummary?.max_total_exposure || 0}
                    </span>
                  </div>
                  <div className="h-2 bg-dark-700 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-info transition-all"
                      style={{
                        width: `${((riskSummary?.total_exposure || 0) / (riskSummary?.max_total_exposure || 1)) * 100}%`
                      }}
                    />
                  </div>
                </div>
                
                <div>
                  <div className="flex justify-between text-sm mb-2">
                    <span className="text-dark-400">Daily Loss</span>
                    <span className="font-mono text-xs font-medium tabular-nums">
                      ${Math.abs(riskSummary?.realized_pnl || 0).toFixed(2)} / ${riskSummary?.daily_loss_limit || 0}
                    </span>
                  </div>
                  <div className="h-2 bg-dark-700 rounded-full overflow-hidden">
                    <div
                      className={`h-full transition-all ${
                        (riskSummary?.realized_pnl || 0) < 0 ? 'bg-loss' : 'bg-profit'
                      }`}
                      style={{
                        width: `${(Math.abs(riskSummary?.realized_pnl || 0) / (riskSummary?.daily_loss_limit || 1)) * 100}%`
                      }}
                    />
                  </div>
                </div>
              </div>
            </section>

          </>
        )}
        <footer className="mt-auto flex flex-col gap-1 border-t border-dark-800 pt-4 text-[11px] text-dark-400 sm:flex-row sm:items-center sm:justify-between">
          <span>DERIV MULTIPLIERS · DEMO ENGINE</span>
          <span>Trading remains subject to configured risk limits</span>
        </footer>
      </div>
    </main>
  )
}

function MetricCard({ 
  icon, 
  label, 
  value, 
  tone,
  subtitle 
}: { 
  icon: React.ReactNode
  label: string
  value: string
  tone?: 'positive' | 'negative'
  subtitle?: string
}) {
  return (
    <div className="rounded-xl border border-dark-700 bg-dark-900/80 px-4 py-4 sm:px-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        <span className="font-mono text-[10px] font-medium uppercase tracking-[0.15em] text-dark-400">{label}</span>
        {icon}
      </div>
      <div className={`text-2xl font-semibold tracking-tight tabular-nums ${tone === 'negative' ? 'text-loss' : tone === 'positive' ? 'text-profit' : 'text-dark-50'}`}>{value}</div>
      {subtitle && (
        <div className="text-xs text-dark-400 mt-1">{subtitle}</div>
      )}
    </div>
  )
}
