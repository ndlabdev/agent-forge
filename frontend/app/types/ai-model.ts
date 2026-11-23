export interface AIModelOut {
  model_id: string
  display_name: string
  provider: string
  description: string | null
  input_price: number
  output_price: number
  credit_cost: number
  is_free_tier: boolean
  /** The least plan that may pick it; null: Free if is_free_tier, else Pro. */
  min_tier?: 'pro' | 'business' | null
  context_window: number
  max_output_tokens: number
  supports_tools: boolean
  supports_vision: boolean
  supports_streaming: boolean
  icon: string
  color: string
  needs_pricing: boolean
}
