export const queryKeys = {
  user: {
    me: ['user', 'me'] as const
  },
  agents: {
    all: ['agents'] as const,
    filtered: (filters: object) => ['agents', filters] as const,
    detail: (id: string) => ['agents', id] as const
  },
  runs: {
    all: ['runs'] as const,
    filtered: (filters: object) => ['runs', filters] as const,
    byAgent: (agentId: string) => ['runs', 'agent', agentId] as const,
    detail: (id: string) => ['runs', id] as const
  },
  credits: {
    balance: ['credits', 'balance'] as const
  },
  apiKeys: {
    all: ['api-keys'] as const
  },
  analytics: {
    overview: (period: number) => ['analytics', 'overview', period] as const
  },
  memories: {
    byAgent: (agentId: string, page: number) => ['memories', agentId, page] as const
  },
  schedules: {
    all: ['schedules'] as const,
    byAgent: (agentId: string, page?: number) => ['schedules', agentId, ...(page !== undefined ? [page] : [])] as const
  },
  billing: {
    transactions: (page: number) => ['billing', 'transactions', page] as const
  }
}
