import type { DropdownMenuItem } from '@nuxt/ui'

export type BadgeColor = 'primary' | 'secondary' | 'success' | 'info' | 'warning' | 'error' | 'neutral'

export interface ChipMenuItem extends DropdownMenuItem {
  chip?: string
}
