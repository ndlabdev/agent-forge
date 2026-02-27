export const queryKeys = {
  user: {
    me: ['user', 'me'] as const
  },
  agents: {
    all: ['agents'] as const,
    detail: (id: string) => ['agents', id] as const
  },
  runs: {
    all: ['runs'] as const,
    filtered: (status?: string, agentId?: string) => ['runs', { status, agentId }] as const,
    byAgent: (agentId: string) => ['runs', 'agent', agentId] as const,
    detail: (id: string) => ['runs', id] as const
  },
  credits: {
    balance: ['credits', 'balance'] as const
  }
}
