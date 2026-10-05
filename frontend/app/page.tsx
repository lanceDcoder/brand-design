'use client'

import { useState, useEffect } from 'react'
import { 
  Activity, Power, Pause, Play, AlertTriangle, 
  TrendingUp, TrendingDown, DollarSign, Shield,
  Wifi, WifiOff, RefreshCw, BarChart3
} from 'lucide-react'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000'

interface BotStatus {
  status: string
  is_running: boolean
  is_trading_active: boolean
  is_connected: boolean
  is_authenticated: boolean
  is_reconciled: boolean
  symbol: string
  anchor_price: number
  current_price: number
  tick_count: number
  balance: number
  currency: string
  grid_status?: {
    total_triggers: number
    total_wins: number
    total_losses: number
    win_rate: number
    levels: any[]
  }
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

export default function Dashboard() {
  const [botStatus, setBotStatus] = useState<BotStatus | null>(null)
  const [riskSummary, setRiskSummary] = useState<RiskSummary | null>(null)
  const [isConnected, setIsConnected] = useState(false)
  const [apiToken, setApiToken] = useState('')
  const [isStarting, setIsStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)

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
        const [statusRes, riskRes] = await Promise.all([
          fetch(`${API_URL}/api/bot/status`),
          fetch(`${API_URL}/api/risk/summary`)
        ])
        
        if (statusRes.ok) {
          const status = await statusRes.json()
          setBotStatus(status)
        }
        
        if (riskRes.ok) {
          const risk = await riskRes.json()
          setRiskSummary(risk)
        }
      } catch (err) {
        console.error('Failed to fetch status:', err)
      }
    }
    
    fetchStatus()
    const interval = setInterval(fetchStatus, 2000)
    
    return () => clearInterval(interval)
  }, [])

  const handleStartBot = async () => {
    if (!apiToken) {
      setError('Please enter your Deriv API token')
      return
    }
    
    setIsStarting(true)
    setError(null)
    
    try {
      const res = await fetch(`${API_URL}/api/bot/start?api_token=${apiToken}`, {
        method: 'POST'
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
      await fetch(`${API_URL}/api/bot/stop`, { method: 'POST' })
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
      await fetch(`${API_URL}/api/bot/enable-trading?enabled=${enabled}`, {
        method: 'POST'
      })
    } catch (err: any) {
      setError(err.message)
    }
  }

  const handleResetBreaker = async () => {
    if (!confirm('Reset circuit breaker? This will allow trading to resume.')) return
    
    try {
      await fetch(`${API_URL}/api/risk/reset-breaker`, { method: 'POST' })
    } catch (err: any) {
      setError(err.message)
    }
  }

  return (
    <div className="min-h-screen bg-dark-950 p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-8">
          <div>
            <h1 className="text-3xl font-bold text-white flex items-center gap-3">
              <BarChart3 className="text-info" />
              Deriv Grid Bot
            </h1>
            <p className="text-dark-400 mt-1">Automated Grid Trading Dashboard</p>
          </div>
          
          <div className="flex items-center gap-4">
            <div className={`flex items-center gap-2 px-4 py-2 rounded-lg ${
              isConnected ? 'bg-profit/10 text-profit' : 'bg-loss/10 text-loss'
            }`}>
              {isConnected ? <Wifi size={18} /> : <WifiOff size={18} />}
              <span className="text-sm font-medium">
                {isConnected ? 'Connected' : 'Disconnected'}
              </span>
            </div>
          </div>
        </div>

        {/* Error Message */}
        {error && (
          <div className="bg-loss/10 border border-loss/30 rounded-lg p-4 mb-6 flex items-center gap-3">
            <AlertTriangle className="text-loss" size={20} />
            <span className="text-loss">{error}</span>
          </div>
        )}

        {/* Start Bot Panel */}
        {!botStatus?.is_running && (
          <div className="bg-dark-800 rounded-xl p-6 mb-6">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <Power className="text-info" />
              Start Trading Bot
            </h2>
            
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-dark-300 mb-2">
                  Deriv API Token (Demo Account)
                </label>
                <input
                  type="password"
                  value={apiToken}
                  onChange={(e) => setApiToken(e.target.value)}
                  placeholder="Enter your Deriv API token"
                  className="w-full px-4 py-3 bg-dark-900 border border-dark-600 rounded-lg text-white placeholder-dark-500 focus:outline-none focus:ring-2 focus:ring-info"
                />
                <p className="text-xs text-dark-400 mt-2">
                  Get your API token from Deriv Settings → API Token. Use a demo account token for testing.
                </p>
              </div>
              
              <button
                onClick={handleStartBot}
                disabled={isStarting}
                className="w-full py-3 bg-info hover:bg-info/80 disabled:bg-dark-600 rounded-lg font-semibold transition-colors"
              >
                {isStarting ? 'Starting...' : 'Start Bot'}
              </button>
            </div>
          </div>
        )}

        {/* Bot Running */}
        {botStatus?.is_running && (
          <>
            {/* Control Panel */}
            <div className="bg-dark-800 rounded-xl p-6 mb-6">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-xl font-semibold">Trading Controls</h2>
                <button
                  onClick={handleStopBot}
                  className="px-4 py-2 bg-loss hover:bg-loss/80 rounded-lg font-medium transition-colors"
                >
                  Stop Bot
                </button>
              </div>
              
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <button
                  onClick={handleToggleTrading}
                  className={`p-4 rounded-lg font-medium transition-colors flex items-center justify-center gap-2 ${
                    botStatus.is_trading_active
                      ? 'bg-warning/10 text-warning hover:bg-warning/20'
                      : 'bg-profit/10 text-profit hover:bg-profit/20'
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
                      Resume Trading
                    </>
                  )}
                </button>
                
                <div className="p-4 bg-dark-700 rounded-lg">
                  <div className="text-sm text-dark-400">Status</div>
                  <div className="flex items-center gap-2 mt-1">
                    <div className={`w-3 h-3 rounded-full ${
                      botStatus.is_trading_active ? 'bg-profit status-online' : 'bg-dark-500'
                    }`} />
                    <span className="font-medium">
                      {botStatus.is_trading_active ? 'Trading Active' : 'Trading Paused'}
                    </span>
                  </div>
                </div>
                
                <div className="p-4 bg-dark-700 rounded-lg">
                  <div className="text-sm text-dark-400">Symbol</div>
                  <div className="font-medium text-lg mt-1">{botStatus.symbol}</div>
                </div>
              </div>
            </div>

            {/* Metrics Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
              {/* Balance */}
              <MetricCard
                icon={<DollarSign className="text-info" />}
                label="Balance"
                value={`${riskSummary?.current_balance?.toFixed(2) || '0.00'} ${botStatus.currency}`}
                change={riskSummary?.total_pnl}
              />
              
              {/* PnL */}
              <MetricCard
                icon={<TrendingUp className="text-profit" />}
                label="Daily PnL"
                value={`${riskSummary?.realized_pnl?.toFixed(2) || '0.00'}`}
                change={riskSummary?.realized_pnl}
              />
              
              {/* Open Contracts */}
              <MetricCard
                icon={<Activity className="text-warning" />}
                label="Open Contracts"
                value={`${riskSummary?.open_contracts || 0} / ${riskSummary?.max_open_contracts || 10}`}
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
              <div className="bg-loss/10 border border-loss/30 rounded-xl p-6 mb-6">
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
                    className="px-6 py-2 bg-loss hover:bg-loss/80 rounded-lg font-medium transition-colors"
                  >
                    Reset Breaker
                  </button>
                </div>
              </div>
            )}

            {/* Exposure Bar */}
            <div className="bg-dark-800 rounded-xl p-6 mb-6">
              <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                <Shield className="text-info" />
                Risk Management
              </h3>
              
              <div className="space-y-4">
                <div>
                  <div className="flex justify-between text-sm mb-2">
                    <span className="text-dark-400">Total Exposure</span>
                    <span className="font-medium">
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
                    <span className="font-medium">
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
            </div>

            {/* Grid Status */}
            {botStatus.grid_status && (
              <div className="bg-dark-800 rounded-xl p-6">
                <h3 className="text-lg font-semibold mb-4">Grid Status</h3>
                
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                  <div>
                    <div className="text-sm text-dark-400">Anchor Price</div>
                    <div className="text-xl font-bold">{botStatus.anchor_price?.toFixed(2)}</div>
                  </div>
                  <div>
                    <div className="text-sm text-dark-400">Current Price</div>
                    <div className="text-xl font-bold">{botStatus.current_price?.toFixed(2)}</div>
                  </div>
                  <div>
                    <div className="text-sm text-dark-400">Total Triggers</div>
                    <div className="text-xl font-bold">{botStatus.grid_status.total_triggers}</div>
                  </div>
                  <div>
                    <div className="text-sm text-dark-400">Win Rate</div>
                    <div className="text-xl font-bold">{botStatus.grid_status.win_rate?.toFixed(1)}%</div>
                  </div>
                </div>
                
                <div className="text-sm text-dark-400">
                  Grid Levels: {botStatus.grid_status.levels?.length || 0} ({riskSummary?.winning_trades || 0}W / {riskSummary?.losing_trades || 0}L)
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}

function MetricCard({ 
  icon, 
  label, 
  value, 
  change, 
  subtitle 
}: { 
  icon: React.ReactNode
  label: string
  value: string
  change?: number
  subtitle?: string
}) {
  return (
    <div className="bg-dark-800 rounded-xl p-5">
      <div className="flex items-center justify-between mb-2">
        <span className="text-dark-400 text-sm">{label}</span>
        {icon}
      </div>
      <div className="text-2xl font-bold">{value}</div>
      {change !== undefined && (
        <div className={`text-sm mt-1 ${change >= 0 ? 'text-profit' : 'text-loss'}`}>
          {change >= 0 ? '+' : ''}{change.toFixed(2)}
        </div>
      )}
      {subtitle && (
        <div className="text-xs text-dark-400 mt-1">{subtitle}</div>
      )}
    </div>
  )
}
