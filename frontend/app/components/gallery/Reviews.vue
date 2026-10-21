<script setup lang="ts">
import { useListingReviewsQuery, useMyReviewQuery, useWriteReviewMutation } from '~/queries/useGallery'

// Reviews of a listing — only from people who installed it and ran it
// successfully a few times (docs/MARKETPLACE_PLAN.md MK4).
const props = defineProps<{ slug: string }>()

const toast = useToast()
const { data } = useListingReviewsQuery(() => props.slug)
const { data: mineData } = useMyReviewQuery(() => props.slug)
const reviews = computed(() => data.value?.data ?? [])
const summary = computed(() => data.value?.meta.rating ?? null)
const mine = computed(() => mineData.value?.data)

const writing = ref(false)
const rating = ref(0)
const comment = ref('')
const write = useWriteReviewMutation(() => props.slug)

function startWriting() {
  rating.value = mine.value?.review?.rating ?? 0
  comment.value = mine.value?.review?.comment ?? ''
  writing.value = true
}

async function onSave() {
  try {
    await write.mutateAsync({ rating: rating.value, comment: comment.value.trim() || undefined })
    writing.value = false
    toast.add({ title: 'Thanks — your review is up', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Couldn’t save it', description: getErrorMessage(err, ''), color: 'error' })
  }
}

function formatDate(value: string) {
  return new Date(value).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}
</script>

<template>
  <section aria-labelledby="reviews">
    <div class="mb-2 flex flex-wrap items-center gap-3">
      <h2
        id="reviews"
        class="text-base font-semibold text-highlighted"
      >
        Reviews
      </h2>
      <span
        v-if="summary"
        class="text-sm text-toned"
      >★ {{ summary.average.toFixed(1) }} from {{ summary.count }} {{ summary.count === 1 ? 'person' : 'people' }} who used it</span>
      <UButton
        v-if="mine?.can_review && !writing"
        class="ml-auto"
        size="xs"
        color="neutral"
        variant="outline"
        :label="mine.review ? 'Edit your review' : 'Write a review'"
        @click="startWriting"
      />
    </div>

    <p
      v-if="mine && !mine.can_review && !mine.yours"
      class="mb-3 text-sm text-toned"
    >
      Reviews come from people who used it: install it and run it successfully {{ mine.needed }} times
      <template v-if="mine.runs">
        ({{ mine.runs }} so far)
      </template>
      to write one.
    </p>

    <div
      v-if="writing"
      class="mb-4 space-y-3 rounded-xl border border-default p-4"
    >
      <fieldset>
        <legend class="text-sm font-medium text-highlighted">
          Your rating
        </legend>
        <div class="mt-1 flex gap-1">
          <button
            v-for="star in 5"
            :key="star"
            type="button"
            class="rounded p-0.5 focus-visible:outline-2 focus-visible:outline-primary"
            :aria-label="`${star} star${star > 1 ? 's' : ''}`"
            :aria-pressed="rating === star"
            @click="rating = star"
          >
            <UIcon
              name="i-lucide-star"
              class="size-6"
              :class="star <= rating ? 'text-warning' : 'text-dimmed'"
            />
          </button>
        </div>
      </fieldset>
      <UFormField
        label="What worked, what didn’t"
        name="comment"
      >
        <UTextarea
          v-model="comment"
          :rows="3"
          :maxlength="2000"
          autoresize
          class="w-full"
        />
      </UFormField>
      <div class="flex justify-end gap-2">
        <UButton
          color="neutral"
          variant="ghost"
          @click="writing = false"
        >
          Cancel
        </UButton>
        <UButton
          :disabled="!rating"
          :loading="write.isPending.value"
          @click="onSave"
        >
          Save review
        </UButton>
      </div>
    </div>

    <ul
      v-if="reviews.length"
      class="space-y-3"
    >
      <li
        v-for="r in reviews"
        :key="r.id"
        class="rounded-xl border border-default p-3"
      >
        <p class="text-sm">
          <span
            class="text-warning"
            role="img"
            :aria-label="`${r.rating} out of 5`"
          >{{ '★'.repeat(r.rating) }}<span class="text-dimmed">{{ '★'.repeat(5 - r.rating) }}</span></span>
          <span class="ml-2 font-medium text-highlighted">{{ r.by }}</span>
          <span class="text-xs text-toned"> · {{ formatDate(r.created_at) }} · version {{ r.version }}</span>
        </p>
        <p
          v-if="r.comment"
          class="mt-1 whitespace-pre-wrap text-sm text-default"
        >
          {{ r.comment }}
        </p>
      </li>
    </ul>
    <p
      v-else
      class="text-sm text-toned"
    >
      No reviews yet.
    </p>
  </section>
</template>
