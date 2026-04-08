export interface WidgetConfig {
  primary_color: string
  position: 'bottom-right' | 'bottom-left'
  welcome_message: string
  placeholder_text: string
  title: string
  logo_url: string | null
}

export interface Widget {
  id: string
  agent_id: string
  widget_key: string
  is_active: boolean
  allowed_domains: string[]
  config: WidgetConfig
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
}
