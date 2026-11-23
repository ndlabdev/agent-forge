/**
 * The run team views (docs/features/multi-agent.md §5): the tree of a run with
 * sub-agents, shaped for the diagram (A) and the timeline (B).
 */
import type { InjectionKey } from 'vue'
import type { RunSharedNote, RunTree, RunTreeNode, RunTreeParallelGroup } from '~/types/run'

export interface TeamFlowContext {
  runId: string
  childrenOf: (id: string) => RunTreeNode[]
  notesOf: (runId: string) => RunSharedNote[]
  group: (id: string) => RunTreeParallelGroup | null
  /** Seconds after the tree started (null: unknown). */
  at: (iso: string | null | undefined) => number | null
}

export const TEAM_FLOW: InjectionKey<TeamFlowContext> = Symbol('team-flow')

const startOf = (n: RunTreeNode) => n.started_at ?? n.created_at ?? ''

export function shapeTree(tree: RunTree, runId: string) {
  const ids = new Set(tree.nodes.map(n => n.id))
  const byParent = new Map<string | null, RunTreeNode[]>()
  for (const n of tree.nodes) {
    const parent = n.parent_run_id && ids.has(n.parent_run_id) ? n.parent_run_id : null
    byParent.set(parent, [...(byParent.get(parent) ?? []), n])
  }
  for (const list of byParent.values()) list.sort((a, b) => startOf(a).localeCompare(startOf(b)))
  const root = byParent.get(null)?.[0] ?? null
  const t0 = root?.started_at ? Date.parse(root.started_at) : null
  const notes = new Map<string, RunSharedNote[]>()
  for (const note of tree.shared_notes ?? []) {
    const writer = note.written_by_run_id && ids.has(note.written_by_run_id) ? note.written_by_run_id : root?.id
    if (writer) notes.set(writer, [...(notes.get(writer) ?? []), note])
  }
  const groups = new Map((tree.parallel_groups ?? []).map(g => [g.id, g]))
  const ctx: TeamFlowContext = {
    runId,
    childrenOf: id => byParent.get(id) ?? [],
    notesOf: id => notes.get(id) ?? [],
    group: id => groups.get(id) ?? null,
    at: iso => (t0 != null && iso ? Math.max(0, (Date.parse(iso) - t0) / 1000) : null)
  }
  return { root, ctx }
}

/** Every run in the tree, each under its parent (depth-first). */
export function inOrder(root: RunTreeNode | null, ctx: TeamFlowContext): { node: RunTreeNode, depth: number }[] {
  const out: { node: RunTreeNode, depth: number }[] = []
  const walk = (n: RunTreeNode, depth: number) => {
    out.push({ node: n, depth })
    for (const kid of ctx.childrenOf(n.id)) walk(kid, depth + 1)
  }
  if (root) walk(root, 0)
  return out
}

/** About five round ticks for an axis 0 → max seconds. */
export function ticks(max: number): number[] {
  if (max <= 0) return [0]
  const raw = max / 5
  const pow = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map(m => m * pow).find(s => s >= raw) ?? pow * 10
  const out: number[] = []
  for (let t = 0; t <= max + 1e-9; t += step) out.push(Number(t.toFixed(6)))
  return out
}
