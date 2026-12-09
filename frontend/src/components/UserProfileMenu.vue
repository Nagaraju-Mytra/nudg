<script setup lang="ts">
import { computed, ref } from 'vue'
import { Avatar, Badge, Button, Dialog, Dropdown, type DropdownOptions, call } from 'frappe-ui'
import { isManager, isSiteAdmin, useSessionStore } from '@/stores/session'
import { sessionFullName, sessionUserImage } from '@/utils/frappeSession'

const session = useSessionStore()
const profileDialogOpen = ref(false)

const fullName = computed(() => sessionFullName() || session.user || 'User')
const userImage = computed(() => sessionUserImage() || undefined)
const activeCompany = computed(() => (Array.isArray(window.companies) && window.companies[0]) || '')
const roleLabel = computed(() => {
  if (isSiteAdmin.value) return 'System Manager'
  if (isManager.value) return 'Workspace Manager'
  return 'Agent'
})

async function signOut() {
  try {
    await call('logout')
  } finally {
    window.location.href = '/login'
  }
}

const menuOptions = computed<DropdownOptions>(() => [
  {
    group: 'Account',
    hideLabel: true,
    options: [
      {
        label: fullName.value,
        description: session.user || session.site || '',
        disabled: true,
      },
      {
        label: 'View profile',
        icon: 'lucide-user',
        onClick: () => {
          profileDialogOpen.value = true
        },
      },
      {
        label: 'Log out',
        icon: 'lucide-log-out',
        onClick: () => {
          void signOut()
        },
      },
    ],
  },
])
</script>

<template>
  <Dropdown :options="menuOptions" placement="bottom-end">
    <template #default>
      <button
        type="button"
        class="rounded-full p-0.5 transition hover:ring-2 hover:ring-outline-gray-3 focus:outline-none focus:ring-2 focus:ring-outline-gray-4"
        :aria-label="fullName"
      >
        <Avatar :label="fullName" :image="userImage" size="lg" />
      </button>
    </template>
  </Dropdown>

  <Dialog v-model="profileDialogOpen" title="Your profile">
    <div class="space-y-4 py-1 text-sm">
      <div class="flex items-center gap-3.5">
        <Avatar :label="fullName" :image="userImage" size="xl" />
        <div class="min-w-0 flex-1 space-y-1">
          <p class="truncate text-base font-semibold text-ink-gray-9">{{ fullName }}</p>
          <p class="truncate text-xs text-ink-gray-6">{{ session.user }}</p>
          <Badge :label="roleLabel" theme="gray" variant="subtle" size="sm" />
        </div>
      </div>

      <dl class="grid grid-cols-1 gap-2.5 rounded-lg border border-outline-gray-2 bg-surface-gray-1 p-3 text-xs sm:grid-cols-2">
        <div v-if="activeCompany">
          <dt class="text-ink-gray-5">Organization</dt>
          <dd class="mt-0.5 font-medium text-ink-gray-9">{{ activeCompany }}</dd>
        </div>
        <div v-if="session.site">
          <dt class="text-ink-gray-5">Site</dt>
          <dd class="mt-0.5 font-medium text-ink-gray-9">{{ session.site }}</dd>
        </div>
      </dl>
    </div>
    <template #actions>
      <div class="flex w-full items-center justify-between gap-2">
        <a
          v-if="isSiteAdmin && session.user"
          :href="`/app/user/${encodeURIComponent(session.user)}`"
          target="_blank"
          rel="noopener"
          class="text-xs font-medium text-ink-gray-7 underline-offset-2 hover:underline"
        >
          Open in Frappe Desk
        </a>
        <span v-else />
        <div class="flex gap-2">
          <Button variant="subtle" label="Close" @click="profileDialogOpen = false" />
          <Button variant="outline" theme="red" label="Log out" @click="signOut" />
        </div>
      </div>
    </template>
  </Dialog>
</template>
