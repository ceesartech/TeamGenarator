import axios, { AxiosInstance, AxiosError } from 'axios'

const API_BASE = import.meta.env.VITE_API_BASE || ''

export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

interface ApiErrorResponse {
  detail?: string
}

// Response interceptor for error handling
apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorResponse>) => {
    const message = error.response?.data?.detail || error.message || 'An error occurred'
    console.error('API Error:', message)
    return Promise.reject(error)
  }
)

// Types
export interface Player {
  player_id: number
  name: string
  web_name?: string
  club_id: number
  club_name?: string
  position: 'GK' | 'DEF' | 'MID' | 'FWD'
  price: number
  total_points?: number
  form?: number
  selected_by_percent?: number
  minutes?: number
  goals_scored?: number
  assists?: number
  clean_sheets?: number
  status?: string
  news?: string
  chance_of_playing_next_round?: number
  expected_points?: number
  expected_minutes?: number
  ep_by_week?: Record<number, number>
}

export interface SquadPlayer extends Player {
  is_captain: boolean
  is_vice_captain: boolean
  is_starter: boolean
  bench_order?: number
}

export interface Squad {
  players: SquadPlayer[]
  total_value: number
  bank?: number
  expected_points?: number
}

export interface TransferPlan {
  players_out: Player[]
  players_in: Player[]
  transfer_count: number
  free_transfers_used: number
  hits_taken: number
  points_cost: number
  net_cost?: number
}

export interface CaptaincyByWeek {
  week: number
  captain_id: number
  captain_name?: string
}

export interface OptimizeMeta {
  objective_value: number
  weeks: number[]
  discount: number
  budget: number
  max_per_club: number
  variant?: string
}

export interface OptimizeResponse {
  status: string
  stored?: { pk: string; sk: string }
  result: Squad
  captaincy: CaptaincyByWeek[]
  meta: OptimizeMeta
  transfer_plan?: TransferPlan
  error?: string
}

export interface OptimizeRequest {
  gameweek: number
  variant?: string
  budget?: number
  horizon?: number
  discount?: number
  max_per_club?: number
  positions_quota?: Record<string, number>
  captain_allowed_positions?: string[]
  must_include_ids?: number[]
  must_exclude_ids?: number[]
  force_names?: string[]
  current_squad_ids?: number[]
  free_transfers?: number
  transfer_cost?: number
  suggest_only?: boolean
}

export interface Metadata {
  current_gameweek: number
  next_gameweek?: number
  next_deadline?: string
  total_players: number
  teams: TeamInfo[]
  positions: string[]
  default_budget: number
  default_horizon: number
}

export interface TeamInfo {
  team_id: number
  name: string
  short_name: string
  strength?: number
}

export interface AccountSummary {
  team_id: number
  manager_name: string
  team_name: string
  overall_points: number
  overall_rank?: number
  gameweek_points?: number
  bank: number
  team_value: number
  free_transfers: number
  active_chip?: string
  chips_available: string[]
}

export interface HealthCheck {
  status: string
  version: string
  environment: string
  models_loaded: boolean
  database_connected: boolean
  timestamp: string
}

// Account Configuration
export interface AccountConfigRequest {
  email: string
  password: string
  team_id: number
}

export interface AccountConfigResponse {
  status: string
  session_token: string
  team_id: number
  message: string
}

export interface AccountStatus {
  configured: boolean
  team_id?: number
  authenticated: boolean
  last_sync?: string
}

// Chip Types
export type ChipType = 'wildcard' | 'freehit' | '3xc' | 'bboost'

export interface ChipStatus {
  wildcard_available: boolean
  wildcard_used_gw?: number
  freehit_available: boolean
  freehit_used_gw?: number
  triple_captain_available: boolean
  triple_captain_used_gw?: number
  bench_boost_available: boolean
  bench_boost_used_gw?: number
}

export interface ChipRecommendation {
  chip: ChipType
  recommended_gameweek: number
  confidence: number
  reason: string
  expected_points_gain: number
}

export interface ChipStrategyResponse {
  current_gameweek: number
  recommendations: ChipRecommendation[]
  blank_gameweeks: number[]
  double_gameweeks: number[]
}

// Smart Optimization
export interface SmartOptimizeRequest extends OptimizeRequest {
  consider_chips?: boolean
  chip_status?: ChipStatus
  active_chip?: ChipType
}

export interface SmartOptimizeResponse extends OptimizeResponse {
  chip_recommendation?: ChipRecommendation
  all_chip_recommendations: ChipRecommendation[]
}

// Scheduler
export interface ScheduleConfig {
  enabled: boolean
  hours_before_deadline: number
  auto_apply: boolean
  max_hits: number
  notify_email?: string
}

export interface ScheduleStatus {
  enabled: boolean
  next_run?: string
  last_run?: string
  last_result?: string
  next_deadline?: string
}

// API functions
export const api = {
  // Health
  getHealth: async (): Promise<HealthCheck> => {
    const { data } = await apiClient.get('/health')
    return data
  },

  // Metadata
  getMetadata: async (): Promise<Metadata> => {
    const { data } = await apiClient.get('/api/v1/metadata')
    return data
  },

  // Players
  getPlayers: async (params?: {
    gameweek?: number
    position?: string
    min_price?: number
    max_price?: number
    search?: string
    limit?: number
  }): Promise<Player[]> => {
    const { data } = await apiClient.get('/api/v1/players', { params })
    return data
  },

  // Predictions
  getXpts: async (gameweek: number, horizon?: number): Promise<{
    gameweek: number
    horizon: number
    predictions: Player[]
  }> => {
    const { data } = await apiClient.get('/api/v1/xpts', {
      params: { gameweek, horizon },
    })
    return data
  },

  // Optimization
  optimize: async (request: OptimizeRequest): Promise<OptimizeResponse> => {
    const { data } = await apiClient.post('/api/v1/optimize', request)
    return data
  },

  getSquad: async (gameweek: number, variant?: string): Promise<Squad> => {
    const { data } = await apiClient.get('/api/v1/squad', {
      params: { gameweek, variant },
    })
    return data
  },

  getExplain: async (gameweek: number, variant?: string) => {
    const { data } = await apiClient.get('/api/v1/explain', {
      params: { gameweek, variant },
    })
    return data
  },

  // Account
  getAccountSummary: async (team_id?: number): Promise<AccountSummary> => {
    const { data } = await apiClient.get('/api/v1/account/summary', {
      params: team_id ? { team_id } : {},
    })
    return data
  },

  getCurrentTeam: async (team_id?: number) => {
    const { data } = await apiClient.get('/api/v1/account/team', {
      params: team_id ? { team_id } : {},
    })
    return data
  },

  applyPlan: async (transfer_plan: TransferPlan, dry_run = true, confirm_hits = false) => {
    const { data } = await apiClient.post('/api/v1/account/apply-plan', {
      transfer_plan,
      dry_run,
      confirm_hits,
    })
    return data
  },

  // Account Configuration (via UI)
  configureAccount: async (request: AccountConfigRequest): Promise<AccountConfigResponse> => {
    const { data } = await apiClient.post('/api/v1/account/configure', request)
    return data
  },

  getAccountStatus: async (sessionToken?: string): Promise<AccountStatus> => {
    const headers = sessionToken ? { 'X-Session-Token': sessionToken } : {}
    const { data } = await apiClient.get('/api/v1/account/status', { 
      headers,
      params: sessionToken ? { 'X-Session-Token': sessionToken } : {},
    })
    return data
  },

  logout: async (sessionToken: string): Promise<{ status: string; message: string }> => {
    const { data } = await apiClient.delete('/api/v1/account/logout', {
      params: { 'X-Session-Token': sessionToken },
    })
    return data
  },

  // Chip Strategy
  getChipStatus: async (sessionToken?: string): Promise<ChipStatus> => {
    const params = sessionToken ? { 'X-Session-Token': sessionToken } : {}
    const { data } = await apiClient.get('/api/v1/chips/status', { params })
    return data
  },

  getChipStrategy: async (
    currentGameweek: number, 
    horizon?: number, 
    sessionToken?: string
  ): Promise<ChipStrategyResponse> => {
    const params: Record<string, unknown> = { 
      current_gameweek: currentGameweek 
    }
    if (horizon) params.horizon = horizon
    if (sessionToken) params['X-Session-Token'] = sessionToken
    
    const { data } = await apiClient.post('/api/v1/chips/strategy', {
      current_gameweek: currentGameweek,
      horizon: horizon || 10,
    }, { params })
    return data
  },

  // Smart Optimization
  optimizeSmart: async (
    request: SmartOptimizeRequest,
    sessionToken?: string
  ): Promise<SmartOptimizeResponse> => {
    const params = sessionToken ? { 'X-Session-Token': sessionToken } : {}
    const { data } = await apiClient.post('/api/v1/optimize/smart', request, { params })
    return data
  },

  // Scheduler
  getSchedulerStatus: async (sessionToken?: string): Promise<ScheduleStatus> => {
    const params = sessionToken ? { 'X-Session-Token': sessionToken } : {}
    const { data } = await apiClient.get('/api/v1/scheduler/status', { params })
    return data
  },

  configureScheduler: async (
    config: ScheduleConfig,
    sessionToken?: string
  ): Promise<{ status: string; message: string; config: ScheduleConfig }> => {
    const params = sessionToken ? { 'X-Session-Token': sessionToken } : {}
    const { data } = await apiClient.post('/api/v1/scheduler/configure', config, { params })
    return data
  },
}

export default api

