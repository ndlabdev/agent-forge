import type { QueryClient } from '@tanstack/vue-query'

// The app's QueryClient for code that runs outside a component's setup()
// (e.g. a WebSocket opened after the user sends a message), where
// useQueryClient() throws. Set by plugins/query-client-ref.client.ts.
let client: QueryClient | null = null

export function setAppQueryClient(c: QueryClient): void {
  client = c
}

export function appQueryClient(): QueryClient | null {
  return client
}
