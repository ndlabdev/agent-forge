import type { ApiResponse } from '~/types/api'
import type { KBDocumentOut } from '~/types/knowledge-base'
import { queryKeys } from '~/queries/keys'
import { checkFile, limitMessage, retryAfter, WAIT_AT_MOST } from '~/utils/kb'

export interface KbQueueItem {
  key: number
  file: File
  /** waiting → sending → sent (then the document's own status) | failed */
  state: 'waiting' | 'sending' | 'sent' | 'failed'
  error?: string
  docId?: string
}

const AT_ONCE = 2
const RETRIES = 3

/**
 * Files on their way into a knowledge base (docs/KNOWLEDGE_BASES_UI_PLAN.md
 * §3.4): checked before they are sent, two at a time; a 429 waits as long as
 * the server says and tries again. Leaving while files are being sent asks
 * first. The documents list shows what happens to them after.
 */
export function useKbUploadQueue() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  const items = ref<KbQueueItem[]>([])
  let next = 0
  let kbId: string | null = null

  const sending = computed(() => items.value.some(i => i.state === 'waiting' || i.state === 'sending'))

  function add(files: Iterable<File>) {
    for (const file of files) {
      const error = checkFile(file) ?? undefined
      items.value.push({ key: next++, file, state: error ? 'failed' : 'waiting', error })
    }
    if (kbId) pump()
  }

  function remove(key: number) {
    items.value = items.value.filter(i => i.key !== key || i.state === 'sending')
  }

  function clearFinished() {
    items.value = items.value.filter(i => i.state === 'waiting' || i.state === 'sending')
  }

  const item = (key: number) => items.value.find(i => i.key === key)

  async function send(key: number, attempt = 0): Promise<void> {
    const it = item(key)
    if (!it || !kbId) return
    it.state = 'sending'
    const form = new FormData()
    form.append('file', it.file)
    try {
      const res = await api<ApiResponse<KBDocumentOut>>(`/knowledge-bases/${kbId}/documents`, { method: 'POST', body: form })
      Object.assign(it, { state: 'sent', docId: res.data.id, error: undefined })
      queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.documents(kbId) })
    } catch (err: unknown) {
      const e = err as { status?: number, statusCode?: number, response?: { headers?: Headers } }
      if ((e.status ?? e.statusCode) === 429) {
        const wait = retryAfter(e.response?.headers?.get('retry-after'))
        if (wait <= WAIT_AT_MOST && attempt < RETRIES) {
          it.error = 'Waiting — too many uploads at once'
          await new Promise(r => setTimeout(r, wait * 1000))
          return send(key, attempt + 1)
        }
        Object.assign(it, { state: 'failed', error: limitMessage(err, 'Upload') })
        return
      }
      Object.assign(it, { state: 'failed', error: getErrorMessage(err, 'It couldn\'t be uploaded') })
    }
  }

  let running: Promise<void> | null = null
  function pump(): Promise<void> {
    if (!items.value.some(i => i.state === 'waiting')) return running ?? Promise.resolve()
    running ??= (async () => {
      const lanes = Array.from({ length: AT_ONCE }, async () => {
        for (let it = items.value.find(i => i.state === 'waiting'); it; it = items.value.find(i => i.state === 'waiting')) {
          await send(it.key)
        }
      })
      await Promise.all(lanes)
      running = null
      // Added just as the lanes ran out
      if (items.value.some(i => i.state === 'waiting')) return pump()
      if (kbId) {
        queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.detail(kbId) })
        queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases.all })
      }
    })()
    return running
  }

  /** Send what is waiting to this KB; resolves when all of it was sent or failed. */
  function start(id: string): Promise<void> {
    kbId = id
    return pump()
  }

  // Leaving while files are being sent would drop them.
  const warn = (e: BeforeUnloadEvent) => {
    if (sending.value) e.preventDefault()
  }
  onMounted(() => window.addEventListener('beforeunload', warn))
  onBeforeUnmount(() => window.removeEventListener('beforeunload', warn))
  onBeforeRouteLeave(() => !sending.value || window.confirm('Files are still being uploaded. Leave and stop them?'))

  return { items, sending, add, remove, clearFinished, start }
}
