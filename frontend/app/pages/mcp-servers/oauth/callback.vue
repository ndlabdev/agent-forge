<script setup lang="ts">
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

// Back from an MCP server's sign-in page (docs/MCP_SERVERS_PLAN.md §7.4):
// the backend checks the state (yours, unused, recent) and the issuer, then
// gets the tokens and lists the server's tools.
const route = useRoute()
const toast = useToast()
const finish = useFinishMcpOAuthMutation()
const failure = ref<string | null>(null)

const one = (v: unknown) => (Array.isArray(v) ? v[0] : v) as string | undefined

onMounted(async () => {
  const q = route.query
  const refused = one(q.error)
  const code = one(q.code)
  const state = one(q.state)
  // The code must not linger in the address bar or the history.
  await navigateTo({ path: route.path, query: {} }, { replace: true })
  if (refused) {
    failure.value = refused === 'access_denied'
      ? 'You didn\'t allow it on the sign-in page.'
      : `The sign-in page said: ${(one(q.error_description) || refused).slice(0, 200)}`
    return
  }
  if (!code || !state) {
    failure.value = 'This page is where a sign-in comes back to, and nothing came back with it.'
    return
  }
  try {
    const res = await finish.mutateAsync({ code, state, iss: one(q.iss) ?? null })
    const d = res.data
    if (d.app_key) {
      // Connected from the Apps page: its actions, to choose what agents may do.
      toast.add({ title: `Signed in to ${d.name}`, color: 'success' })
      await navigateTo(`/apps/${d.app_key}?setup=1`, { replace: true })
      return
    }
    const found = d.discover?.tools_found ?? 0
    toast.add({
      title: `Signed in to ${d.name}`,
      description: found ? `${found} tool${found === 1 ? '' : 's'} found — all start off. Turn on the ones your agents need.` : undefined,
      color: 'success'
    })
    await navigateTo(`/mcp-servers/${d.id}#tools`, { replace: true })
  } catch (err: unknown) {
    failure.value = getErrorMessage(err, 'The sign-in didn\'t work.')
  }
})
</script>

<template>
  <UDashboardPanel id="mcp-oauth-callback">
    <template #header>
      <AppNavbar title="Signing in">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </AppNavbar>
    </template>
    <template #body>
      <div class="primary-aa max-w-xl">
        <UAlert
          v-if="failure"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-x"
          title="Couldn't sign in"
          :description="failure"
          :actions="[{ label: 'MCP Servers', to: '/mcp-servers', color: 'neutral', variant: 'outline' }]"
          data-testid="mcp-oauth-failed"
        />
        <div
          v-else
          class="flex items-center gap-3 text-sm"
          role="status"
        >
          <UIcon
            name="i-lucide-loader-circle"
            class="size-5 animate-spin"
          />
          Finishing the sign-in and listing its tools…
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
