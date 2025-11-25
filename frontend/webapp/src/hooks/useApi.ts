import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api, { OptimizeRequest, TransferPlan } from '../api/client'

// Query keys
export const queryKeys = {
  health: ['health'] as const,
  metadata: ['metadata'] as const,
  players: (params?: Record<string, unknown>) => ['players', params] as const,
  xpts: (gw: number, horizon?: number) => ['xpts', gw, horizon] as const,
  squad: (gw: number, variant?: string) => ['squad', gw, variant] as const,
  account: (teamId?: number) => ['account', teamId] as const,
  team: (teamId?: number) => ['team', teamId] as const,
}

// Health check
export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: api.getHealth,
    staleTime: 1000 * 60, // 1 minute
    refetchInterval: 1000 * 60 * 5, // Refetch every 5 minutes
  })
}

// Metadata
export function useMetadata() {
  return useQuery({
    queryKey: queryKeys.metadata,
    queryFn: api.getMetadata,
    staleTime: 1000 * 60 * 5, // 5 minutes
  })
}

// Players
export function usePlayers(params?: {
  gameweek?: number
  position?: string
  min_price?: number
  max_price?: number
  search?: string
  limit?: number
}) {
  return useQuery({
    queryKey: queryKeys.players(params),
    queryFn: () => api.getPlayers(params),
    staleTime: 1000 * 60 * 2, // 2 minutes
  })
}

// xPts predictions
export function useXpts(gameweek: number, horizon?: number) {
  return useQuery({
    queryKey: queryKeys.xpts(gameweek, horizon),
    queryFn: () => api.getXpts(gameweek, horizon),
    staleTime: 1000 * 60 * 5, // 5 minutes
    enabled: gameweek > 0,
  })
}

// Saved squad
export function useSquad(gameweek: number, variant?: string) {
  return useQuery({
    queryKey: queryKeys.squad(gameweek, variant),
    queryFn: () => api.getSquad(gameweek, variant),
    staleTime: 1000 * 60 * 5,
    enabled: gameweek > 0,
    retry: false, // Don't retry on 404
  })
}

// Account summary
export function useAccountSummary(teamId?: number) {
  return useQuery({
    queryKey: queryKeys.account(teamId),
    queryFn: () => api.getAccountSummary(teamId),
    staleTime: 1000 * 60 * 2,
    retry: false,
  })
}

// Current team
export function useCurrentTeam(teamId?: number) {
  return useQuery({
    queryKey: queryKeys.team(teamId),
    queryFn: () => api.getCurrentTeam(teamId),
    staleTime: 1000 * 60 * 2,
    retry: false,
  })
}

// Optimization mutation
export function useOptimize() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (request: OptimizeRequest) => api.optimize(request),
    onSuccess: (_data, variables) => {
      // Invalidate squad query to show new result
      if (!variables.suggest_only) {
        void queryClient.invalidateQueries({
          queryKey: queryKeys.squad(variables.gameweek, variables.variant),
        })
      }
    },
  })
}

// Apply plan mutation
export function useApplyPlan() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({
      transfer_plan,
      dry_run = true,
      confirm_hits = false,
    }: {
      transfer_plan: TransferPlan
      dry_run?: boolean
      confirm_hits?: boolean
    }) => api.applyPlan(transfer_plan, dry_run, confirm_hits),
    onSuccess: () => {
      // Invalidate account and team queries
      void queryClient.invalidateQueries({ queryKey: ['account'] })
      void queryClient.invalidateQueries({ queryKey: ['team'] })
    },
  })
}

