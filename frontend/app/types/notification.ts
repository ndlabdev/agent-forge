export type NotificationGroup = 'needs' | 'runs' | 'updates' | 'account'
export type NotificationTone = 'error' | 'warning' | 'success' | 'info' | 'neutral'

/** One item of the list: a notification, or repeats of it put together (the
 * same kind, about the same agent or with the same title, the same day). */
export interface NotificationOut {
  id: string
  event: string
  group: NotificationGroup
  label: string
  icon: string
  tone: NotificationTone
  title: string
  body: string
  agent_id: string | null
  run_id: string | null
  /** Where it leads in the app (null: nowhere in particular). */
  link: string | null
  is_read: boolean
  created_at: string
  count: number
  unread: number
  /** The ids it puts together (up to 100), to mark them read. */
  ids: string[]
  first_at: string
  day: string
}

export interface NotificationFilters {
  group?: NotificationGroup
  kind?: string
  agent_id?: string
  q?: string
  unread_only?: boolean
}

export interface NotificationListResponse {
  status: string
  data: NotificationOut[]
  meta: {
    next_cursor: string | null
    total: number
    unread: number
    groups: Record<NotificationGroup, { total: number, unread: number }>
  }
}

export interface UnreadCountResponse {
  status: string
  data: { count: number, needs: number }
}

export interface NotificationKind {
  event: string
  group: NotificationGroup
  label: string
  icon: string
  tone: NotificationTone
}

export interface NotificationKinds {
  groups: { id: NotificationGroup, label: string }[]
  kinds: NotificationKind[]
  /** Kinds turned off in the app. */
  muted: string[]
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
