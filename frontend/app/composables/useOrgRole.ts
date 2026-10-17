import { useCurrentOrgQuery } from '~/queries/useOrg'

/** Who manages an organization's shared resources (secrets, tools, MCP servers). */
const MANAGERS = new Set(['owner', 'admin'])

/**
 * The organization you have selected and your role in it, from the server
 * (GET /orgs/current) — the same rule it enforces (backend core/org_scope).
 */
export function useOrgRole() {
  const { data } = useCurrentOrgQuery()
  const org = computed(() => data.value?.data ?? null)
  const role = computed(() => org.value?.role ?? null)
  const isManager = computed(() => !!role.value && MANAGERS.has(role.value))
  return { org, role, isManager }
}
