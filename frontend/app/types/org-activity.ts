export interface OrgActivity {
  id: string
  org_id: string
  actor_id: string
  actor_name: string | null
  actor_avatar: string | null
  event_type: string
  target_type: string
  target_id: string | null
  target_name: string | null
  summary: string
  metadata: Record<string, unknown> | null
  created_at: string
}

export interface OrgActivityFilters {
  eventType?: string
  targetType?: string
}
