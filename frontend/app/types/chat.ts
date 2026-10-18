import type { KnowledgeSource, RunAttachment, RunFeedback } from './run'

export type ChatMessageRole = 'user' | 'assistant' | 'system'

export interface ChatSession {
  id: string
  agent_id: string
  user_id: string
  agent_name?: string | null
  /** Whose chat, by name, when it isn't yours (you manage its agent: you read it, it stays theirs). */
  chat_by?: string | null
  title: string
  message_count: number
  total_tokens: number
  total_cost: number
  last_message_at: string | null
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  id: string
  session_id: string
  sequence: number
  role: ChatMessageRole
  content: string
  run_id: string | null
  attachments: RunAttachment[] | null
  tokens: number
  cost: number
  error: string | null
  sources?: KnowledgeSource[] | null
  /** The answer's rating, through its run. */
  rating?: number | null
  feedback?: RunFeedback | null
  /** A widget visitor's thumbs up (1) / down (-1) — shown, never learnt from. */
  visitor_rating?: number | null
  created_at: string
}

export interface ChatSessionDetail extends ChatSession {
  messages: ChatMessage[]
}

export interface ChatSendResponse {
  user_message: ChatMessage
  assistant_message: ChatMessage
  run_id: string
}
