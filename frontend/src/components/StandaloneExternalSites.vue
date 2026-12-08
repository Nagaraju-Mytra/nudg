<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Badge, Button, Dialog, FormControl, Select, call, toast } from 'frappe-ui'

interface SiteChannel {
  channel_doctype: 'WA Account' | 'Nudg Inbox'
  channel_name: string
}

interface ExternalSiteRow {
  name: string
  site_name: string
  site_url: string
  status: 'Pending' | 'Connected' | 'Disabled' | 'Error'
  api_key?: string
  last_error?: string
  channels: SiteChannel[]
}

const sites = ref<ExternalSiteRow[]>([])
const availableChannels = ref<Array<{ id: string; label: string; channel_type: string }>>([])
const loading = ref(true)
const dialogOpen = ref(false)
const saving = ref(false)

const form = ref({
  name: '',
  site_name: '',
  site_url: '',
  status: 'Pending',
  api_key: '',
  api_secret: '',
  channels: [] as SiteChannel[],
})

const newChannelType = ref<'Nudg Inbox' | 'WA Account'>('Nudg Inbox')
const newChannelName = ref('')

const channelTypeOptions = [
  { label: 'Website Live Chat (Nudg Inbox)', value: 'Nudg Inbox' },
  { label: 'WhatsApp (WA Account)', value: 'WA Account' },
]

const channelNameOptions = computed(() => {
  const target = newChannelType.value === 'WA Account' ? 'whatsapp' : 'web_widget'
  return availableChannels.value
    .filter((c) => c.channel_type === target)
    .map((c) => ({ label: c.label, value: c.id }))
})

const statusOptions = [
  { label: 'Pending', value: 'Pending' },
  { label: 'Connected', value: 'Connected' },
  { label: 'Disabled', value: 'Disabled' },
  { label: 'Error', value: 'Error' },
]

function errMsg(err: unknown): string {
  return err instanceof Error ? err.message : String(err || 'Something went wrong.')
}

async function load() {
  loading.value = true
  try {
    const [siteRows, chRes] = await Promise.all([
      call<ExternalSiteRow[]>('nudg.widget_api.list_external_sites'),
      call<{ channels: Array<{ id: string; label: string; channel_type: string }> }>('nudg.channels.get_workspace_channels'),
    ])
    sites.value = siteRows || []
    availableChannels.value = chRes?.channels || []
  } catch (err) {
    toast.error(errMsg(err))
  } finally {
    loading.value = false
  }
}

function openNew() {
  form.value = {
    name: '',
    site_name: '',
    site_url: '',
    status: 'Pending',
    api_key: '',
    api_secret: '',
    channels: [],
  }
  newChannelName.value = ''
  dialogOpen.value = true
}

function openEdit(row: ExternalSiteRow) {
  form.value = {
    name: row.name,
    site_name: row.site_name,
    site_url: row.site_url,
    status: row.status || 'Pending',
    api_key: row.api_key || '',
    api_secret: '',
    channels: (row.channels || []).map((c) => ({ ...c })),
  }
  newChannelName.value = ''
  dialogOpen.value = true
}

function addChannelRow() {
  if (!newChannelName.value) return
  const exists = form.value.channels.some(
    (c) => c.channel_doctype === newChannelType.value && c.channel_name === newChannelName.value,
  )
  if (!exists) {
    form.value.channels.push({
      channel_doctype: newChannelType.value,
      channel_name: newChannelName.value,
    })
  }
  newChannelName.value = ''
}

function removeChannelRow(idx: number) {
  form.value.channels.splice(idx, 1)
}

async function save() {
  if (!form.value.site_name.trim() || !form.value.site_url.trim()) {
    toast.error('Site Name and Site URL are required.')
    return
  }
  saving.value = true
  try {
    await call('nudg.widget_api.save_external_site', {
      name: form.value.name || undefined,
      site_name: form.value.site_name.trim(),
      site_url: form.value.site_url.trim(),
      status: form.value.status,
      api_key: form.value.api_key.trim(),
      api_secret: form.value.api_secret.trim() || undefined,
      channels: form.value.channels,
    })
    dialogOpen.value = false
    toast.success('External site saved.')
    await load()
  } catch (err) {
    toast.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

async function removeSite(name: string) {
  try {
    await call('nudg.widget_api.delete_external_site', { name })
    toast.success('External site deleted.')
    await load()
  } catch (err) {
    toast.error(errMsg(err))
  }
}

onMounted(load)
</script>

<template>
  <div class="rounded-xl border border-outline-gray-2 bg-surface-white p-5 space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 class="text-base font-semibold text-ink-gray-9">Nudg External Sites (Multi-Channel)</h2>
        <p class="text-xs text-ink-gray-6">
          Connect an external Frappe / ERPNext site and attach multiple WhatsApp or Website Live Chat channels to create Leads &amp; Issues.
        </p>
      </div>
      <Button variant="solid" theme="green" icon-left="lucide-plus" label="New External Site" @click="openNew" />
    </div>

    <div v-if="loading" class="text-sm text-ink-gray-5">Loading external sites...</div>

    <div v-else-if="!sites.length" class="rounded-lg border border-dashed border-outline-gray-3 p-4 text-center text-xs text-ink-gray-5">
      No standalone external sites configured yet.
    </div>

    <div v-else class="space-y-3">
      <div
        v-for="row in sites"
        :key="row.name"
        class="rounded-lg border border-outline-gray-2 p-3.5 space-y-2.5"
      >
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2 min-w-0">
            <span class="font-medium text-ink-gray-9">{{ row.site_name }}</span>
            <Badge :theme="row.status === 'Connected' ? 'green' : row.status === 'Error' ? 'red' : 'amber'" variant="subtle" :label="row.status" />
            <span class="truncate text-xs text-ink-gray-5">{{ row.site_url }}</span>
          </div>
          <div class="flex items-center gap-1.5">
            <Button size="sm" variant="ghost" icon-left="lucide-external-link" label="Desk" :href="`/app/nudg-external-site/${encodeURIComponent(row.name)}`" />
            <Button size="sm" variant="subtle" label="Edit & Channels" @click="openEdit(row)" />
            <Button size="sm" variant="ghost" theme="red" icon="lucide-trash-2" title="Delete" @click="removeSite(row.name)" />
          </div>
        </div>
        <div v-if="row.channels?.length" class="flex flex-wrap gap-1.5">
          <Badge
            v-for="(ch, i) in row.channels"
            :key="i"
            theme="blue"
            variant="subtle"
            :label="`${ch.channel_doctype}: ${ch.channel_name}`"
          />
        </div>
      </div>
    </div>

    <Dialog v-model="dialogOpen" :title="form.name ? `Edit ${form.site_name}` : 'New External Site'">
      <div class="space-y-3">
        <FormControl label="Site Name" v-model="form.site_name" placeholder="SkillDzire ERP" :disabled="Boolean(form.name)" />
        <FormControl label="Site URL" v-model="form.site_url" placeholder="https://erp.example.com" />
        <div class="space-y-1">
          <label class="block text-xs font-medium text-ink-gray-7">Status</label>
          <Select v-model="form.status" :options="statusOptions" />
        </div>
        <div class="grid grid-cols-2 gap-2">
          <FormControl label="API Key" v-model="form.api_key" placeholder="Frappe User API Key" />
          <FormControl label="API Secret" type="password" v-model="form.api_secret" :placeholder="form.name ? 'Leave blank to keep' : 'API Secret'" />
        </div>

        <div class="border-t border-outline-gray-2 pt-3 space-y-2">
          <label class="block text-xs font-semibold text-ink-gray-8">Linked Channels</label>
          <div v-if="form.channels.length" class="flex flex-wrap gap-1.5">
            <span
              v-for="(ch, idx) in form.channels"
              :key="`${ch.channel_doctype}:${ch.channel_name}`"
              class="inline-flex items-center gap-1 rounded-full bg-surface-gray-2 px-2.5 py-1 text-xs text-ink-gray-8"
            >
              <span>{{ ch.channel_doctype }}: {{ ch.channel_name }}</span>
              <button type="button" class="text-ink-gray-5 hover:text-red-600" @click="removeChannelRow(idx)">&times;</button>
            </span>
          </div>
          <div class="grid grid-cols-[1fr_1fr_auto] gap-2 items-end">
            <Select v-model="newChannelType" :options="channelTypeOptions" @update:modelValue="newChannelName = ''" />
            <Select v-model="newChannelName" :options="channelNameOptions" placeholder="Select channel" />
            <Button size="sm" variant="subtle" icon="lucide-plus" label="Add" @click="addChannelRow" />
          </div>
        </div>
      </div>
      <template #actions>
        <Button label="Cancel" @click="dialogOpen = false" />
        <Button variant="solid" theme="green" :loading="saving" label="Save" @click="save" />
      </template>
    </Dialog>
  </div>
</template>
