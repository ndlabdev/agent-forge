export const ACTIVITY_EVENT_ICONS: Record<string, string> = {
  'run.started': 'i-lucide-play',
  'run.completed': 'i-lucide-circle-check',
  'run.failed': 'i-lucide-circle-x',
  'run.timeout': 'i-lucide-clock',
  'agent.created': 'i-lucide-plus-circle',
  'agent.updated': 'i-lucide-pencil',
  'agent.deleted': 'i-lucide-trash-2',
  'member.joined': 'i-lucide-user-plus',
  'member.removed': 'i-lucide-user-minus',
  'member.invited': 'i-lucide-mail-plus',
  // Workflows are gone (they became agents with steps); these keep old entries readable.
  'workflow.created': 'i-lucide-git-branch',
  'workflow.updated': 'i-lucide-git-branch',
  'workflow.deleted': 'i-lucide-trash-2',
  'custom_tool.created': 'i-lucide-wrench',
  'custom_tool.updated': 'i-lucide-wrench',
  'custom_tool.deleted': 'i-lucide-trash-2',
  'knowledge_base.created': 'i-lucide-database',
  'knowledge_base.updated': 'i-lucide-database'
}

export const ACTIVITY_EVENT_ICON_CLASSES: Record<string, string> = {
  'run.started': 'text-blue-500 dark:text-blue-400 bg-blue-100 dark:bg-blue-900/30',
  'run.completed': 'text-emerald-500 dark:text-emerald-400 bg-emerald-100 dark:bg-emerald-900/30',
  'run.failed': 'text-red-500 dark:text-red-400 bg-red-100 dark:bg-red-900/30',
  'run.timeout': 'text-amber-500 dark:text-amber-400 bg-amber-100 dark:bg-amber-900/30',
  'agent.created': 'text-primary-500 dark:text-primary-400 bg-primary-100 dark:bg-primary-900/30',
  'agent.updated': 'text-primary-500 dark:text-primary-400 bg-primary-100 dark:bg-primary-900/30',
  'agent.deleted': 'text-red-500 dark:text-red-400 bg-red-100 dark:bg-red-900/30',
  'member.joined': 'text-emerald-500 dark:text-emerald-400 bg-emerald-100 dark:bg-emerald-900/30',
  'member.removed': 'text-amber-500 dark:text-amber-400 bg-amber-100 dark:bg-amber-900/30',
  'member.invited': 'text-indigo-500 dark:text-indigo-400 bg-indigo-100 dark:bg-indigo-900/30',
  'workflow.created': 'text-violet-500 dark:text-violet-400 bg-violet-100 dark:bg-violet-900/30',
  'workflow.updated': 'text-violet-500 dark:text-violet-400 bg-violet-100 dark:bg-violet-900/30',
  'workflow.deleted': 'text-red-500 dark:text-red-400 bg-red-100 dark:bg-red-900/30',
  'custom_tool.created': 'text-orange-500 dark:text-orange-400 bg-orange-100 dark:bg-orange-900/30',
  'custom_tool.updated': 'text-orange-500 dark:text-orange-400 bg-orange-100 dark:bg-orange-900/30',
  'custom_tool.deleted': 'text-red-500 dark:text-red-400 bg-red-100 dark:bg-red-900/30',
  'knowledge_base.created': 'text-teal-500 dark:text-teal-400 bg-teal-100 dark:bg-teal-900/30',
  'knowledge_base.updated': 'text-teal-500 dark:text-teal-400 bg-teal-100 dark:bg-teal-900/30'
}

export const ACTIVITY_TARGET_TYPE_LABELS: Record<string, string> = {
  run: 'Runs',
  agent: 'Agents',
  member: 'Members',
  custom_tool: 'Tools',
  knowledge_base: 'Knowledge Bases'
}

const DEFAULT_ICON = 'i-lucide-activity'
const DEFAULT_CLASS = 'text-muted bg-muted/50'

export function getActivityIcon(eventType: string): string {
  return ACTIVITY_EVENT_ICONS[eventType] ?? DEFAULT_ICON
}

export function getActivityIconClass(eventType: string): string {
  return ACTIVITY_EVENT_ICON_CLASSES[eventType] ?? DEFAULT_CLASS
}

export function getActivityBadgeColor(eventType: string): 'success' | 'error' | 'warning' | 'primary' | 'info' | 'neutral' {
  if (eventType.includes('completed') || eventType.includes('joined')) return 'success'
  if (eventType.includes('failed') || eventType.includes('deleted') || eventType.includes('removed')) return 'error'
  if (eventType.includes('timeout')) return 'warning'
  if (eventType.includes('started')) return 'info'
  if (eventType.includes('created')) return 'primary'
  return 'neutral'
}

export function getActivityEventLabel(eventType: string): string {
  const parts = eventType.split('.')
  return parts[1] || parts[0] || eventType
}
