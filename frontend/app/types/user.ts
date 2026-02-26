export interface UserOut {
  id: string
  email: string
  name: string | null
  tier: string
  credits: number
  is_verified: boolean
  created_at: string
}
