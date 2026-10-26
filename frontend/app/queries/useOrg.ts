import type { AgentShareLevel, OrgRole, RolesData } from '~/types/role'
import type { ApiResponse, MessageResponse } from '~/types/api'
import type { OrgOut, OrgMemberOut, OrgInvitationOut, OrgWithRoleOut, AgentAssignmentsResponse, InvitationSent, InvitationForYou, DeletePreview, OrgUsage } from '~/types/org'
import type { CheckoutResponse, SubscriptionResponse, PortalResponse } from '~/types/billing'
import { queryKeys } from '~/queries/keys'

// ── Queries ─────────────────────────────────────────────────

export function useMyOrgsQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.org.mine,
    queryFn: () => api<ApiResponse<OrgWithRoleOut[]>>('/orgs/mine')
  })
}

export function useCurrentOrgQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.org.current,
    queryFn: () => api<ApiResponse<OrgOut>>('/orgs/current'),
    staleTime: 5 * 60_000,
    retry: false
  })
}

export function useOrgMembersQuery(enabled?: Ref<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.org.members,
    queryFn: () => api<ApiResponse<OrgMemberOut[]>>('/orgs/members'),
    enabled
  })
}

export function useOrgInvitationsQuery(enabled?: Ref<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.org.invitations,
    queryFn: () => api<ApiResponse<OrgInvitationOut[]>>('/orgs/invitations'),
    enabled
  })
}

export function useAgentAssignmentsQuery(agentId: Ref<string>, enabled?: Ref<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.org.assignments(agentId.value)),
    queryFn: () => api<AgentAssignmentsResponse>(`/orgs/agents/${agentId.value}/assignments`),
    enabled
  })
}

// ── Mutations ───────────────────────────────────────────────

/**
 * Helper: reset all org-related queries after switching/creating/leaving.
 * Uses resetQueries for org.current (may be in error state with retry:false)
 * so it always refetches instead of staying stuck on a cached 404.
 */
function resetOrgQueries(queryClient: ReturnType<typeof useQueryClient>) {
  queryClient.resetQueries({ queryKey: queryKeys.org.current })
  queryClient.invalidateQueries({ queryKey: queryKeys.org.mine })
  queryClient.invalidateQueries({ queryKey: queryKeys.org.members })
  queryClient.invalidateQueries({ queryKey: queryKeys.org.invitations })
  queryClient.invalidateQueries({ queryKey: queryKeys.org.myInvitations })
  queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
  queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
  queryClient.invalidateQueries({ queryKey: queryKeys.dashboard.all })
}

export function useCreateOrgMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: { name: string, slug: string }) =>
      api<ApiResponse<OrgOut>>('/orgs', { method: 'POST', body: data }),
    onSuccess: () => resetOrgQueries(queryClient)
  })
}

export function useSwitchOrgMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (orgId: string) =>
      api<MessageResponse>(`/orgs/${orgId}/switch`, { method: 'POST' }),
    onSuccess: () => resetOrgQueries(queryClient)
  })
}

export function useDeselectOrgMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () =>
      api<MessageResponse>('/orgs/deselect', { method: 'POST' }),
    onSuccess: () => resetOrgQueries(queryClient)
  })
}

export function useInviteMemberMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: { email: string, role: OrgRole }) =>
      api<ApiResponse<InvitationSent>>('/orgs/invitations', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.org.invitations })
    }
  })
}

/** A new link for a pending invitation (the old one stops working). */
export function useResendInvitationMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (invitationId: string) =>
      api<ApiResponse<InvitationSent>>(`/orgs/invitations/${invitationId}/resend`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.org.invitations })
    }
  })
}

export function useRevokeInvitationMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (invitationId: string) =>
      api<undefined>(`/orgs/invitations/${invitationId}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.org.invitations })
    }
  })
}

/** Invitations to your (verified) email address — whichever organization you are in. */
export function useMyInvitationsQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.org.myInvitations,
    queryFn: () => api<ApiResponse<InvitationForYou[]>>('/orgs/invitations/mine')
  })
}

/** What an invitation link is for. */
export function useInvitationByLinkQuery(token: Ref<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.org.invitationByLink(token.value)),
    queryFn: () => api<ApiResponse<InvitationForYou>>(`/orgs/invitations/by-link/${token.value}`),
    retry: false
  })
}

export function useAcceptMyInvitationMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (invitationId: string) =>
      api<MessageResponse>(`/orgs/invitations/mine/${invitationId}/accept`, { method: 'POST' }),
    onSuccess: () => resetOrgQueries(queryClient)
  })
}

export function useDeclineMyInvitationMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (invitationId: string) =>
      api<undefined>(`/orgs/invitations/mine/${invitationId}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.org.myInvitations })
    }
  })
}

export function useAcceptInvitationMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (token: string) =>
      api<MessageResponse>(`/orgs/invitations/${token}/accept`, { method: 'POST' }),
    onSuccess: () => resetOrgQueries(queryClient)
  })
}

export function useRemoveMemberMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (userId: string) =>
      api<undefined>(`/orgs/members/${userId}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.org.members })
    }
  })
}

export function useLeaveOrgMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () =>
      api<MessageResponse>('/orgs/leave', { method: 'POST' }),
    onSuccess: () => resetOrgQueries(queryClient)
  })
}

/** Hand the organization over to one of its admins (you stay, as an admin). */
export function useTransferOwnershipMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: { userId: string, confirmation: string, password: string | null }) =>
      api<MessageResponse>('/orgs/transfer', {
        method: 'POST',
        body: { user_id: data.userId, confirmation: data.confirmation, password: data.password }
      }),
    onSuccess: () => resetOrgQueries(queryClient)
  })
}

/** What the organization's credits went on, over the last *days*. */
export function useOrgUsageQuery(days: Ref<number>, enabled: Ref<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.org.usage(days.value)),
    queryFn: () => api<ApiResponse<OrgUsage>>('/orgs/usage', { query: { days: days.value } }),
    enabled
  })
}

/** What deleting the organization ends — read by its owner first. */
export function useDeletePreviewQuery(enabled: Ref<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.org.deletePreview,
    queryFn: () => api<ApiResponse<DeletePreview>>('/orgs/delete-preview'),
    enabled,
    staleTime: 0
  })
}

export function useDeleteOrgMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: { confirmation: string, password: string | null }) =>
      api<undefined>('/orgs', { method: 'DELETE', body: data }),
    onSuccess: () => resetOrgQueries(queryClient)
  })
}

export function useAssignAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: { agentId: string, userId: string, level: AgentShareLevel }) =>
      api<MessageResponse>(`/orgs/agents/${data.agentId}/assign`, {
        method: 'POST',
        body: { user_id: data.userId, level: data.level }
      }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.org.assignments(variables.agentId) })
    }
  })
}

export function useUnassignAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: { agentId: string, userId: string }) =>
      api<undefined>(`/orgs/agents/${data.agentId}/assign/${data.userId}`, { method: 'DELETE' }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.org.assignments(variables.agentId) })
    }
  })
}

// ── Org Billing ─────────────────────────────────────────────

export function useOrgCheckoutMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (pack: string) =>
      api<CheckoutResponse>('/billing/org/checkout', {
        method: 'POST',
        body: { pack }
      })
  })
}

export function useOrgSubscribeMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (plan: 'pro' | 'business') =>
      api<CheckoutResponse>('/billing/org/subscribe', {
        method: 'POST',
        body: { plan }
      })
  })
}

export function useOrgPortalMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: () =>
      api<PortalResponse>('/billing/org/portal', {
        method: 'POST'
      })
  })
}

export function useOrgSubscriptionQuery(enabled?: Ref<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.org.subscription,
    queryFn: () => api<SubscriptionResponse>('/billing/org/subscription'),
    enabled
  })
}

/** The roles table the server enforces (backend core/permissions), to show as it is. */
export function useOrgRolesQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: ['org', 'roles'] as const,
    queryFn: () => api<ApiResponse<RolesData>>('/orgs/roles'),
    staleTime: 60 * 60_000
  })
}
