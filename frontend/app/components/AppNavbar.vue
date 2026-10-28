<script setup lang="ts">
/** Every page's top bar: the page's own title and actions, then what is the
 * same on every page — the space shown and the bell. Takes UDashboardNavbar's
 * props and slots. */
defineOptions({ inheritAttrs: false })
const slots = useSlots()
const passed = computed(() => Object.keys(slots).filter(name => name !== 'right'))
</script>

<template>
  <UDashboardNavbar v-bind="$attrs">
    <template
      v-for="name in passed"
      :key="name"
      #[name]="scope"
    >
      <slot
        :name="name"
        v-bind="scope ?? {}"
      />
    </template>
    <template #right="scope">
      <slot
        name="right"
        v-bind="scope ?? {}"
      />
      <div
        class="flex items-center gap-1.5"
        :class="slots.right ? 'ps-1.5 border-s border-default' : ''"
        data-testid="app-header-global"
      >
        <SpaceSwitch />
        <NotificationBell />
      </div>
    </template>
  </UDashboardNavbar>
</template>
