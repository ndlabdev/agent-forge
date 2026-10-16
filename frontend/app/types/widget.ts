export interface WidgetConfig {
  primary_color: string
  position: 'bottom-right' | 'bottom-left'
  welcome_message: string
  placeholder_text: string
  title: string
  logo_url: string | null
  // Questions a visitor can tap to start with (at most 4).
  starters: string[]
  // The language of what the widget itself says.
  language: 'en' | 'vi'
  // Show visitors the titles of the knowledge an answer used.
  show_sources: boolean
}

export interface Widget {
  id: string
  agent_id: string
  widget_key: string
  is_active: boolean
  allowed_domains: string[]
  config: WidgetConfig
  // Action tools a visitor's run may use (on top of the read-only ones).
  visitor_tools: string[]
  // The agent's tools a visitor can't use unless allowed: what visitor_tools may name.
  action_tools: string[]
  daily_limit: number
  messages_today: number
  conversations: number
  // Seen in the last 90 days (older visitors are pruned).
  visitors: number
  total_conversations: number
  last_conversation_at: string | null
  created_at: string
  updated_at: string
}

export interface WidgetCreate {
  allowed_domains: string[]
  config: WidgetConfig
}

export interface WidgetUpdate {
  allowed_domains?: string[]
  config?: WidgetConfig
  is_active?: boolean
  visitor_tools?: string[]
  daily_limit?: number
}

// A visitor's conversation (read and deleted like any chat: /chat/sessions/{id}).
export interface WidgetConversation {
  id: string
  title: string
  message_count: number
  last_message_at: string
  created_at: string
}
