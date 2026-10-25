export interface NotificationOut {
  id: string
  agent_id: string | null
  run_id: string | null
  event: string
  title: string
  body: string
  is_read: boolean
  created_at: string
}

export interface NotificationListResponse {
  status: string
  data: NotificationOut[]
  meta: { next_cursor: string | null, total: number, unread: number }
}

export interface UnreadCountResponse {
  status: string
  data: { count: number }
}

export interface NotificationSettingOut {
  id: string
  agent_id: string
  on_success: boolean
  on_failure: boolean
  on_timeout: boolean
  channel_in_app: boolean
  channel_email: boolean
  channel_push: boolean
  created_at: string
  updated_at: string
}

/** Only the fields sent change. */
export interface NotificationSettingUpdate {
  on_success?: boolean
  on_failure?: boolean
  on_timeout?: boolean
  channel_in_app?: boolean
  channel_email?: boolean
  channel_push?: boolean
}

export interface NotificationSettingResponse {
  status: string
  data: NotificationSettingOut
}
