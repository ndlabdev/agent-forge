<script setup lang="ts">
import { useUserQuery } from '~/queries/useUser'
import type { OrgRole } from '~/types/role'
import {
  useCurrentOrgQuery,
  useMyOrgsQuery,
  useOrgMembersQuery,
  useOrgInvitationsQuery,
  useRemoveMemberMutation
} from '~/queries/useOrg'
import { useChangeRoleMutation } from '~/queries/useRoles'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

const toast = useToast()
const { data: userData } = useUserQuery()
const { data: orgData, isLoading: orgLoading } = useCurrentOrgQuery()
const { data: myOrgsData, isLoading: myOrgsLoading } = useMyOrgsQuery()

const org = computed(() => orgData.value?.data)
const hasActiveOrg = computed(() => !!org.value)
const myOrgs = computed(() => myOrgsData.value?.data ?? [])
const hasAnyOrg = computed(() => myOrgs.value.length > 0)
const currentUserId = computed(() => userData.value?.data?.id ?? '')
const isOwner = computed(() => org.value?.owner_id === currentUserId.value)
// Owner and admins invite and manage people (backend core/permissions).
const { role: myRole, isManager } = useOrgRole()

const { data: membersData, isLoading: membersLoading } = useOrgMembersQuery(hasActiveOrg)
const { data: invitationsData, isLoading: invitationsLoading } = useOrgInvitationsQuery(
  computed(() => hasActiveOrg.value && isManager.value)
)

const members = computed(() => membersData.value?.data ?? [])
const invitations = computed(() => invitationsData.value?.data ?? [])

const { mutateAsync: removeMember } = useRemoveMemberMutation()
const changeRoleMutation = useChangeRoleMutation()

async function onRemoveMember(userId: string) {
  try {
    await removeMember(userId)
    toast.add({ title: 'Member removed', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to remove member', description: getErrorMessage(err), color: 'error' })
  }
}

async function onChangeRole(userId: string, role: OrgRole) {
  try {
    await changeRoleMutation.mutateAsync({ userId, role })
    toast.add({ title: 'Role updated', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to change role', description: getErrorMessage(err), color: 'error' })
  }
}

const showLeaveModal = ref(false)
const showDeleteModal = ref(false)
const showTransferModal = ref(false)
const showCreateModal = ref(false)

const isLoading = computed(() => orgLoading.value || myOrgsLoading.value)
</script>

<template>
  <UDashboardPanel id="organization">
    <template #header>
      <UDashboardNavbar title="Organization">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/settings"
            icon="i-lucide-arrow-left"
            color="neutral"
            variant="ghost"
            size="sm"
          >
            Settings
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Loading -->
      <div
        v-if="isLoading"
        class="max-w-4xl space-y-6"
      >
        <USkeleton class="h-16 rounded-xl" />
        <USkeleton class="h-16 rounded-xl" />
        <USkeleton class="h-40 rounded-xl" />
      </div>

      <!-- No orgs at all → invitations for you, and the create form -->
      <div
        v-else-if="!hasAnyOrg"
        class="space-y-6"
      >
        <OrgInvitationsForYou class="max-w-4xl" />
        <OrgCreateForm />
      </div>

      <!-- Has org(s) → switcher + management -->
      <div
        v-else
        class="max-w-4xl space-y-6"
      >
        <OrgInvitationsForYou />

        <!-- Org Switcher -->
        <div class="space-y-2">
          <h2 class="text-xs font-semibold uppercase tracking-wider text-muted px-1">
            Your Organizations
          </h2>
          <OrgSwitcher @create-new="showCreateModal = true" />
        </div>

        <!-- Active org management dashboard -->
        <template v-if="hasActiveOrg && org">
          <OrgOverview
            :org="org"
            :member-count="members.length"
            :is-owner="isOwner"
          />

          <div class="grid grid-cols-1 lg:grid-cols-5 gap-6">
            <!-- Left: Members -->
            <div class="lg:col-span-3 space-y-4">
              <div class="flex items-center gap-2">
                <h3 class="text-sm font-semibold">
                  Members
                </h3>
                <UBadge
                  v-if="!membersLoading"
                  color="neutral"
                  variant="subtle"
                  size="xs"
                >
                  {{ members.length }}
                </UBadge>
              </div>

              <OrgMemberList
                :members="members"
                :loading="membersLoading"
                :current-user-id="currentUserId"
                :my-role="(myRole as OrgRole | null)"
                @remove="onRemoveMember"
                @change-role="onChangeRole"
              />

              <OrgRolesCard />
            </div>

            <!-- Right: Invitations + Actions -->
            <div class="lg:col-span-2 space-y-5">
              <template v-if="isManager">
                <div class="space-y-3">
                  <h3 class="text-sm font-semibold">
                    Invite someone
                  </h3>
                  <OrgInviteForm />
                </div>

                <div class="space-y-3">
                  <div class="flex items-center gap-2">
                    <h3 class="text-sm font-semibold">
                      Pending
                    </h3>
                    <UBadge
                      v-if="!invitationsLoading && invitations.length > 0"
                      color="warning"
                      variant="subtle"
                      size="xs"
                    >
                      {{ invitations.length }}
                    </UBadge>
                  </div>

                  <OrgInvitationList
                    :invitations="invitations"
                    :loading="invitationsLoading"
                  />
                </div>
              </template>

              <!-- Actions -->
              <div class="rounded-xl border border-default bg-default divide-y divide-default overflow-hidden">
                <NuxtLink
                  to="/settings/organization-usage"
                  class="group flex items-center gap-3 px-4 py-3.5 transition-colors hover:bg-muted/30"
                  data-testid="org-usage-link"
                >
                  <div class="flex items-center justify-center size-8 rounded-lg bg-sky-100 dark:bg-sky-900/30 shrink-0">
                    <UIcon
                      name="i-lucide-chart-column"
                      class="size-4 text-sky-500"
                    />
                  </div>
                  <div class="flex-1 min-w-0">
                    <p class="text-sm font-medium">
                      Usage
                    </p>
                    <p class="text-xs text-muted">
                      {{ isManager ? 'What its credits went on, by person and agent' : 'What you spent of its credits' }}
                    </p>
                  </div>
                  <UIcon
                    name="i-lucide-chevron-right"
                    class="size-4 text-muted shrink-0 transition-transform group-hover:translate-x-0.5"
                  />
                </NuxtLink>
                <NuxtLink
                  to="/settings/billing"
                  class="group flex items-center gap-3 px-4 py-3.5 transition-colors hover:bg-muted/30"
                >
                  <div class="flex items-center justify-center size-8 rounded-lg bg-emerald-100 dark:bg-emerald-900/30 shrink-0">
                    <UIcon
                      name="i-lucide-credit-card"
                      class="size-4 text-emerald-500"
                    />
                  </div>
                  <div class="flex-1 min-w-0">
                    <p class="text-sm font-medium">
                      Billing
                    </p>
                    <p class="text-xs text-muted">
                      Manage credits and plans
                    </p>
                  </div>
                  <UIcon
                    name="i-lucide-chevron-right"
                    class="size-4 text-muted shrink-0 transition-transform group-hover:translate-x-0.5"
                  />
                </NuxtLink>

                <UButton
                  v-if="!isOwner"
                  color="error"
                  variant="ghost"
                  icon="i-lucide-log-out"
                  label="Leave Organization"
                  class="w-full justify-start px-4 py-3.5 h-auto"
                  @click="showLeaveModal = true"
                />

                <UButton
                  v-if="isOwner"
                  color="warning"
                  variant="ghost"
                  icon="i-lucide-crown"
                  label="Transfer ownership"
                  class="w-full justify-start px-4 py-3.5 h-auto"
                  @click="showTransferModal = true"
                />

                <UButton
                  v-if="isOwner"
                  color="error"
                  variant="ghost"
                  icon="i-lucide-trash-2"
                  label="Delete Organization"
                  class="w-full justify-start px-4 py-3.5 h-auto"
                  @click="showDeleteModal = true"
                />
              </div>
            </div>
          </div>
        </template>

        <!-- No active org selected → prompt -->
        <div
          v-else
          class="rounded-xl border border-dashed border-default p-8 sm:p-12 text-center"
        >
          <div class="flex items-center justify-center size-12 rounded-xl bg-muted/50 mx-auto">
            <UIcon
              name="i-lucide-mouse-pointer-click"
              class="size-6 text-muted"
            />
          </div>
          <p class="text-sm font-medium mt-4">
            Select an organization above
          </p>
          <p class="text-sm text-muted mt-1 max-w-xs mx-auto">
            Choose an organization from the list to manage its members, invitations, and settings.
          </p>
        </div>
      </div>

      <!-- Modals -->
      <OrgCreateModal v-model:open="showCreateModal" />
      <OrgLeaveModal v-model:open="showLeaveModal" />
      <OrgDeleteModal v-model:open="showDeleteModal" />
      <OrgTransferModal
        v-if="org"
        v-model:open="showTransferModal"
        :org="org"
        :members="members"
      />
    </template>
  </UDashboardPanel>
</template>
