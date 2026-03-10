export interface AuditLog {
  id: string
  action: string
  ip_address: string | null
  user_agent: string | null
  details: string | null
  created_at: string
}
