// The sitemap: the public pages only (docs/LANDING_PLAN.md §5), with every
// template page (MK2). Add a page here when it goes public (and to routeRules).
import listings from '../../app/utils/gallery-official.json'

const PAGES = ['/', '/pricing', '/templates', ...(listings as { slug: string }[]).map(l => `/templates/${l.slug}`)]

export default defineEventHandler((event) => {
  const siteUrl = (useRuntimeConfig(event).public.siteUrl as string).replace(/\/+$/, '')
  setHeader(event, 'content-type', 'application/xml; charset=utf-8')
  const urls = PAGES.map(path => `  <url><loc>${siteUrl}${path}</loc></url>`).join('\n')
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`
})
