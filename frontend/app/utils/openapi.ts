/**
 * The Developers reference (docs/DEVELOPERS_PLAN.md): read from the API's own
 * spec (GET /developer/openapi.json — every route an API key may call, with
 * its scopes), so the page can't drift from what the API does.
 */

// An OpenAPI document is JSON of any shape; it is read defensively below.
/* eslint-disable @typescript-eslint/no-explicit-any */
type Schema = Record<string, any>
type Spec = { paths: Record<string, Record<string, any>>, components?: { schemas?: Record<string, Schema> } }

export interface ApiParam { name: string, in: 'path' | 'query' | 'header', required: boolean, type: string, description?: string }
export interface ApiField { name: string, type: string, required: boolean, description?: string, rules?: string }
export interface ApiOp {
  slug: string
  method: string
  /** Under /api/v1. */
  path: string
  title: string
  description?: string
  scopes: string[]
  /** 'key': X-API-Key; 'trigger-url': the URL's own token. */
  auth: 'key' | 'trigger-url'
  tag: string
  params: ApiParam[]
  body?: { type: 'json' | 'form', fields: ApiField[], example: unknown }
  responses: { code: string, description: string, example?: unknown }[]
}
export interface ApiGroup { tag: string, label: string, ops: ApiOp[] }

export type GuideId = 'quickstart' | 'keys' | 'ci' | 'webhooks' | 'mcp'
export const GUIDES: { id: GuideId, label: string, icon: string }[] = [
  { id: 'quickstart', label: 'Run an agent from your code', icon: 'i-lucide-rocket' },
  { id: 'keys', label: 'Keys, scopes and errors', icon: 'i-lucide-key-round' },
  { id: 'ci', label: 'Test an agent in CI', icon: 'i-lucide-flask-conical' },
  { id: 'webhooks', label: 'Webhooks', icon: 'i-lucide-webhook' },
  { id: 'mcp', label: 'MCP & A2A', icon: 'i-lucide-plug' }
]

const PREFIX = '/api/v1'

/** The reference's groups, in the order people need them. */
const GROUPS: [string, string][] = [
  ['runs', 'Runs'],
  ['agents', 'Agents'],
  ['chat', 'Chat'],
  ['knowledge-bases', 'Knowledge bases'],
  ['schedules', 'Schedules'],
  ['webhooks', 'Webhooks'],
  ['batch-runs', 'Batch runs'],
  ['approvals', 'Approvals'],
  ['eval-harness', 'Evals'],
  ['memories', 'Memory'],
  ['auto-optimize', 'Auto-Optimize'],
  ['artifacts', 'Artifacts'],
  ['analytics', 'Usage'],
  ['billing', 'Usage'],
  ['gallery', 'Gallery']
]

function resolve(spec: Spec, s: Schema | undefined): Schema {
  let schema = s ?? {}
  for (let i = 0; i < 10 && schema.$ref; i++) {
    schema = spec.components?.schemas?.[String(schema.$ref).split('/').pop()!] ?? {}
  }
  return schema
}

/** "string", "integer", "list of string", "RunCreate"… — and whether null is allowed. */
function typeOf(spec: Spec, s: Schema | undefined): { type: string, nullable: boolean } {
  const schema = s ?? {}
  const options = (schema.anyOf ?? schema.oneOf) as Schema[] | undefined
  if (options) {
    const real = options.filter(o => o.type !== 'null')
    const t = real.map(o => typeOf(spec, o).type).join(' | ') || 'any'
    return { type: t, nullable: real.length < options.length }
  }
  if (schema.$ref) return { type: String(schema.$ref).split('/').pop()!, nullable: false }
  if (schema.enum) return { type: (schema.enum as unknown[]).map(v => JSON.stringify(v)).join(' | '), nullable: false }
  if (schema.const !== undefined) return { type: JSON.stringify(schema.const), nullable: false }
  if (schema.type === 'array') return { type: `list of ${typeOf(spec, schema.items).type}`, nullable: false }
  return { type: String(schema.type ?? 'any'), nullable: false }
}

function rulesOf(s: Schema): string | undefined {
  const r: string[] = []
  if (s.minLength !== undefined && s.maxLength !== undefined) r.push(`${s.minLength}–${s.maxLength} characters`)
  else if (s.maxLength !== undefined) r.push(`at most ${s.maxLength} characters`)
  if (s.minimum !== undefined && s.maximum !== undefined) r.push(`${s.minimum}–${s.maximum}`)
  else if (s.maximum !== undefined) r.push(`at most ${s.maximum}`)
  else if (s.minimum !== undefined) r.push(`at least ${s.minimum}`)
  if (s.maxItems !== undefined) r.push(`at most ${s.maxItems} items`)
  if (s.default !== undefined && s.default !== null) r.push(`default ${JSON.stringify(s.default)}`)
  return r.length ? r.join(' · ') : undefined
}

/** Realistic sample words for the fields people fill most. */
const SAMPLES: Record<string, unknown> = {
  task: 'Draft a reply to: my order arrived damaged',
  message: 'What is your refund policy?',
  content: 'What is your refund policy?',
  query: 'How do I export my notes?',
  name: 'Support Reply Drafter',
  description: 'Drafts replies to customer emails',
  cron_expression: '0 9 * * *',
  timezone: 'UTC',
  decision: 'approved',
  system_prompt: 'You draft short, kind replies to customer emails.',
  agent_name: 'Support Reply Drafter',
  result: 'Hi Sam, I\'m sorry your order arrived damaged. A replacement ships today.'
}
const SAMPLE_ID = '0b7e5c1e-6f0a-4c43-9a51-2d0c8f3e7a12'

export function example(spec: Spec, s: Schema | undefined, name = '', depth = 0): unknown {
  const schema = resolve(spec, s)
  if (depth > 4) return undefined
  if (schema.example !== undefined) return schema.example
  if (Array.isArray(schema.examples) && schema.examples.length) return schema.examples[0]
  if (name in SAMPLES) return SAMPLES[name]
  const options = (schema.anyOf ?? schema.oneOf) as Schema[] | undefined
  if (options) return example(spec, options.find(o => o.type !== 'null') ?? options[0], name, depth)
  if (schema.default !== undefined && schema.default !== null) return schema.default
  if (schema.enum) return schema.enum[0]
  if (schema.const !== undefined) return schema.const
  switch (schema.type) {
    case 'object': {
      const out: Record<string, unknown> = {}
      for (const [k, v] of Object.entries((schema.properties ?? {}) as Record<string, Schema>)) {
        const value = example(spec, v, k, depth + 1)
        if (value !== undefined) out[k] = value
      }
      return out
    }
    case 'array': {
      // Items of no stated type (a list of dicts): an empty list, not [null].
      const item = example(spec, schema.items, name, depth + 1)
      return item === undefined || item === null ? [] : [item]
    }
    case 'integer': return /id$/.test(name) ? 1 : 0
    case 'number': return 0
    case 'boolean': return false
    case 'string':
      if (schema.format === 'date-time') return '2026-10-26T09:00:00Z'
      if (name.endsWith('_id') || name === 'id') return SAMPLE_ID
      return 'string'
    default: return null
  }
}

function fieldsOf(spec: Spec, s: Schema | undefined): ApiField[] {
  const schema = resolve(spec, s)
  const required = new Set<string>(schema.required ?? [])
  return Object.entries((schema.properties ?? {}) as Record<string, Schema>).map(([name, prop]) => {
    const t = typeOf(spec, prop)
    const inner = resolve(spec, (prop.anyOf ?? []).find((o: Schema) => o.type !== 'null') ?? prop)
    return {
      name,
      type: t.type,
      required: required.has(name),
      description: prop.description ?? inner.description,
      rules: rulesOf({ ...inner, ...prop })
    }
  })
}

export function slugOf(method: string, path: string): string {
  return `${method.toLowerCase()}${path.replace(/[{}]/g, '').replace(/[^a-z0-9]+/gi, '-')}`.replace(/-+$/, '')
}

/** The spec as the page shows it: groups of operations. */
export function readSpec(spec: Spec): ApiGroup[] {
  const groups = new Map<string, ApiGroup>()
  for (const [tag, label] of GROUPS) if (!groups.has(label)) groups.set(label, { tag, label, ops: [] })
  for (const [fullPath, methods] of Object.entries(spec.paths ?? {})) {
    for (const [method, op] of Object.entries(methods)) {
      const path = fullPath.startsWith(PREFIX) ? fullPath.slice(PREFIX.length) : fullPath
      const tag = (op.tags?.[0] as string) ?? 'other'
      const label = GROUPS.find(([t]) => t === tag)?.[1] ?? tag
      if (!groups.has(label)) groups.set(label, { tag, label, ops: [] })
      const content = op.requestBody?.content ?? {}
      const json = content['application/json']?.schema
      const form = content['multipart/form-data']?.schema
      const bodySchema = json ?? form
      const responses = Object.entries(op.responses ?? {})
        .filter(([code]) => code !== '422')
        .map(([code, r]: [string, any]) => ({
          code,
          description: r.description ?? '',
          example: r.content?.['application/json']?.schema ? example(spec, r.content['application/json'].schema) : undefined
        }))
      groups.get(label)!.ops.push({
        slug: slugOf(method, path),
        method: method.toUpperCase(),
        path,
        title: op.summary ?? `${method.toUpperCase()} ${path}`,
        description: op.description,
        scopes: op['x-scopes'] ?? [],
        auth: op['x-auth'] === 'trigger-url' ? 'trigger-url' : 'key',
        tag,
        params: ((op.parameters ?? []) as any[]).map(p => ({
          name: p.name,
          in: p.in,
          required: !!p.required,
          type: typeOf(spec, p.schema).type,
          description: p.description ?? p.schema?.description
        })),
        body: bodySchema
          ? { type: json ? 'json' : 'form', fields: fieldsOf(spec, bodySchema), example: json ? example(spec, json) : undefined }
          : undefined,
        responses
      })
    }
  }
  const order = (m: string) => ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].indexOf(m)
  for (const g of groups.values()) g.ops.sort((a, b) => a.path.localeCompare(b.path) || order(a.method) - order(b.method))
  return [...groups.values()].filter(g => g.ops.length)
}

// ── Code ─────────────────────────────────────────────────────

export type Lang = 'curl' | 'python' | 'javascript'
export const KEY_VAR = 'HEEDPILOT_API_KEY'

function fill(path: string, values: Record<string, string>): string {
  return path.replace(/\{(\w+)\}/g, (_, name: string) => values[name] ?? `{${name}}`)
}

function query(op: ApiOp): string {
  const wait = op.params.find(p => p.in === 'query' && p.name === 'wait')
  return wait ? '?wait=60' : ''
}

/** Ready-to-paste code for *op*, with *values* (an agent's id…) filled in. */
export function codeFor(op: ApiOp, lang: Lang, base: string, values: Record<string, string> = {}): string {
  const url = `${base}${fill(op.path, values)}${query(op)}`
  const json = op.body?.type === 'json' && op.body.example !== undefined ? JSON.stringify(op.body.example, null, 2) : null
  const keyed = op.auth === 'key'
  if (lang === 'curl') {
    const lines = [`curl -X ${op.method} "${url}"`]
    if (keyed) lines.push(`  -H "X-API-Key: $${KEY_VAR}"`)
    if (json) lines.push('  -H "Content-Type: application/json"', `  -d '${JSON.stringify(op.body!.example)}'`)
    if (op.body?.type === 'form') {
      for (const f of op.body.fields) lines.push(f.type.includes('binary') || /file/.test(f.name) ? `  -F "${f.name}=@report.pdf"` : `  -F "${f.name}=…"`)
    }
    return lines.join(' \\\n')
  }
  if (lang === 'python') {
    const out = ['import os, requests', '']
    const args = [`"${url}"`]
    if (keyed) args.push(`headers={"X-API-Key": os.environ["${KEY_VAR}"]}`)
    if (json) args.push(`json=${json.replace(/\btrue\b/g, 'True').replace(/\bfalse\b/g, 'False').replace(/\bnull\b/g, 'None')}`)
    if (op.body?.type === 'form') args.push('files={"files": open("report.pdf", "rb")}', 'data={"task": "Summarize this file"}')
    out.push(`r = requests.${op.method.toLowerCase()}(\n    ${args.join(',\n    ')},\n)`, 'r.raise_for_status()', 'print(r.json()["data"])')
    return out.join('\n')
  }
  const headers: string[] = []
  if (keyed) headers.push(`'X-API-Key': process.env.${KEY_VAR}`)
  if (json) headers.push(`'Content-Type': 'application/json'`)
  const init = [`method: '${op.method}'`]
  if (headers.length) init.push(`headers: { ${headers.join(', ')} }`)
  if (json) init.push(`body: JSON.stringify(${json})`)
  return [
    `const res = await fetch('${url}', {`,
    `  ${init.join(',\n  ')}`,
    '})',
    'if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)',
    'const { data } = await res.json()'
  ].join('\n')
}
