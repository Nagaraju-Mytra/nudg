<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { Badge, FrappeUIProvider } from 'frappe-ui'
import AppShell from '@/components/AppShell.vue'
import UserProfileMenu from '@/components/UserProfileMenu.vue'
import Auth from '@/pages/Auth.vue'
import GetStarted from '@/pages/GetStarted.vue'
import logoUrl from '@/assets/logo.svg'
import { Dialogs } from '@/utils/dialogs'
import { useDesk } from '@/stores/desk'
import { isManager } from '@/stores/session'
import { refreshWorkspaceChannels, workspaceLocked } from '@/stores/channels'

const desk = useDesk()
const needsCompanySetup = computed(() => Boolean(window.needs_company_setup))
const activeCompany = computed(() => (Array.isArray(window.companies) && window.companies[0]) || '')

onMounted(async () => {
  if (needsCompanySetup.value) return
  await refreshWorkspaceChannels()
  if (!workspaceLocked.value) {
    void desk.load()
  }
})

watch(workspaceLocked, (locked) => {
  if (!locked && !needsCompanySetup.value && !desk.inbox.value) {
    void desk.load()
  }
})
</script>

<template>
  <FrappeUIProvider>
    <Auth v-if="needsCompanySetup" />
    <div v-else-if="workspaceLocked" class="flex h-dvh flex-col bg-surface-gray-1 text-ink-gray-9">
      <header class="flex h-14 shrink-0 items-center justify-between border-b border-outline-gray-2 bg-surface-white px-5 sm:px-8">
        <div class="flex items-center gap-2.5">
          <img :src="logoUrl" alt="Nudg" class="h-7 w-7 rounded-lg" />
          <span class="text-base font-semibold tracking-tight text-ink-gray-9">Nudg</span>
          <Badge v-if="activeCompany" :label="activeCompany" theme="blue" variant="subtle" size="sm" />
        </div>
        <UserProfileMenu />
      </header>
      <main class="min-h-0 flex-1 overflow-y-auto">
        <GetStarted v-if="isManager" />
        <div v-else class="flex h-full items-center justify-center p-6">
          <div class="max-w-md rounded-xl border border-outline-gray-2 bg-surface-white p-6 text-center space-y-2">
            <h2 class="text-base font-semibold text-ink-gray-9">No channels assigned yet</h2>
            <p class="text-sm text-ink-gray-6">
              Your workspace manager hasn’t connected or assigned any messaging channels to your profile yet.
            </p>
          </div>
        </div>
      </main>
    </div>
    <template v-else>
      <AppShell />
      <Dialogs />
    </template>
  </FrappeUIProvider>
</template>
