export const queryKeys = {
  user: {
    me: ['user', 'me'] as const,
    summary: ['user', 'settings-summary'] as const,
    sessions: ['user', 'sessions'] as const
  },
  agents: {
    all: ['agents'] as const,
    filtered: (filters: object) => ['agents', filters] as const,
    detail: (id: string) => ['agents', id] as const,
    deleted: ['agents', 'deleted'] as const,
    overview: (id: string) => ['agents', id, 'overview'] as const,
    riskProfile: (id: string) => ['agents', id, 'risk-profile'] as const,
    quality: (id: string) => ['agents', id, 'quality'] as const,
    teamMap: ['agents', 'team-map'] as const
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
  secrets: {
    all: ['secrets'] as const
  },
  traceExports: {
    all: ['trace-exports'] as const
  },
  widgets: {
    byAgent: (agentId: string) => ['widgets', agentId] as const,
    conversations: (agentId: string) => ['widgets', agentId, 'conversations'] as const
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
    report: (key: string) => ['analytics', 'report', key] as const,
    agent: (agentId: string, key: string) => ['analytics', 'agent', agentId, key] as const
  },
  examples: {
    byAgent: (agentId: string) => ['examples', agentId] as const,
    suggestions: (agentId: string) => ['examples', agentId, 'suggestions'] as const
  },
  memories: {
    byAgent: (agentId: string) => ['memories', agentId] as const
  },
  schedules: {
    all: ['schedules'] as const,
    byAgent: (agentId: string) => ['schedules', agentId] as const
  },
  billing: {
    all: ['billing'] as const,
    summary: ['billing', 'summary'] as const,
    activity: ['billing', 'activity'] as const,
    checkout: (sessionId: string) => ['billing', 'checkout', sessionId] as const
  },
  notifications: {
    all: ['notifications'] as const,
    list: (filters: object) => ['notifications', 'list', filters] as const,
    unread: ['notifications', 'unread'] as const,
    // Not under 'notifications' alone: a new notification refetches lists and
    // counts, not the catalogue.
    kinds: ['notification-kinds'] as const,
    settings: (agentId: string) => ['notifications', 'settings', agentId] as const
  },
  agentVersions: {
    byAgent: (agentId: string) => ['agent-versions', agentId] as const,
    diff: (agentId: string, version: number) => ['agent-versions', agentId, version, 'diff'] as const
  },
  webhooks: {
    byAgent: (agentId: string) => ['webhooks', agentId] as const,
    deliveries: (agentId: string) => ['webhooks', agentId, 'deliveries'] as const
  },
  gallery: {
    all: ['gallery'] as const,
    list: (filters: object) => ['gallery', 'list', filters] as const,
    detail: (slug: string) => ['gallery', 'detail', slug] as const,
    check: (slug: string, orgAgent: boolean) => ['gallery', 'check', slug, orgAgent] as const,
    updates: (agentId: string) => ['gallery', 'updates', agentId] as const,
    diff: (installId: string) => ['gallery', 'diff', installId] as const,
    mine: ['gallery', 'mine'] as const,
    reviews: (slug: string) => ['gallery', 'reviews', slug] as const,
    myReview: (slug: string) => ['gallery', 'my-review', slug] as const,
    adminQueue: ['gallery', 'admin', 'queue'] as const,
    adminReports: ['gallery', 'admin', 'reports'] as const
  },
  org: {
    mine: ['org', 'mine'] as const,
    current: ['org', 'current'] as const,
    members: ['org', 'members'] as const,
    roles: ['org', 'roles'] as const,
    invitations: ['org', 'invitations'] as const,
    myInvitations: ['invitations', 'mine'] as const,
    invitationByLink: (token: string) => ['invitations', 'link', token] as const,
    assignments: (agentId: string) => ['org', 'assignments', agentId] as const,
    deletePreview: ['org', 'delete-preview'] as const,
    usage: (days: number) => ['org', 'usage', days] as const,
    guardrails: (orgId: string) => ['org', 'guardrails', orgId] as const
  },
  auditLogs: {
    all: ['audit-logs'] as const,
    list: (filters: object) => ['audit-logs', filters] as const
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
    knowledgeBases: (filters: object) => ['admin', 'knowledge-bases', filters] as const,
    kbDetail: (id: string) => ['admin', 'knowledge-bases', id] as const,
    customTools: (filters: object) => ['admin', 'custom-tools', filters] as const,
    customToolDetail: (id: string) => ['admin', 'custom-tools', id] as const,
    mcpServers: (filters: object) => ['admin', 'mcp-servers', filters] as const,
    mcpServerDetail: (id: string) => ['admin', 'mcp-servers', id] as const,
    schedules: (filters: object) => ['admin', 'schedules', filters] as const,
    scheduleDetail: (id: string) => ['admin', 'schedules', id] as const,
    webhooks: (filters: object) => ['admin', 'webhooks', filters] as const,
    webhookDetail: (id: string) => ['admin', 'webhooks', id] as const,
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
    agents: (kbId: string) => ['knowledge-bases', kbId, 'agents'] as const,
    byAgent: (agentId: string) => ['knowledge-bases', 'agent', agentId] as const
  },
  usageAlerts: {
    settings: ['usage-alerts'] as const
  },
  platformKeys: {
    all: ['platform-keys'] as const,
    stats: (keyId: string) => ['platform-keys', keyId, 'stats'] as const
  },
  developer: {
    spec: ['developer', 'spec'] as const
  },
  activity: {
    all: ['activity'] as const,
    filtered: (filter: object) => ['activity', 'page', filter] as const,
    recent: (limit: number) => ['activity', 'recent', limit] as const
  },
  apps: {
    all: ['apps'] as const
  },
  mcpServers: {
    all: ['mcp-servers'] as const,
    filtered: (filters: object) => ['mcp-servers', filters] as const,
    detail: (id: string) => ['mcp-servers', id] as const
  },
  dashboard: {
    all: ['dashboard'] as const,
    summary: (period: number) => ['dashboard', 'summary', period] as const
  },
  alerts: {
    all: ['alerts'] as const,
    rules: ['alerts', 'rules'] as const,
    detail: (id: string) => ['alerts', 'rules', id] as const,
    // Under rules, so what refreshes those refreshes this too.
    agentRules: (agentId: string) => ['alerts', 'rules', 'agent', agentId] as const,
    summary: ['alerts', 'summary'] as const,
    incidents: (filters: object) => ['alerts', 'incidents', filters] as const,
    incident: (id: string) => ['alerts', 'incident', id] as const,
    preview: (spec: object) => ['alerts', 'preview', spec] as const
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
  }
}
