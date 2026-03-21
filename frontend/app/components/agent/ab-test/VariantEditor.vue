<script setup lang="ts">
import type { VariantFormItem } from '~/types/ab-test'

const variants = defineModel<VariantFormItem[]>('variants', { required: true })

defineProps<{
  modelOptions: { value: string, label: string }[]
}>()

const emit = defineEmits<{
  add: []
  remove: [index: number]
}>()
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-3">
      <div class="flex items-center gap-2">
        <UIcon
          name="i-lucide-git-branch"
          class="size-4 text-muted"
        />
        <label class="text-sm font-medium">Variants</label>
        <span class="text-xs text-muted tabular-nums">({{ variants.length }}/{{ AB_TEST_MAX_VARIANTS }})</span>
      </div>
      <UButton
        v-if="variants.length < AB_TEST_MAX_VARIANTS"
        icon="i-lucide-plus"
        size="xs"
        variant="soft"
        @click="emit('add')"
      >
        Add
      </UButton>
    </div>

    <div class="space-y-3">
      <div
        v-for="(variant, i) in variants"
        :key="variant._key"
        class="rounded-xl border border-default p-4 space-y-3 transition-colors"
        :class="AB_TEST_VARIANT_COLOR_MAP[getVariantColor(i)]?.border"
      >
        <!-- Variant header -->
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <span
              class="inline-flex items-center justify-center size-6 rounded-md text-[11px] font-bold"
              :class="[
                AB_TEST_VARIANT_COLOR_MAP[getVariantColor(i)]?.bg,
                AB_TEST_VARIANT_COLOR_MAP[getVariantColor(i)]?.text
              ]"
            >{{ String.fromCharCode(65 + i) }}</span>
            <UFormField
              :name="`variants.${i}.name`"
              class="flex-1"
            >
              <UInput
                v-model="variant.name"
                placeholder="Variant name"
                size="sm"
              />
            </UFormField>
          </div>
          <UButton
            v-if="variants.length > AB_TEST_MIN_VARIANTS"
            icon="i-lucide-x"
            size="xs"
            color="neutral"
            variant="ghost"
            class="ml-2"
            @click="emit('remove', i)"
          />
        </div>

        <UFormField
          :name="`variants.${i}.system_prompt`"
          label="System Prompt Override"
        >
          <UTextarea
            v-model="variant.system_prompt"
            placeholder="Leave empty to use agent's default prompt"
            :rows="3"
            class="w-full"
          />
        </UFormField>

        <UFormField
          :name="`variants.${i}.model`"
          label="Model Override"
        >
          <USelect
            v-model="variant.model"
            :items="modelOptions"
            value-key="value"
            label-key="label"
            placeholder="Use agent's default model"
            size="sm"
            class="w-full"
          />
        </UFormField>
      </div>
    </div>
  </div>
</template>
