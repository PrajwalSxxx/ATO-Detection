import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { getAlerts, getAlertDetail, updateAlertStatus, getUnresolvedAlertCount, resolveAllAlerts } from '@/services/api'

export function useAlerts(params = {}) {
  const queryClient = useQueryClient()

  const alertsQuery = useQuery({
    queryKey: ['alerts', params],
    queryFn: async () => {
      const { data } = await getAlerts(params)
      return data
    },
    keepPreviousData: true,
    refetchInterval: 5000,
  })

  const updateStatusMutation = useMutation({
    mutationFn: async ({ id, status, note }) => {
      const { data } = await updateAlertStatus(id, { status, note })
      return data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['alerts'] })
      queryClient.invalidateQueries({ queryKey: ['unresolved-alert-count'] })
      queryClient.invalidateQueries({ queryKey: ['recent-unresolved-alerts'] })
    },
  })

  return {
    alerts: alertsQuery.data?.items || [],
    total: alertsQuery.data?.total || 0,
    page: alertsQuery.data?.page || 1,
    pageSize: alertsQuery.data?.page_size || 25,
    isLoading: alertsQuery.isLoading,
    isFetching: alertsQuery.isFetching,
    error: alertsQuery.error,
    refetch: alertsQuery.refetch,
    updateStatus: updateStatusMutation.mutateAsync,
    isUpdating: updateStatusMutation.isPending,
  }
}

export function useAlertDetail(id) {
  return useQuery({
    queryKey: ['alert-detail', id],
    queryFn: async () => {
      if (!id) return null
      const { data } = await getAlertDetail(id)
      return data
    },
    enabled: !!id,
  })
}

export function useUnresolvedAlertSummary() {
  return useQuery({
    queryKey: ['unresolved-alert-summary'],
    queryFn: async () => {
      const { data } = await getUnresolvedAlertCount()
      return data
    },
    refetchInterval: 20000,
  })
}

export function useResolveAllAlerts() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data } = await resolveAllAlerts()
      return data
    },
    onSuccess: (result) => {
      const summary = {
        count: result.remaining_count || 0,
        high: result.remaining_high || 0,
        critical: result.remaining_critical || 0,
      }
      queryClient.setQueryData(['unresolved-alert-count'], summary.count)
      queryClient.setQueryData(['unresolved-alert-summary'], summary)
      queryClient.setQueryData(['recent-unresolved-alerts'], result.remaining_open_alerts || [])

      const cutoff = Date.parse(result.cutoff || '')
      for (const [queryKey, cached] of queryClient.getQueriesData({ queryKey: ['alerts'] })) {
        if (!cached?.items) continue
        const statusFilter = queryKey[1]?.status
        let removed = 0
        const items = cached.items.flatMap((alert) => {
          const isBeforeCutoff = Number.isFinite(cutoff) && Date.parse(alert.created_at) < cutoff
          const isEligible = isBeforeCutoff && ['open', 'investigating'].includes(alert.status)
          if (isEligible && ['open', 'investigating'].includes(statusFilter)) {
            removed += 1
            return []
          }
          if (isEligible && (!statusFilter || ['all', 'ALL'].includes(statusFilter))) {
            return [{ ...alert, status: 'resolved', resolved_by: result.resolved_by, resolved_at: result.cutoff, resolution_note: 'Bulk resolved' }]
          }
          return [alert]
        })
        queryClient.setQueryData(queryKey, {
          ...cached,
          items,
          total: Math.max(0, (cached.total || 0) - removed),
          total_pages: Math.max(1, Math.ceil(Math.max(0, (cached.total || 0) - removed) / (cached.page_size || 20))),
        })
      }

      queryClient.invalidateQueries({ queryKey: ['alerts'] })
      queryClient.invalidateQueries({ queryKey: ['unresolved-alert-count'] })
      queryClient.invalidateQueries({ queryKey: ['unresolved-alert-summary'] })
      queryClient.invalidateQueries({ queryKey: ['recent-unresolved-alerts'] })
    },
  })
}
