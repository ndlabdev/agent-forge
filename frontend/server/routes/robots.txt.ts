// robots.txt: the marketing pages are open to search engines; the app is not
// (its pages also say noindex). docs/LANDING_PLAN.md §5.
export default defineEventHandler((event) => {
  const siteUrl = (useRuntimeConfig(event).public.siteUrl as string).replace(/\/+$/, '')
  setHeader(event, 'content-type', 'text/plain; charset=utf-8')
  return [
    'User-agent: *',
    'Allow: /$',
    'Allow: /pricing$',
    'Allow: /terms',
    'Allow: /privacy',
    'Allow: /templates',
    'Disallow: /',
    '',
    `Sitemap: ${siteUrl}/sitemap.xml`,
    ''
  ].join('\n')
})
