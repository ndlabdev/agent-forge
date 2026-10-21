<script setup lang="ts">
import type { AdminQueueItem, AdminReportItem } from '~/queries/useGallery'
import { useAdminGalleryActionMutation, useAdminGalleryQueueQuery, useAdminGalleryReportsQuery } from '~/queries/useGallery'

// The Gallery's review queue and reports (docs/MARKETPLACE_PLAN.md MK4).
// Community versions wait here for a person; what the checks found is shown
// next to exactly what would go public.
definePageMeta({ layout: 'admin', middleware: 'admin' })
useSeoMeta({ title: 'Gallery review' })

const toast = useToast()
const tab = ref<'queue' | 'reports'>('queue')
const { data: queueData, isLoading: queueLoading } = useAdminGalleryQueueQuery()
const { data: reportsData, isLoading: reportsLoading } = useAdminGalleryReportsQuery()
const queue = computed(() => queueData.value?.data ?? [])
const reports = computed(() => reportsData.value?.data ?? [])
const act = useAdminGalleryActionMutation()

// One decision at a time, with the reason the publisher (or installers) will read.
type Pending
  = | { kind: 'reject', item: AdminQueueItem }
    | { kind: 'moderate', item: AdminReportItem, action: 'hide' | 'restore' | 'remove' }
const pending = ref<Pending | null>(null)
const reason = ref('')

function snapshotText(item: AdminQueueItem): string {
  const s = item.snapshot as Record<string, unknown>
  if (typeof s.content === 'string') return s.content
  if (typeof s.system_prompt === 'string') return s.system_prompt
  const steps = (s.step_agents ?? {}) as Record<string, { name?: string, system_prompt?: string }>
  return Object.values(steps).map(a => `## ${a.name}\n${a.system_prompt ?? ''}`).join('\n\n')
}

async function approve(item: AdminQueueItem) {
  try {
    await act.mutateAsync({ kind: 'approve', versionId: item.version_id })
    toast.add({ title: `${item.listing.name} is public`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t approve it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

async function decide() {
  const p = pending.value
  if (!p || !reason.value.trim()) return
  try {
    if (p.kind === 'reject') {
      await act.mutateAsync({ kind: 'reject', versionId: p.item.version_id, reason: reason.value.trim() })
    } else {
      await act.mutateAsync({ kind: 'moderate', listingId: p.item.listing.id, action: p.action, reason: reason.value.trim() })
    }
    toast.add({ title: 'Done', color: 'success' })
    pending.value = null
    reason.value = ''
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t do it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

function formatDate(value: string) {
  return new Date(value).toLocaleString()
}
</script>

<template>
  <UDashboardPanel id="admin-gallery">
    <template #header>
      <UDashboardNavbar title="Gallery review">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-4">
        <UTabs
          v-model="tab"
          :items="[{ label: `Waiting (${queue.length})`, value: 'queue' }, { label: `Reports (${reports.length})`, value: 'reports' }]"
          :content="false"
          :ui="{ trigger: 'data-[state=inactive]:text-toned' }"
        />

        <template v-if="tab === 'queue'">
          <USkeleton
            v-if="queueLoading"
            class="h-40 rounded-xl"
          />
          <UEmpty
            v-else-if="!queue.length"
            icon="i-lucide-check-check"
            title="Nothing waiting"
          />
          <article
            v-for="item in queue"
            :key="item.version_id"
            class="space-y-3 rounded-xl border border-default p-4"
          >
            <header class="flex flex-wrap items-center gap-2">
              <h2 class="font-semibold text-highlighted">
                {{ item.listing.name }} · version {{ item.version }}
              </h2>
              <UBadge
                variant="subtle"
                color="neutral"
              >
                {{ item.listing.kind }} · {{ item.listing.category }}
              </UBadge>
              <span class="text-xs text-toned">by {{ item.publisher_email ?? 'unknown' }}<template v-if="item.listing.owner_org_id"> (for an organization)</template> · {{ formatDate(item.submitted_at) }}</span>
            </header>
            <p class="text-sm text-default">
              {{ item.listing.summary }}
            </p>
            <UAlert
              v-if="item.flags.length"
              color="warning"
              variant="subtle"
              title="What the checks found"
            >
              <template #description>
                <ul class="list-disc pl-4">
                  <li
                    v-for="(f, i) in item.flags"
                    :key="i"
                  >
                    It {{ f }}
                  </li>
                </ul>
              </template>
            </UAlert>
            <pre
              class="max-h-72 overflow-auto whitespace-pre-wrap rounded-lg border border-default bg-elevated/50 p-3 text-xs"
              tabindex="0"
              aria-label="What would go public"
            >{{ snapshotText(item) }}</pre>
            <p
              v-if="item.requirements.note"
              class="text-xs text-toned"
            >
              {{ item.requirements.note }}
            </p>
            <div class="flex justify-end gap-2">
              <UButton
                color="error"
                variant="outline"
                label="Reject"
                @click="pending = { kind: 'reject', item }; reason = ''"
              />
              <UButton
                icon="i-lucide-check"
                label="Approve"
                :loading="act.isPending.value"
                @click="approve(item)"
              />
            </div>
          </article>
        </template>

        <template v-else>
          <USkeleton
            v-if="reportsLoading"
            class="h-40 rounded-xl"
          />
          <UEmpty
            v-else-if="!reports.length"
            icon="i-lucide-flag"
            title="No open reports"
          />
          <article
            v-for="item in reports"
            :key="item.listing.id"
            class="space-y-2 rounded-xl border border-default p-4"
          >
            <header class="flex flex-wrap items-center gap-2">
              <h2 class="font-semibold text-highlighted">
                {{ item.listing.name }}
              </h2>
              <UBadge
                :color="item.listing.status === 'hidden' ? 'warning' : 'neutral'"
                variant="subtle"
              >
                {{ item.listing.status }}
              </UBadge>
              <span class="text-xs text-toned">{{ item.open_reports }} open report{{ item.open_reports === 1 ? '' : 's' }}: {{ item.reasons.join(', ') }}</span>
            </header>
            <ul class="space-y-1 text-sm text-toned">
              <li
                v-for="(r, i) in item.reports"
                :key="i"
              >
                <strong class="text-default">{{ r.reason }}</strong><template v-if="r.detail">
                  — {{ r.detail }}
                </template>
              </li>
            </ul>
            <div class="flex flex-wrap justify-end gap-2">
              <UButton
                :to="`/gallery/${item.listing.slug}`"
                color="neutral"
                variant="ghost"
                label="Open"
              />
              <UButton
                v-if="item.listing.status === 'hidden'"
                color="neutral"
                variant="outline"
                label="Restore"
                @click="pending = { kind: 'moderate', item, action: 'restore' }; reason = ''"
              />
              <UButton
                v-else
                color="warning"
                variant="outline"
                label="Hide"
                @click="pending = { kind: 'moderate', item, action: 'hide' }; reason = ''"
              />
              <UButton
                color="error"
                label="Remove"
                @click="pending = { kind: 'moderate', item, action: 'remove' }; reason = ''"
              />
            </div>
          </article>
        </template>
      </div>

      <UModal
        :open="!!pending"
        :ui="{ content: 'primary-aa' }"
        :title="pending?.kind === 'reject' ? 'Reject — tell the publisher why' : `${pending?.kind === 'moderate' ? pending.action : ''} — say why`"
        description="They read this. For a removal, people who installed it are warned too."
        @update:open="(v) => { if (!v) pending = null }"
      >
        <template #body>
          <UTextarea
            v-model="reason"
            :rows="3"
            :maxlength="1000"
            class="w-full"
            aria-label="Reason"
          />
        </template>
        <template #footer>
          <div class="flex w-full justify-end gap-2">
            <UButton
              color="neutral"
              variant="ghost"
              label="Cancel"
              @click="pending = null"
            />
            <UButton
              color="error"
              :disabled="reason.trim().length < 3"
              :loading="act.isPending.value"
              label="Confirm"
              @click="decide"
            />
          </div>
        </template>
      </UModal>
    </template>
  </UDashboardPanel>
</template>
