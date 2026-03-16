export interface ReviewOut {
  id: string
  agent_id: string
  user_id: string
  reviewer_name: string
  rating: number
  comment: string | null
  is_edited: boolean
  created_at: string
  updated_at: string
}

export interface ReviewCreate {
  rating: number
  comment?: string | null
}

export interface ReviewUpdate {
  rating?: number
  comment?: string | null
}

export interface ReviewSummary {
  avg_rating: number
  review_count: number
  distribution: Record<string, number>
}
