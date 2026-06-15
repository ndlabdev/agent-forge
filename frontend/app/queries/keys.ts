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
  sandbox: {
    remaining: (agentId: string) => ['sandbox', 'remaining', agentId] as const
  },
  credits: {
    balance: ['credits', 'balance'] as const
  },
  apiKeys: {
    all: ['api-keys'] as const
  },
  secrets: {
    all: ['secrets'] as const
  },
  widgets: {
    byAgent: (agentId: string) => ['widgets', agentId] as const
  },
  approvals: {
    list: ['approvals'] as const,
    count: ['approvals', 'count'] as const
  },
  batchRuns: {
    byAgent: (agentId: string) => ['batch-runs', 'agent', agentId] as const,
    detail: (batchId: string) => ['batch-runs', batchId] as const,
    export: (batchId: string) => ['batch-runs', batchId, 'export'] as const
  },
  analytics: {
    overview: (key: string) => ['analytics', 'overview', key] as const,
    errorTrend: (key: string) => ['analytics', 'error-trends', key] as const,
    costTrend: (key: string) => ['analytics', 'cost-trends', key] as const,
    modelComparison: (key: string) => ['analytics', 'model-comparison', key] as const,
    agent: (agentId: string, key: string) => ['analytics', 'agent', agentId, key] as const,
    scheduledVsManual: (key: string) => ['analytics', 'scheduled-vs-manual', key] as const
  },
  memories: {
    byAgent: (agentId: string, page?: number) => page !== undefined
      ? ['memories', agentId, page] as const
      : ['memories', agentId] as const
  },
  schedules: {
    all: ['schedules'] as const,
    byAgent: (agentId: string, page?: number) => ['schedules', agentId, ...(page !== undefined ? [page] : [])] as const
  },
  billing: {
    transactions: (page: number) => ['billing', 'transactions', page] as const,
    subscription: ['billing', 'subscription'] as const
  },
  notifications: {
    all: ['notifications'] as const,
    list: (unreadOnly: boolean) => ['notifications', { unreadOnly }] as const,
    unread: ['notifications', 'unread'] as const,
    settings: (agentId: string) => ['notifications', 'settings', agentId] as const
  },
  templates: {
    all: ['templates'] as const
  },
  agentVersions: {
    byAgent: (agentId: string) => ['agent-versions', agentId] as const,
    diff: (agentId: string, version: number) => ['agent-versions', agentId, version, 'diff'] as const
  },
  webhooks: {
    byAgent: (agentId: string) => ['webhooks', agentId] as const,
    deliveries: (agentId: string) => ['webhooks', agentId, 'deliveries'] as const
  },
  marketplace: {
    all: ['marketplace'] as const,
    filtered: (filters: object) => ['marketplace', filters] as const,
    detail: (id: string) => ['marketplace', id] as const
  },
  reviews: {
    all: ['reviews'] as const,
    byAgent: (agentId: string) => ['reviews', agentId] as const,
    summary: (agentId: string) => ['reviews', agentId, 'summary'] as const,
    mine: (agentId: string) => ['reviews', agentId, 'mine'] as const
  },
  org: {
    mine: ['org', 'mine'] as const,
    current: ['org', 'current'] as const,
    members: ['org', 'members'] as const,
    roles: ['org', 'roles'] as const,
    invitations: ['org', 'invitations'] as const,
    assignments: (agentId: string) => ['org', 'assignments', agentId] as const,
    subscription: ['org', 'subscription'] as const
  },
  auditLogs: {
    all: ['audit-logs'] as const,
    list: (action?: string) => ['audit-logs', { action: action ?? null }] as const
  },
  tools: {
    active: ['tools', 'active'] as const
  },
  customTools: {
    all: ['custom-tools'] as const,
    filtered: (filters: object) => ['custom-tools', filters] as const,
    detail: (id: string) => ['custom-tools', id] as const
  },
  aiModels: {
    active: ['ai-models', 'active'] as const
  },
  admin: {
    overview: ['admin', 'overview'] as const,
    growth: (days: number) => ['admin', 'growth', days] as const,
    users: (filters: object) => ['admin', 'users', filters] as const,
    userDetail: (id: string) => ['admin', 'users', id] as const,
    agents: (filters: object) => ['admin', 'agents', filters] as const,
    agentDetail: (id: string) => ['admin', 'agents', id] as const,
    runs: (filters: object) => ['admin', 'runs', filters] as const,
    runDetail: (id: string) => ['admin', 'runs', id] as const,
    orgs: (filters: object) => ['admin', 'orgs', filters] as const,
    orgDetail: (id: string) => ['admin', 'orgs', id] as const,
    tools: (filters: object) => ['admin', 'tools', filters] as const,
    toolDetail: (id: string) => ['admin', 'tools', id] as const,
    transactions: (filters: object) => ['admin', 'transactions', filters] as const,
    userEvents: (filters: object) => ['admin', 'user-events', filters] as const,
    adminActions: (filters: object) => ['admin', 'admin-actions', filters] as const,
    aiModels: (filters: object) => ['admin', 'ai-models', filters] as const,
    aiModelDetail: (id: string) => ['admin', 'ai-models', id] as const,
    workflows: (filters: object) => ['admin', 'workflows', filters] as const,
    workflowDetail: (id: string) => ['admin', 'workflows', id] as const,
    knowledgeBases: (filters: object) => ['admin', 'knowledge-bases', filters] as const,
    kbDetail: (id: string) => ['admin', 'knowledge-bases', id] as const,
    reviews: (filters: object) => ['admin', 'reviews', filters] as const,
    reviewDetail: (id: string) => ['admin', 'reviews', id] as const,
    customTools: (filters: object) => ['admin', 'custom-tools', filters] as const,
    customToolDetail: (id: string) => ['admin', 'custom-tools', id] as const,
    mcpServers: (filters: object) => ['admin', 'mcp-servers', filters] as const,
    mcpServerDetail: (id: string) => ['admin', 'mcp-servers', id] as const,
    schedules: (filters: object) => ['admin', 'schedules', filters] as const,
    scheduleDetail: (id: string) => ['admin', 'schedules', id] as const,
    webhooks: (filters: object) => ['admin', 'webhooks', filters] as const,
    webhookDetail: (id: string) => ['admin', 'webhooks', id] as const,
    abTests: (filters: object) => ['admin', 'ab-tests', filters] as const,
    abTestDetail: (id: string) => ['admin', 'ab-tests', id] as const,
    fineTuneJobs: (filters: object) => ['admin', 'fine-tuning', filters] as const,
    fineTuneJobDetail: (id: string) => ['admin', 'fine-tuning', id] as const,
    alertRules: (filters: object) => ['admin', 'alert-rules', filters] as const,
    alertRuleDetail: (id: string) => ['admin', 'alert-rules', id] as const,
    platformKeys: (filters: object) => ['admin', 'platform-keys', filters] as const,
    platformKeyDetail: (id: string) => ['admin', 'platform-keys', id] as const,
    chatSessions: (filters: object) => ['admin', 'chat-sessions', filters] as const,
    chatSessionDetail: (id: string) => ['admin', 'chat-sessions', id] as const
  },
  knowledgeBases: {
    all: ['knowledge-bases'] as const,
    filtered: (filters: object) => ['knowledge-bases', filters] as const,
    detail: (id: string) => ['knowledge-bases', id] as const,
    documents: (kbId: string) => ['knowledge-bases', kbId, 'documents'] as const,
    byAgent: (agentId: string) => ['knowledge-bases', 'agent', agentId] as const
  },
  usageAlerts: {
    settings: ['usage-alerts'] as const
  },
  platformKeys: {
    all: ['platform-keys'] as const,
    stats: (keyId: string) => ['platform-keys', keyId, 'stats'] as const,
    webhooks: (keyId: string) => ['platform-keys', keyId, 'webhooks'] as const
  },
  orgActivities: {
    all: ['org-activities'] as const,
    filtered: (filters: object) => ['org-activities', filters] as const
  },
  workflows: {
    all: ['workflows'] as const,
    filtered: (filters: object) => ['workflows', filters] as const,
    detail: (id: string) => ['workflows', id] as const,
    runs: (workflowId: string) => ['workflows', workflowId, 'runs'] as const,
    runDetail: (id: string) => ['workflow-runs', id] as const
  },
  mcpServers: {
    all: ['mcp-servers'] as const,
    filtered: (filters: object) => ['mcp-servers', filters] as const,
    detail: (id: string) => ['mcp-servers', id] as const
  },
  fineTune: {
    datasets: (agentId: string) => ['fine-tune', 'datasets', agentId] as const,
    datasetDetail: (agentId: string, datasetId: string) => ['fine-tune', 'datasets', agentId, datasetId] as const,
    datasetRuns: (agentId: string, datasetId: string) => ['fine-tune', 'datasets', agentId, datasetId, 'runs'] as const,
    ratedRuns: (agentId: string) => ['fine-tune', 'rated-runs', agentId] as const,
    jobs: (agentId: string) => ['fine-tune', 'jobs', agentId] as const,
    jobDetail: (agentId: string, jobId: string) => ['fine-tune', 'jobs', agentId, jobId] as const
  },
  abTests: {
    all: (agentId: string) => ['ab-tests', agentId] as const,
    detail: (agentId: string, testId: string) => ['ab-tests', agentId, testId] as const,
    runs: (agentId: string, testId: string) => ['ab-tests', agentId, testId, 'runs'] as const
  },
  alerts: {
    all: ['alerts'] as const,
    rules: ['alerts', 'rules'] as const,
    detail: (id: string) => ['alerts', 'rules', id] as const,
    events: ['alerts', 'events'] as const,
    stats: ['alerts', 'stats'] as const
  },
  chat: {
    all: ['chat'] as const,
    sessions: (agentId: string) => ['chat', 'sessions', agentId] as const,
    session: (sessionId: string) => ['chat', 'session', sessionId] as const,
    messages: (sessionId: string) => ['chat', 'messages', sessionId] as const
  },
  prompts: {
    all: ['prompts'] as const,
    filtered: (filters: object) => ['prompts', filters] as const,
    detail: (id: string) => ['prompts', id] as const,
    versions: (id: string) => ['prompts', id, 'versions'] as const
  },
  promptMarketplace: {
    list: (filters: object) => ['prompt-marketplace', filters] as const,
    detail: (slug: string) => ['prompt-marketplace', slug] as const
  }
}
