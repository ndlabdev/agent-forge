<script setup lang="ts">
const props = withDefaults(defineProps<{
  modelValue?: number
  readonly?: boolean
  size?: 'xs' | 'sm' | 'md' | 'lg'
}>(), {
  modelValue: 0,
  readonly: false,
  size: 'sm'
})

const emit = defineEmits<{ 'update:modelValue': [value: number] }>()

const hoverRating = ref(0)

const sizeClass = computed(() => ({
  xs: 'w-3.5 h-3.5',
  sm: 'w-4.5 h-4.5',
  md: 'w-5.5 h-5.5',
  lg: 'w-7 h-7'
})[props.size])

const gapClass = computed(() => ({
  xs: 'gap-0.5',
  sm: 'gap-0.5',
  md: 'gap-1',
  lg: 'gap-1'
})[props.size])

const activeRating = computed(() =>
  props.readonly ? props.modelValue : (hoverRating.value || props.modelValue)
)

function onStarClick(star: number) {
  if (!props.readonly) {
    emit('update:modelValue', star)
  }
}

function getStarIcon(star: number) {
  const active = activeRating.value
  if (star <= Math.floor(active)) return 'i-lucide-star'
  if (star - 0.5 <= active) return 'i-lucide-star-half'
  return 'i-lucide-star'
}

function getStarClass(star: number) {
  const active = activeRating.value
  if (star <= Math.floor(active) || (star - 0.5 <= active && star > Math.floor(active))) {
    return 'text-yellow-400'
  }
  return 'text-gray-200 dark:text-gray-700'
}
</script>

<template>
  <div
    class="inline-flex items-center"
    :class="[gapClass, { 'cursor-pointer': !readonly }]"
    :role="readonly ? 'img' : undefined"
    :aria-label="readonly ? `Rated ${modelValue} out of 5` : undefined"
    @mouseleave="hoverRating = 0"
  >
    <template v-if="readonly">
      <UIcon
        v-for="star in 5"
        :key="star"
        :name="getStarIcon(star)"
        :class="[sizeClass, getStarClass(star)]"
      />
    </template>
    <template v-else>
      <button
        v-for="star in 5"
        :key="star"
        type="button"
        class="inline-flex rounded focus-visible:outline-2 focus-visible:outline-primary"
        :aria-label="`${star} star${star > 1 ? 's' : ''}`"
        :aria-pressed="modelValue === star"
        @mouseenter="hoverRating = star"
        @focus="hoverRating = star"
        @blur="hoverRating = 0"
        @click="onStarClick(star)"
      >
        <UIcon
          :name="getStarIcon(star)"
          :class="[sizeClass, getStarClass(star), 'transition-all duration-150 hover:scale-110']"
        />
      </button>
    </template>
  </div>
</template>
