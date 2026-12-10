<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { FrappeUIProvider } from 'frappe-ui'
import { useRoute } from 'vue-router'
import AppShell from '@/components/AppShell.vue'
import Auth from '@/pages/Auth.vue'
import GetStarted from '@/pages/GetStarted.vue'
import UserProfileMenu from '@/components/UserProfileMenu.vue'
import logoUrl from '@/assets/logo.svg'
import { isManager } from '@/stores/session'
import { Dialogs } from '@/utils/dialogs'
import { useDesk } from '@/stores/desk'
import { refreshWorkspaceChannels, selectedChannels } from '@/stores/channels'

const desk = useDesk()
const route = useRoute()
const needsCompanySetup = computed(() => Boolean(window.needs_company_setup))
const choosingFirstChannels = computed(() =>
  isManager.value && Boolean(window.companies?.length) && selectedChannels.value === null &&
  route.path === '/get-started' && route.query.choose === '1',
)

onMounted(() => {
  if (needsCompanySetup.value) return
  selectedChannels.value = window.selected_channels ?? null
  void refreshWorkspaceChannels()
  void desk.load()
})
</script>

<template>
  <FrappeUIProvider>
    <Auth v-if="needsCompanySetup" />
    <div v-else-if="choosingFirstChannels" class="flex h-dvh flex-col bg-surface-gray-1">
      <header class="flex h-12 shrink-0 items-center justify-between border-b border-outline-gray-2 bg-surface-base px-4 sm:px-6">
        <div class="flex items-center gap-2">
          <img :src="logoUrl" alt="" class="size-6" />
          <span class="font-semibold text-ink-gray-9">Nudg</span>
        </div>
        <UserProfileMenu />
      </header>
      <main class="min-h-0 flex-1">
        <GetStarted />
      </main>
    </div>
    <AppShell v-else />
    <Dialogs />
  </FrappeUIProvider>
</template>
