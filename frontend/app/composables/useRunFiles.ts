import type { RunAttachment } from '~/types/run'

/**
 * Authenticated access to a run's files (uploads and tool output such as
 * generated images). GET /files/{run_id}/{id}_{filename} needs the bearer
 * token, so an <img src> can't point at it directly: files are fetched as
 * blobs and shown through object URLs, revoked when the component unmounts.
 */
export function useRunFiles() {
  const config = useRuntimeConfig()
  const { ensureToken } = useApi()
  const objectUrls: string[] = []

  async function fetchBlob(runId: string, att: RunAttachment): Promise<Blob> {
    const token = await ensureToken()
    const url = `${config.public.apiBase}/files/${runId}/${att.id}_${att.filename}`
    const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } })
    if (!res.ok) throw new Error(res.status === 404 ? 'File no longer available' : `Download failed (${res.status})`)
    return res.blob()
  }

  async function objectUrl(runId: string, att: RunAttachment): Promise<string> {
    const url = URL.createObjectURL(await fetchBlob(runId, att))
    objectUrls.push(url)
    return url
  }

  async function download(runId: string, att: RunAttachment): Promise<void> {
    const url = URL.createObjectURL(await fetchBlob(runId, att))
    const a = document.createElement('a')
    a.href = url
    a.download = att.filename
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  onBeforeUnmount(() => objectUrls.forEach(url => URL.revokeObjectURL(url)))

  return { objectUrl, download }
}

export function isImageAttachment(att: RunAttachment): boolean {
  return att.content_type.startsWith('image/')
}
