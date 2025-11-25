import axios, { AxiosInstance, AxiosError, InternalAxiosRequestConfig } from 'axios'

const API_BASE = import.meta.env.VITE_API_BASE || ''
const SESSION_TOKEN_KEY = 'fpl_session_token'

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

// Request interceptor to add session token
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = localStorage.getItem(SESSION_TOKEN_KEY)
    if (token) {
      // Add as query parameter (FastAPI expects it this way based on our endpoint definition)
      config.params = {
        ...config.params,
        'X-Session-Token': token,
      }
    }
    return config
  },
  (error) => Promise.reject(error)
)

// Response interceptor for error handling
apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorResponse>) => {
    const message = error.response?.data?.detail || error.message || 'An error occurred'
    console.error('API Error:', message)
    
    // If we get a 401 (session expired), clear the session token
    if (error.response?.status === 401) {
      localStorage.removeItem(SESSION_TOKEN_KEY)
      console.warn('Session expired - token cleared')
    }
    
    return Promise.reject(error)
  }
)

// Helper to get current session token
export const getSessionToken = (): string | null => {
  return localStorage.getItem(SESSION_TOKEN_KEY)
}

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

// Suggestions
export interface PlayerSuggestion {
  player_id: number
  name: string
  position: string
  club_id: number
  price: number
  action: 'keep' | 'sell' | 'captain_pick'
  reason: string
  priority: number
}

export interface OptimizationSuggestions {
  budget: number
  free_transfers: number
  bank: number
  team_value: number
  players_to_keep: PlayerSuggestion[]
  players_to_sell: PlayerSuggestion[]
  captain_picks: PlayerSuggestion[]
  suggested_horizon: number
  suggested_discount: number
  recommended_transfers: number
  max_hits_recommended: number
  transfer_urgency: 'none' | 'low' | 'medium' | 'high' | 'critical'
  chip_to_consider?: string
  chip_reason?: string
  team_health_score: number
  summary: string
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

  getAccountStatus: async (): Promise<AccountStatus> => {
    const { data } = await apiClient.get('/api/v1/account/status')
    return data
  },

  logout: async (): Promise<{ status: string; message: string }> => {
    const { data } = await apiClient.delete('/api/v1/account/logout')
    return data
  },

  // Token-based Authentication (FPL now uses JWT)
  setCookies: async (
    teamId: number,
    accessToken: string,
    refreshToken?: string,
  ): Promise<{
    success: boolean
    session_token: string
    team_id: number
    user_id?: number
    auth_type: string
    message: string
    authenticated: boolean
  }> => {
    const params: Record<string, any> = {
      team_id: teamId,
      access_token: accessToken,
    }
    if (refreshToken) {
      params.refresh_token = refreshToken
    }
    const { data } = await apiClient.post('/api/v1/account/set-cookies', null, { params })
    return data
  },

  validateCookies: async (): Promise<{
    valid: boolean
    message: string
    team_id?: number
    players_count?: number
    bank?: number
    free_transfers?: number
  }> => {
    const { data } = await apiClient.post('/api/v1/account/validate-cookies')
    return data
  },

  getCookieInstructions: async (): Promise<{
    title: string
    steps: string[]
    required_cookies: string[]
    optional_cookies: string[]
    notes: string[]
  }> => {
    const { data } = await apiClient.get('/api/v1/account/cookie-instructions')
    return data
  },

  applyTransfersWithCookies: async (
    transfersIn: number[],
    transfersOut: number[],
    useWildcard?: boolean,
    useFreehit?: boolean
  ): Promise<{
    success: boolean
    message: string
    transfers_made: number
    chip_used?: string
    response?: any
  }> => {
    const { data } = await apiClient.post('/api/v1/account/apply-transfers-with-cookies', null, {
      params: {
        transfers_in: transfersIn,
        transfers_out: transfersOut,
        use_wildcard: useWildcard || false,
        use_freehit: useFreehit || false,
      },
      paramsSerializer: {
        // Handle array params properly
        serialize: (params) => {
          const searchParams = new URLSearchParams()
          Object.entries(params).forEach(([key, value]) => {
            if (Array.isArray(value)) {
              value.forEach(v => searchParams.append(key, String(v)))
            } else {
              searchParams.append(key, String(value))
            }
          })
          return searchParams.toString()
        }
      }
    })
    return data
  },

  // Chip Strategy
  getChipStatus: async (): Promise<ChipStatus> => {
    const { data } = await apiClient.get('/api/v1/chips/status')
    return data
  },

  getChipStrategy: async (
    currentGameweek: number, 
    horizon?: number
  ): Promise<ChipStrategyResponse> => {
    const { data } = await apiClient.post('/api/v1/chips/strategy', {
      current_gameweek: currentGameweek,
      horizon: horizon || 10,
    })
    return data
  },

  // Smart Optimization (session token added automatically by interceptor)
  optimizeSmart: async (request: SmartOptimizeRequest): Promise<SmartOptimizeResponse> => {
    const { data } = await apiClient.post('/api/v1/optimize/smart', request)
    return data
  },

  // Scheduler
  getSchedulerStatus: async (): Promise<ScheduleStatus> => {
    const { data } = await apiClient.get('/api/v1/scheduler/status')
    return data
  },

  configureScheduler: async (
    config: ScheduleConfig
  ): Promise<{ status: string; message: string; config: ScheduleConfig }> => {
    const { data } = await apiClient.post('/api/v1/scheduler/configure', config)
    return data
  },

  // Smart Suggestions
  getSuggestions: async (): Promise<OptimizationSuggestions> => {
    const { data } = await apiClient.get('/api/v1/suggestions')
    return data
  },
}

export default api

