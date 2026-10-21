import { keepPreviousData } from '@tanstack/vue-query'
import type { AgentOut } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
import type { GalleryCard, GalleryCheck, GalleryFilters, GalleryListing, GalleryUpdate, GalleryUpdateDiff, InstallBody,
  InstallMeta, ListingReview, MyListing, MyReviewState, PublishBody, PublishPreview, PublishResult,
  ReportReason } from '~/types/gallery'
import { queryKeys } from '~/queries/keys'

export function useGalleryQuery(filters: MaybeRefOrGetter<GalleryFilters>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.list({ ...toValue(filters) })),
    queryFn: () => {
      const params = new URLSearchParams()
      for (const [key, value] of Object.entries(toValue(filters))) {
        if (value) params.set(key, String(value))
      }
      const qs = params.toString()
      return api<ApiResponse<GalleryCard[]> & { meta: { categories: Record<string, number>, total: number } }>(
        `/gallery${qs ? `?${qs}` : ''}`)
    },
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000
  })
}

export function useGalleryListingQuery(slug: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.detail(toValue(slug))),
    queryFn: () => api<ApiResponse<GalleryListing>>(`/gallery/${encodeURIComponent(toValue(slug))}`),
    staleTime: 5 * 60_000
  })
}

/** What installing the listing needs from this account (signed in only). */
export function useGalleryCheckQuery(slug: MaybeRefOrGetter<string>, orgAgent: MaybeRefOrGetter<boolean>,
  enabled: MaybeRefOrGetter<boolean> = true) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.check(toValue(slug), toValue(orgAgent))),
    queryFn: () => api<ApiResponse<GalleryCheck>>(
      `/gallery/${encodeURIComponent(toValue(slug))}/check${toValue(orgAgent) ? '?org_agent=true' : ''}`),
    enabled: computed(() => toValue(enabled))
  })
}

export type InstallResult
  = | (ApiResponse<AgentOut> & { meta: InstallMeta })
    | (ApiResponse<{ kind: 'prompt', prompt_template_id: string, name: string }> & { meta: InstallMeta })

export function useInstallListingMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ slug, body }: { slug: string, body: InstallBody }) =>
      api<InstallResult>(`/gallery/${encodeURIComponent(slug)}/install`, { method: 'POST', body }),
    onSuccess: (_data, { slug }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.prompts.all })
      queryClient.invalidateQueries({ queryKey: ['gallery', 'check', slug] })
    }
  })
}

/** A newer version of the listing an agent was installed from (MK3). */
export function useGalleryUpdatesQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.updates(toValue(agentId))),
    queryFn: () => api<ApiResponse<GalleryUpdate[]>>(
      `/gallery/installs/updates?agent_id=${encodeURIComponent(toValue(agentId))}`),
    staleTime: 5 * 60_000
  })
}

export function useGalleryUpdateDiffQuery(installId: MaybeRefOrGetter<string>, enabled: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.diff(toValue(installId))),
    queryFn: () => api<ApiResponse<GalleryUpdateDiff>>(`/gallery/installs/${toValue(installId)}/diff`),
    enabled: computed(() => toValue(enabled) && !!toValue(installId))
  })
}

export function useApplyGalleryUpdateMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (installId: string) => api<ApiResponse<AgentOut> & {
      meta: { saved_version: number | null, tests_updated: boolean, left_out: string[], asks_before: string[] }
    }>(`/gallery/installs/${installId}/update`, { method: 'POST' }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['gallery', 'updates'] })
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.agentVersions.byAgent(res.data.id) })
    }
  })
}

export function useDismissGalleryUpdateMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (installId: string) => api(`/gallery/installs/${installId}/dismiss`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['gallery', 'updates'] })
    }
  })
}

// ── Community (MK4) ──────────────────────────────────────────────────────────

export function usePublishPreviewMutation() {
  const { api } = useApi()
  return useMutation({
    mutationFn: (body: PublishBody) => api<ApiResponse<PublishPreview>>('/gallery/publishing/preview', { method: 'POST', body })
  })
}

export function usePublishMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: PublishBody) => api<ApiResponse<PublishResult>>('/gallery/publishing', { method: 'POST', body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.gallery.mine })
      queryClient.invalidateQueries({ queryKey: ['gallery', 'list'] })
    }
  })
}

export function useMyListingsQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.gallery.mine,
    queryFn: () => api<ApiResponse<MyListing[]>>('/gallery/publishing/mine')
  })
}

export function useUnpublishListingMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (slug: string) => api(`/gallery/publishing/${encodeURIComponent(slug)}/unpublish`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.gallery.mine })
      queryClient.invalidateQueries({ queryKey: ['gallery', 'list'] })
    }
  })
}

export function useListingReviewsQuery(slug: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.reviews(toValue(slug))),
    queryFn: () => api<ApiResponse<ListingReview[]> & { meta: { rating: GalleryCard['rating'] } }>(
      `/gallery/${encodeURIComponent(toValue(slug))}/reviews`)
  })
}

export function useMyReviewQuery(slug: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.gallery.myReview(toValue(slug))),
    queryFn: () => api<ApiResponse<MyReviewState>>(`/gallery/${encodeURIComponent(toValue(slug))}/reviews/mine`)
  })
}

export function useWriteReviewMutation(slug: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { rating: number, comment?: string }) =>
      api<ApiResponse<ListingReview>>(`/gallery/${encodeURIComponent(toValue(slug))}/reviews/mine`, { method: 'PUT', body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.gallery.reviews(toValue(slug)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.gallery.myReview(toValue(slug)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.gallery.detail(toValue(slug)) })
    }
  })
}

export function useReportListingMutation(slug: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useMutation({
    mutationFn: (body: { reason: ReportReason, detail?: string }) =>
      api<ApiResponse<{ reported: boolean, hidden: boolean }>>(
        `/gallery/${encodeURIComponent(toValue(slug))}/report`, { method: 'POST', body })
  })
}

// ── Admin ────────────────────────────────────────────────────────────────────

export interface AdminQueueItem {
  version_id: string
  version: number
  submitted_at: string
  changelog: string | null
  listing: {
    id: string
    slug: string
    name: string
    summary: string
    description: string | null
    kind: string
    category: string
    status: string
    owner_org_id: string | null
  }
  publisher_email: string | null
  snapshot: Record<string, unknown>
  requirements: { note?: string }
  scan_report: Record<string, unknown> | null
  flags: string[]
}

export interface AdminReportItem {
  listing: { id: string, slug: string, name: string, status: string, source: string }
  open_reports: number
  reasons: string[]
  reports: { reason: string, detail: string | null, created_at: string }[]
}

export function useAdminGalleryQueueQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.gallery.adminQueue,
    queryFn: () => api<ApiResponse<AdminQueueItem[]>>('/admin/gallery/queue')
  })
}

export function useAdminGalleryReportsQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.gallery.adminReports,
    queryFn: () => api<ApiResponse<AdminReportItem[]>>('/admin/gallery/reports')
  })
}

export function useAdminGalleryActionMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (a: { kind: 'approve' | 'reject', versionId: string, reason?: string }
      | { kind: 'moderate', listingId: string, action: 'hide' | 'restore' | 'remove', reason: string }) =>
      a.kind === 'moderate'
        ? api(`/admin/gallery/listings/${a.listingId}/moderate`, { method: 'POST', body: { action: a.action, reason: a.reason } })
        : api(`/admin/gallery/versions/${a.versionId}/${a.kind}`, { method: 'POST', body: { reason: a.reason } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['gallery'] })
    }
  })
}
