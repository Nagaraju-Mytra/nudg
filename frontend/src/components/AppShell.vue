<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { useMediaQuery } from '@vueuse/core'
import {
  Alert,
  Badge,
  BottomSheet,
  Button,
  call,
  DesktopShell,
  Dialog,
  KeyboardShortcutsDialog,
  ItemListRow,
  MobileNav,
  MobileNavItem,
  MobileShell,
  Sidebar,
  SidebarHeader,
  SidebarItem,
  SidebarSection,
  TextInput,
  useKeyboardShortcut,
} from 'frappe-ui'
import WorkspaceHeader from '@/components/WorkspaceHeader.vue'
import UserProfileMenu from '@/components/UserProfileMenu.vue'
import DeskGate from '@/components/DeskGate.vue'
import EmbeddedSignup from '@/components/EmbeddedSignup.vue'
import ManualConnectDialog from '@/components/ManualConnectDialog.vue'
import { isManager, useDesk } from '@/stores/desk'
import { navGroups, shellNav } from '@/router'
import { canOpenContacts } from '@/utils/directoryAccess'
import logoUrl from '@/assets/logo.svg'

const desk = useDesk()
const route = useRoute()
const router = useRouter()
const isDesktop = useMediaQuery('(min-width: 768px)')
if (typeof document !== 'undefined') {
  document.documentElement.removeAttribute('data-theme')
}
if (typeof localStorage !== 'undefined') {
  localStorage.removeItem('theme')
}

const sessionLive = Boolean(window.csrf_token)

import {
  capabilities,
  refreshWorkspaceChannels,
  workspaceChannels,
} from '@/stores/channels'

const visibleNav = computed(() => shellNav.filter((link) =>
  (!link.managerOnly || isManager.value) &&
  (!link.whatsappOnly || capabilities.value.whatsapp) &&
  (!link.channelTool || capabilities.value[link.channelTool]) &&
  (!link.requiresDirectory || canOpenContacts()),
))
const groups = computed(() => navGroups.map((label) => ({
  label,
  links: visibleNav.value.filter((link) => link.group === label),
})).filter((group) => group.links.length))

const unreadConversationsCount = computed(() => {
  const rows = desk.inbox.value?.conversations || []
  return rows.reduce((sum, row) => {
    return Number(row.unread_count || 0) > 0 ? sum + 1 : sum
  }, 0)
})

const accounts = ref<Array<{ name: string; account_name: string }>>([])
const whatsappLocked = computed(() => route.meta.channelTool
  ? !capabilities.value[route.meta.channelTool]
  : Boolean(route.meta.whatsappOnly && !capabilities.value.whatsapp),
)
const companyName = computed(() => window.companies?.[0] || 'Workspace')
const headerScopeLabel = computed(() => {
  if (route.path === '/conversations') {
    const type = route.query.channel
    if (type !== 'whatsapp' && type !== 'web_widget') return ''
    return workspaceChannels.value.find((channel) => channel.channel_type === type && channel.id === route.query.id)?.label
      || (type === 'whatsapp' ? 'WhatsApp' : 'Website chat')
  }
  if (
    !route.meta.whatsappOnly &&
    !['/conversations', '/contacts', '/analytics', '/logs', '/external-sites', '/settings'].includes(route.path)
  ) return ''

  const selected = desk.account.value
  if (!selected || selected === 'all') return ''
  const fromInbox = desk.inbox.value?.accounts?.find((row) => row.name === selected)
  if (fromInbox) return fromInbox.account_name || fromInbox.name
  const fromList = accounts.value.find((row) => row.name === selected)
  return fromList?.account_name || fromList?.name || ''
})

const SIDEBAR_KEY = 'nudg.sidebar_collapsed_v2'
const sidebarCollapsed = ref(
  typeof localStorage !== 'undefined' ? localStorage.getItem(SIDEBAR_KEY) === '1' : false,
)
watch(sidebarCollapsed, (value) => {
  try {
    localStorage.setItem(SIDEBAR_KEY, value ? '1' : '0')
  } catch {
    /* ignore quota / private mode */
  }
})

async function loadAccounts() {
  if (!sessionLive) return
  try {
    const list = await call<Array<{ name: string; account_name: string }>>(
      'nudg.desk_api.list_user_accounts',
    )
    if (Array.isArray(list)) {
      accounts.value = list
    }
  } catch {
    /* fallback quietly if not logged in or endpoint unavailable */
  }
}

const title = computed(() => route.meta.title || 'Nudg')
const breadcrumb = computed(() => route.meta.parent)

function isActive(path: string) {
  if (path === '/') return route.path === '/'
  return route.path === path || route.path.startsWith(`${path}/`)
}

const showAccountModal = ref(false)
const showCredentialsModal = ref(false)
const shortcutsOpen = ref(false)
const quickJumpOpen = ref(false)
const quickJumpQuery = ref('')
const moreOpen = ref(false)
const keyboardOpen = ref(false)

const quickJumpResults = computed(() => {
  const q = quickJumpQuery.value.trim().toLowerCase()
  const navMatches = visibleNav.value
    .filter((item) => !q || item.label.toLowerCase().includes(q))
    .map((item) => ({
      id: `nav:${item.to}`,
      label: item.label,
      subtitle: 'Page',
      icon: item.icon,
      onSelect: () => {
        quickJumpOpen.value = false
        void router.push(item.to)
      },
    }))

  const convMatches = (desk.inbox.value?.conversations || [])
    .filter((row) => {
      if (!q) return true
      const name = (row.profile.profile_name || '').toLowerCase()
      const phone = (row.profile.phone_number || '').toLowerCase()
      return name.includes(q) || phone.includes(q)
    })
    .slice(0, q ? 8 : 5)
    .map((row) => ({
      id: `chat:${row.profile.name}`,
      label: row.profile.profile_name || row.profile.phone_number,
      subtitle: q ? row.profile.phone_number : 'Recent chat',
      icon: 'lucide-message-square',
      onSelect: () => {
        quickJumpOpen.value = false
        void desk.openProfile(row.profile.name)
        void router.push('/conversations')
      },
    }))

  return [...convMatches, ...navMatches]
})

// Global keyboard shortcuts (automatically surfaced in KeyboardShortcutsDialog)
useKeyboardShortcut({
  combo: 'Mod+Shift+Comma',
  description: 'Open Profile',
  group: 'Navigation',
  handler: () => void router.push('/profile'),
})

useKeyboardShortcut({
  combo: 'Mod+K',
  description: 'Quick jump to chat or page',
  group: 'General',
  handler: () => {
    quickJumpQuery.value = ''
    quickJumpOpen.value = !quickJumpOpen.value
  },
})

useKeyboardShortcut({
  combo: 'Shift+Slash',
  description: 'Show keyboard shortcuts',
  group: 'General',
  handler: () => {
    shortcutsOpen.value = !shortcutsOpen.value
  },
})

useKeyboardShortcut({
  combo: 'Mod+B',
  description: 'Toggle navigation sidebar',
  group: 'Navigation',
  handler: () => {
    sidebarCollapsed.value = !sidebarCollapsed.value
  },
})

useKeyboardShortcut({
  combo: 'Alt+Digit1',
  description: 'Go to Overview',
  group: 'Navigation',
  handler: () => {
    void router.push('/')
  },
})

useKeyboardShortcut({
  combo: 'Alt+Digit2',
  description: 'Go to Conversations',
  group: 'Navigation',
  handler: () => {
    void router.push('/conversations')
  },
})

function syncKeyboard() {
  const viewport = window.visualViewport
  keyboardOpen.value = Boolean(viewport && window.innerHeight - viewport.height > 120)
}

const mobilePrimaryTo = ['/', '/conversations']
const mobileShort: Record<string, string> = {
  '/': 'Home',
  '/conversations': 'Inbox',
}
const mobilePrimary = computed(() =>
  mobilePrimaryTo
    .map((to) => visibleNav.value.find((link) => link.to === to))
    .filter((link): link is (typeof visibleNav.value)[number] => Boolean(link)),
)
const mobileMore = computed(() =>
  visibleNav.value.filter((link) => !mobilePrimaryTo.includes(link.to) && link.to !== '/profile'),
)

watch(
  () => route.path,
  () => {
    moreOpen.value = false
  },
)

async function onEmbeddedConnected() {
  await loadAccounts()
  await desk.load()
}

async function onManualConnected() {
  showCredentialsModal.value = false
  showAccountModal.value = false
  await loadAccounts()
  await desk.load()
}

function onChannelsUpdated() {
  void loadAccounts()
  void refreshWorkspaceChannels()
}

onMounted(() => {
  void loadAccounts()
  void refreshWorkspaceChannels()
  syncKeyboard()
  window.visualViewport?.addEventListener('resize', syncKeyboard)
  window.addEventListener('nudg:channels-updated', onChannelsUpdated)
})

onUnmounted(() => {
  window.visualViewport?.removeEventListener('resize', syncKeyboard)
  window.removeEventListener('nudg:channels-updated', onChannelsUpdated)
})
</script>

<template>
  <div
    class="nudg-shell h-dvh w-screen max-w-full overflow-hidden bg-surface-base text-ink-gray-9"
    :class="keyboardOpen ? 'keyboard-open' : ''"
  >
    <!-- Desktop Shell: Fixed SidebarRail (Domain Icons + Search + Profile) + Collapsible Domain Sidebar -->
    <DesktopShell v-if="isDesktop" :scroll="false">
      <template #sidebar>
        <Sidebar
          v-model:collapsed="sidebarCollapsed"
          id="nudg-domain-sidebar"
          aria-label="Nudg"
          width="14rem"
          collapsed-width="0px"
          :inert="sidebarCollapsed"
          class="border-r border-outline-gray-2"
        >
          <RouterLink to="/" class="flex items-center gap-2 px-4 pb-2 pt-4">
            <img :src="logoUrl" alt="" class="size-6 rounded" />
            <span class="font-semibold text-ink-gray-9">Nudg</span>
          </RouterLink>
          <SidebarHeader :title="companyName" subtitle="Workspace" />
          <div class="px-3 pb-3">
            <Button variant="outline" label="Search" icon-left="lucide-search" class="w-full !justify-start" @click="quickJumpQuery = ''; quickJumpOpen = true" />
          </div>
          <div class="min-h-0 flex-1 space-y-3 overflow-y-auto px-3">
            <SidebarSection v-for="group in groups" :key="group.label" :label="group.label">
              <SidebarItem v-for="link in group.links" :key="link.to" :label="link.label" :icon="link.icon" :route="link.to" :active="isActive(link.to)">
                <template v-if="link.to === '/conversations' && unreadConversationsCount > 0" #suffix>
                  <Badge variant="subtle" size="sm" :label="unreadConversationsCount" />
                </template>
              </SidebarItem>
            </SidebarSection>
          </div>
          <div class="flex items-center gap-2 border-t border-outline-gray-2 p-2">
            <UserProfileMenu
              side="right" workspace :connect-whatsapp="isManager"
              @profile="router.push('/profile')" @shortcuts="shortcutsOpen = true" @connect="showAccountModal = true"
            />
            <RouterLink to="/profile" class="text-sm text-ink-gray-8">Profile</RouterLink>
          </div>
        </Sidebar>
      </template>

      <WorkspaceHeader :title="title" :parent="breadcrumb" :scope-label="headerScopeLabel">
        <template #leading>
          <Button
            variant="ghost"
            size="sm"
            :icon="sidebarCollapsed ? 'lucide-panel-left-open' : 'lucide-panel-left-close'"
            :aria-label="sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'"
            :aria-expanded="!sidebarCollapsed"
            aria-controls="nudg-domain-sidebar"
            @click="sidebarCollapsed = !sidebarCollapsed"
          />
        </template>
      </WorkspaceHeader>

      <div
        v-if="route.meta.desk && desk.mode.value === 'sample'"
        class="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-outline-amber-2 bg-surface-amber-1 px-4 py-1.5 text-xs text-ink-amber-7"
      >
        <span><strong>Preview Mode</strong> · Sample data shown. Connect a channel in Get Started to go live.</span>
      </div>

      <main class="min-h-0 min-w-0 flex-1 overflow-hidden">
        <RouterView v-slot="{ Component, route: viewRoute }">
          <div v-if="whatsappLocked" class="mx-auto max-w-lg space-y-4 p-5">
              <Alert theme="gray" :title="`WhatsApp is needed for ${title}`" :description="isManager ? 'Connect a WhatsApp Business number to use this feature.' : 'Ask your workspace manager to connect and assign you a WhatsApp number.'" />
              <Button v-if="isManager" route="/integrations?tab=whatsapp" variant="solid" theme="green" label="Connect WhatsApp" />
            </div>
            <DeskGate v-else-if="viewRoute.meta.desk">
            <component :is="Component" />
          </DeskGate>
          <component :is="Component" v-else />
        </RouterView>
      </main>
    </DesktopShell>

    <!-- Mobile Shell: separate MobileShell + MobileNav + BottomSheet -->
    <MobileShell v-else>
      <WorkspaceHeader
        v-if="route.path !== '/profile'"
        :title="title"
        :parent="breadcrumb"
        :scope-label="headerScopeLabel"
      />

      <div class="flex h-full min-h-0 flex-col overflow-hidden">
        <div
          v-if="route.meta.desk && desk.mode.value === 'sample'"
          class="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-outline-amber-2 bg-surface-amber-1 px-4 py-1.5 text-xs text-ink-amber-7"
        >
          <span><strong>Preview Mode</strong> · Sample data shown.</span>
        </div>

        <main class="min-h-0 min-w-0 flex-1 overflow-hidden">
          <RouterView v-slot="{ Component, route: viewRoute }">
            <div v-if="whatsappLocked" class="mx-auto max-w-lg space-y-4 p-5">
              <Alert theme="gray" :title="`WhatsApp is needed for ${title}`" :description="isManager ? 'Connect a WhatsApp Business number to use this feature.' : 'Ask your workspace manager to connect and assign you a WhatsApp number.'" />
              <Button v-if="isManager" route="/integrations?tab=whatsapp" variant="solid" theme="green" label="Connect WhatsApp" />
            </div>
            <DeskGate v-else-if="viewRoute.meta.desk">
              <component :is="Component" />
            </DeskGate>
            <component :is="Component" v-else />
          </RouterView>
        </main>
      </div>

      <template #nav>
        <MobileNav v-show="!keyboardOpen" class="nudg-mobile-nav">
          <MobileNavItem
            v-for="link in mobilePrimary"
            :key="link.to"
            :label="mobileShort[link.to] || link.label"
            :icon="link.icon"
            :route="link.to"
            :active="isActive(link.to)"
          />
          <MobileNavItem
            label="Search"
            icon="lucide-search"
            :active="quickJumpOpen"
            @click="quickJumpQuery = ''; quickJumpOpen = true"
          />
          <MobileNavItem
            label="More"
            icon="lucide-ellipsis"
            :active="moreOpen || mobileMore.some((link) => isActive(link.to))"
            @click="moreOpen = true"
          />
          <MobileNavItem label="Profile" icon="lucide-user" route="/profile" :active="isActive('/profile')" />
        </MobileNav>
      </template>

      <BottomSheet v-model:open="moreOpen" title="More">
        <div class="space-y-4 px-4 pb-5">
          <section v-for="group in groups" :key="group.label">
            <h2 class="mb-1 px-2 text-sm font-medium text-ink-gray-6">{{ group.label }}</h2>
            <div class="divide-y divide-outline-gray-1 rounded-4 border border-outline-gray-2">
              <ItemListRow
                v-for="link in group.links" :key="link.to" :as="RouterLink" :to="link.to"
                :active="isActive(link.to)" size="lg" class="min-h-12" @click="moreOpen = false"
              >
                <template #prefix><span :class="link.icon" class="size-4" aria-hidden="true" /></template>
                {{ link.label }}
              </ItemListRow>
            </div>
          </section>
        </div>
      </BottomSheet>
    </MobileShell>

    <!-- Quick Jump / Search Dialog (Mod+K) -->
    <Dialog v-model="quickJumpOpen" title="Quick Jump" size="lg">
      <div class="space-y-3 py-1">
        <TextInput
          v-model="quickJumpQuery"
          placeholder="Search conversations by name/phone or jump to a page..."
          autofocus
        >
          <template #prefix>
            <span class="lucide-search size-3.5 text-ink-gray-4" />
          </template>
        </TextInput>
        <div class="max-h-72 divide-y divide-outline-gray-1 overflow-y-auto rounded-lg border border-outline-gray-2">
          <button
            v-for="item in quickJumpResults"
            :key="item.id"
            type="button"
            class="flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left hover:bg-surface-gray-1"
            @click="item.onSelect()"
          >
            <span class="flex min-w-0 items-center gap-2.5">
              <span :class="[item.icon, 'size-4 shrink-0 text-ink-gray-5']" aria-hidden="true" />
              <span class="truncate text-sm font-medium text-ink-gray-9">{{ item.label }}</span>
            </span>
            <span class="shrink-0 text-xs text-ink-gray-5">{{ item.subtitle }}</span>
          </button>
          <p v-if="!quickJumpResults.length" class="p-4 text-center text-xs text-ink-gray-5">
            No matching chats or pages.
          </p>
        </div>
      </div>
    </Dialog>

    <!-- Keyboard Shortcuts Dialog (?) -->
    <KeyboardShortcutsDialog v-model:open="shortcutsOpen" />

    <!-- Global Account Onboarding Dialog -->
    <Dialog v-model="showAccountModal" title="Connect WhatsApp">
      <div class="py-1">
        <p class="text-sm text-ink-gray-7">Choose how to connect this number.</p>
        <div class="mt-4">
          <EmbeddedSignup @connected="onEmbeddedConnected" @manual="showCredentialsModal = true" />
        </div>
      </div>
      <template #actions>
        <div class="flex w-full justify-end">
          <Button variant="subtle" label="Close" @click="showAccountModal = false" />
        </div>
      </template>
    </Dialog>
    <ManualConnectDialog v-model="showCredentialsModal" @connected="onManualConnected" />
  </div>
</template>
