// ── Friendly schedule ↔ cron expression helpers ──────────────

export type FrequencyType = 'hourly' | 'daily' | 'weekly' | 'monthly'

export interface FriendlySchedule {
  frequency: FrequencyType
  minute: number        // 0–59
  hour: number          // 0–23
  daysOfWeek: number[]  // 0=Sun … 6=Sat (for weekly)
  dayOfMonth: number    // 1–31 (for monthly)
}

export const FREQUENCY_OPTIONS: { label: string, value: FrequencyType, icon: string }[] = [
  { label: 'Hourly', value: 'hourly', icon: 'i-lucide-timer' },
  { label: 'Daily', value: 'daily', icon: 'i-lucide-sun' },
  { label: 'Weekly', value: 'weekly', icon: 'i-lucide-calendar-days' },
  { label: 'Monthly', value: 'monthly', icon: 'i-lucide-calendar' }
]

export const DAY_LABELS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] as const

export const HOUR_OPTIONS = Array.from({ length: 24 }, (_, i) => ({
  label: `${String(i).padStart(2, '0')}:00`,
  value: i
}))

export const MINUTE_OPTIONS = Array.from({ length: 12 }, (_, i) => ({
  label: String(i * 5).padStart(2, '0'),
  value: i * 5
}))

export const DAY_OF_MONTH_OPTIONS = Array.from({ length: 31 }, (_, i) => ({
  label: String(i + 1),
  value: i + 1
}))

export function defaultSchedule(): FriendlySchedule {
  return {
    frequency: 'daily',
    minute: 0,
    hour: 9,
    daysOfWeek: [1], // Monday
    dayOfMonth: 1
  }
}

/** Convert friendly schedule → 5-field cron expression */
export function toCron(s: FriendlySchedule): string {
  switch (s.frequency) {
    case 'hourly':
      return `${s.minute} * * * *`
    case 'daily':
      return `${s.minute} ${s.hour} * * *`
    case 'weekly': {
      const days = s.daysOfWeek.length > 0 ? [...s.daysOfWeek].sort((a, b) => a - b).join(',') : '1'
      return `${s.minute} ${s.hour} * * ${days}`
    }
    case 'monthly':
      return `${s.minute} ${s.hour} ${s.dayOfMonth} * *`
  }
}

/** Try to parse a cron expression back into a friendly schedule. Returns null if too complex. */
export function fromCron(expr: string): FriendlySchedule | null {
  const parts = expr.trim().split(/\s+/)
  if (parts.length !== 5) return null

  const minPart = parts[0]!
  const hourPart = parts[1]!
  const domPart = parts[2]!
  const monthPart = parts[3]!
  const dowPart = parts[4]!

  // Must be specific minute (not */interval or range)
  const minute = parseSimpleNumber(minPart)
  if (minute === null || minute < 0 || minute > 59) return null

  // Month must be wildcard
  if (monthPart !== '*') return null

  // Hourly: minute X * * *
  if (hourPart === '*' && domPart === '*' && dowPart === '*') {
    return { frequency: 'hourly', minute, hour: 9, daysOfWeek: [1], dayOfMonth: 1 }
  }

  const hour = parseSimpleNumber(hourPart)
  if (hour === null || hour < 0 || hour > 23) return null

  // Daily: minute hour * * *
  if (domPart === '*' && dowPart === '*') {
    return { frequency: 'daily', minute, hour, daysOfWeek: [1], dayOfMonth: 1 }
  }

  // Weekly: minute hour * * days
  if (domPart === '*' && dowPart !== '*') {
    const days = parseDaysList(dowPart)
    if (!days) return null
    return { frequency: 'weekly', minute, hour, daysOfWeek: days, dayOfMonth: 1 }
  }

  // Monthly: minute hour dom * *
  if (domPart !== '*' && dowPart === '*') {
    const dom = parseSimpleNumber(domPart)
    if (dom === null || dom < 1 || dom > 31) return null
    return { frequency: 'monthly', minute, hour, daysOfWeek: [1], dayOfMonth: dom }
  }

  return null
}

/** Generate a human-readable label for any cron expression */
export function cronToLabel(expr: string): string {
  const s = fromCron(expr)
  if (!s) return expr // fallback to raw cron

  const time = `${String(s.hour).padStart(2, '0')}:${String(s.minute).padStart(2, '0')}`

  switch (s.frequency) {
    case 'hourly':
      return s.minute === 0
        ? 'Every hour'
        : `Every hour at minute ${s.minute}`
    case 'daily':
      return `Every day at ${time}`
    case 'weekly': {
      const dayNames = s.daysOfWeek.map(d => DAY_LABELS[d]).join(', ')
      return `Every ${dayNames} at ${time}`
    }
    case 'monthly':
      return `Monthly on day ${s.dayOfMonth} at ${time}`
  }
}

// ── Internal helpers ────────────────────────────────────────

function parseSimpleNumber(s: string): number | null {
  if (!/^\d+$/.test(s)) return null
  return Number(s)
}

function parseDaysList(s: string): number[] | null {
  const parts = s.split(',')
  const days: number[] = []
  for (const p of parts) {
    const n = parseSimpleNumber(p.trim())
    if (n === null || n < 0 || n > 6) return null
    days.push(n)
  }
  return days.length > 0 ? days : null
}
