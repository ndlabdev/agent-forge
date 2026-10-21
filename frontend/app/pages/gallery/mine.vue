<script setup lang="ts">
import type { MyListing } from '~/types/gallery'
import { useMyListingsQuery, useUnpublishListingMutation } from '~/queries/useGallery'

// What you publish to the Gallery and where each listing stands
// (docs/MARKETPLACE_PLAN.md MK4). A new version is published from the agent or
// prompt itself (its Publish button).
definePageMeta({ middleware: 'auth' })
useSeoMeta({ title: 'Your listings' })

const toast = useToast()
const { data, isLoading } = useMyListingsQuery()
const listings = computed(() => data.value?.data ?? [])
const unpublish = useUnpublishListingMutation()
const pending = ref<MyListing | null>(null)

const STATUS: Record<MyListing['status'], { label: string, color: 'success' | 'warning' | 'error' | 'neutral' }> = {
  published: { label: 'Public', color: 'success' },
  in_review: { label: 'Waiting for review', color: 'warning' },
  rejected: { label: 'Not approved', color: 'error' },
  hidden: { label: 'Hidden', color: 'warning' },
  removed: { label: 'Removed', color: 'neutral' }
}

async function confirmUnpublish() {
  if (!pending.value) return
  try {
    await unpublish.mutateAsync(pending.value.slug)
    toast.add({ title: 'Taken out of the Gallery', description: 'Copies people installed keep working.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t take it out', description: getErrorMessage(err, ''), color: 'error' })
  } finally {
    pending.value = null
  }
}

function sourceLink(item: MyListing): string | null {
  if (item.source_agent_id) return `/agents/${item.source_agent_id}`
  if (item.source_prompt_id) return `/prompt-library/${item.source_prompt_id}`
  return null
}
</script>

<template>
  <UDashboardPanel id="gallery-mine">
    <template #header>
      <UDashboardNavbar title="Your listings">
        <template #leading>
          <UDashboardSidebarCollapse />
          <UButton
            to="/gallery"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
            aria-label="Back to the Gallery"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa mx-auto w-full max-w-4xl space-y-4">
        <p class="text-sm text-toned">
          Publish an agent or a prompt from its own page (the <strong class="text-default">Publish</strong> button).
          Your first listings are reviewed by a person; publishing again makes a new version.
        </p>

        <div
          v-if="isLoading"
          class="space-y-2"
        >
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-20 rounded-xl"
          />
        </div>

        <UEmpty
          v-else-if="!listings.length"
          icon="i-lucide-upload"
          title="Nothing published yet"
          description="Open one of your agents and press Publish."
          :actions="[{ label: 'Your agents', to: '/agents', icon: 'i-lucide-bot' }]"
        />

        <ul
          v-else
          class="space-y-3"
        >
          <li
            v-for="item in listings"
            :key="item.slug"
            class="rounded-xl border border-default p-4"
          >
            <div class="flex flex-wrap items-center gap-2">
              <span class="font-medium text-highlighted">{{ item.name }}</span>
              <UBadge
                :color="STATUS[item.status].color"
                variant="subtle"
                size="sm"
              >
                {{ STATUS[item.status].label }}
              </UBadge>
              <span class="text-xs text-toned">{{ KIND_LABEL[item.kind] }}</span>
              <div class="ml-auto flex gap-1">
                <UButton
                  v-if="item.status === 'published'"
                  :to="`/gallery/${item.slug}`"
                  color="neutral"
                  variant="ghost"
                  size="xs"
                  label="View"
                />
                <UButton
                  v-if="sourceLink(item)"
                  :to="sourceLink(item)!"
                  color="neutral"
                  variant="ghost"
                  size="xs"
                  label="Open source"
                  :aria-label="`Open what ${item.name} was published from`"
                />
                <UButton
                  v-if="item.status !== 'removed'"
                  color="error"
                  variant="ghost"
                  size="xs"
                  label="Take out"
                  :aria-label="`Take ${item.name} out of the Gallery`"
                  @click="pending = item"
                />
              </div>
            </div>
            <p
              v-if="item.latest"
              class="mt-2 text-sm text-toned"
            >
              Version {{ item.latest.version }}:
              {{ item.latest.review_status === 'pending' ? 'waiting for review' : item.latest.review_status === 'rejected' ? 'not approved' : 'public' }}<template v-if="item.current_version && item.latest.version !== item.current_version">
                (version {{ item.current_version }} stays public meanwhile)
              </template>.
              <template v-if="item.latest.review_status === 'pending' && item.latest.flags.length">
                A person looks because it {{ item.latest.flags.join('; ') }}.
              </template>
            </p>
            <p
              v-if="item.review_note"
              class="mt-1 text-sm text-warning"
            >
              {{ item.review_note }}
            </p>
          </li>
        </ul>
      </div>

      <CommonConfirmModal
        :open="!!pending"
        :title="`Take “${pending?.name}” out of the Gallery?`"
        description="It disappears from the Gallery. People who installed it keep their copies."
        confirm-label="Take it out"
        confirm-color="error"
        :loading="unpublish.isPending.value"
        @close="pending = null"
        @confirm="confirmUnpublish"
      />
    </template>
  </UDashboardPanel>
</template>
