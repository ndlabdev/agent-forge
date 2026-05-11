import { useUserQuery } from '~/queries/useUser'
import { TIER_IMAGE_LIMITS, type UserTier } from '~/utils/constants'

const TIERS = Object.keys(TIER_IMAGE_LIMITS) as UserTier[]

function normalizeTier(raw: string | undefined | null): UserTier {
  return (raw && (TIERS as string[]).includes(raw)) ? (raw as UserTier) : 'free'
}

/**
 * Reactive current-user tier. Defaults to 'free' when the user query is loading
 * or returns an unknown value, so downstream code can always assume a valid tier.
 */
export function useUserTier() {
  const { data } = useUserQuery()
  const tier = computed<UserTier>(() => normalizeTier(data.value?.data?.tier))
  return { tier }
}
