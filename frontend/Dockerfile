# Multi-stage frontend production build.
# See PRODUCTION_AUDIT CRIT-DEPLOY-1.

# ── Build stage ───────────────────────────────────────────────
FROM oven/bun:1-alpine AS builder

WORKDIR /app

# Install deps first for layer caching
COPY package.json bun.lock ./
RUN bun install --frozen-lockfile

# Build Nuxt
COPY . .
# The public pages (landing, /pricing, legal, sitemap) are prerendered here, so
# their canonical links, link-preview images and analytics id are fixed now —
# pass the production values as build args (docker-compose.prod.yml).
ARG NUXT_PUBLIC_SITE_URL=http://localhost:3000
ARG NUXT_PUBLIC_GA_ID=
ENV NODE_ENV=production \
    NUXT_PUBLIC_SITE_URL=$NUXT_PUBLIC_SITE_URL \
    NUXT_PUBLIC_GA_ID=$NUXT_PUBLIC_GA_ID
RUN bun run build

# ── Runtime stage ─────────────────────────────────────────────
FROM node:20-alpine AS runtime

WORKDIR /app

# Copy only the build output (Nitro server bundle includes all needed deps)
COPY --from=builder /app/.output ./.output

# Non-root user for runtime
RUN addgroup -S app && adduser -S -G app app
USER app

ENV NODE_ENV=production \
    NUXT_HOST=0.0.0.0 \
    NUXT_PORT=3000

EXPOSE 3000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
  CMD node -e "require('http').get('http://localhost:3000/', r => process.exit(r.statusCode === 200 ? 0 : 1)).on('error', () => process.exit(1))"

CMD ["node", ".output/server/index.mjs"]
