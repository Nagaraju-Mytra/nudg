<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Badge, Button } from 'frappe-ui'
import AccountsView from '@/components/AccountsView.vue'
import WebWidgetPanel from '@/components/WebWidgetPanel.vue'
import { capabilities } from '@/stores/channels'
import { useDesk } from '@/stores/desk'

const desk = useDesk()
const route = useRoute()
const router = useRouter()

function initialTab(): 'whatsapp' | 'widget' {
  if (route.query.tab === 'widget') return 'widget'
  if (route.query.tab === 'whatsapp') return 'whatsapp'
  if (!capabilities.value.whatsapp && capabilities.value.web_widget) return 'widget'
  return 'whatsapp'
}

const activeTab = ref<'whatsapp' | 'widget'>(initialTab())

watch(
  () => route.query.tab,
  (tab) => {
    if (tab === 'widget' || tab === 'whatsapp') {
      activeTab.value = tab
    }
  },
)

function selectTab(tab: 'whatsapp' | 'widget') {
  activeTab.value = tab
  void router.replace({ query: { ...route.query, tab } })
}

const connectedAccounts = computed(
  () => (desk.inbox.value?.accounts || []).filter((account) => account.status === 'Active').length,
)
const isAccountsActive = computed(() => (route.path === '/integrations' || route.path === '/accounts') && activeTab.value === 'whatsapp')
</script>

<template>
  <div class="flex h-full min-h-0 flex-col bg-surface-base">
    <!-- Sub-navigation Header -->
    <header class="flex flex-wrap items-center justify-between border-b border-outline-gray-2 bg-surface-base px-4 py-2 sm:px-6">
      <div class="flex items-center gap-1 sm:gap-2">
        <Button
          size="sm"
          icon-left="lucide-radio"
          label="WhatsApp numbers"
          :variant="isAccountsActive ? 'subtle' : 'ghost'"
          :theme="isAccountsActive ? 'green' : 'gray'"
          :data-state="isAccountsActive ? 'active' : undefined"
          @click="selectTab('whatsapp')"
        />

        <Button
          size="sm"
          icon-left="lucide-message-square"
          label="Website Widget"
          :variant="activeTab === 'widget' ? 'subtle' : 'ghost'"
          :theme="activeTab === 'widget' ? 'green' : 'gray'"
          :data-state="activeTab === 'widget' ? 'active' : undefined"
          @click="selectTab('widget')"
        />
      </div>

      <div v-if="activeTab === 'whatsapp' && !connectedAccounts" class="hidden items-center gap-3 sm:flex">
        <Badge theme="gray" variant="subtle" label="No WhatsApp account connected" />
      </div>
    </header>

    <!-- Main Content Body -->
    <div class="min-h-0 flex-1 overflow-y-auto">
      <WebWidgetPanel v-if="activeTab === 'widget'" />
      <AccountsView v-else />
    </div>
  </div>
</template>
