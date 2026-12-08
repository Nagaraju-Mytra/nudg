<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Badge, Button, Checkbox, Dialog, FormControl, Select, call, toast } from 'frappe-ui'

function errMsg(err: unknown): string {
  return err instanceof Error ? err.message : String(err || 'Something went wrong.')
}

interface WidgetInbox {
  name: string
  inbox_name: string
  status: string
  website_token: string
  widget_color: string
  welcome_title: string
  welcome_tagline: string
  allowed_domains: string
  pre_chat_enabled: number
  enable_ai_bot: number
  ai_chatbot?: string
  whatsapp_fallback_account?: string
  external_site?: string
  auto_embed_on_site: number
}

const inboxes = ref<WidgetInbox[]>([])
const externalSites = ref<Array<{ label: string; value: string }>>([])
const loading = ref(true)
const dialogOpen = ref(false)
const saving = ref(false)
const identityOpen = ref<Record<string, boolean>>({})
const hmacSecrets = ref<Record<string, string>>({})

const form = ref({
  name: '',
  inbox_name: '',
  status: 'Active',
  widget_color: '#16a34a',
  welcome_title: '',
  welcome_tagline: 'Ask us anything. We typically reply in a few minutes.',
  allowed_domains: '',
  pre_chat_enabled: true,
  enable_ai_bot: false,
  ai_chatbot: '',
  whatsapp_fallback_account: '',
  external_site: '',
  auto_embed_on_site: false,
})

async function load() {
  loading.value = true
  try {
    const [rows, sites] = await Promise.all([
      call<WidgetInbox[]>('nudg.widget_api.list_widget_inboxes'),
      call<Array<{ name: string; site_name: string }>>('nudg.widget_api.list_external_sites').catch(() => []),
    ])
    inboxes.value = rows || []
    externalSites.value = [
      { label: 'None (Local)', value: '' },
      ...(sites || []).map((s) => ({ label: s.site_name || s.name, value: s.name })),
    ]
  } catch (err) {
    toast.error(errMsg(err))
  } finally {
    loading.value = false
  }
}

function openNew() {
  form.value = {
    name: '',
    inbox_name: '',
    status: 'Active',
    widget_color: '#16a34a',
    welcome_title: '',
    welcome_tagline: 'Ask us anything. We typically reply in a few minutes.',
    allowed_domains: '',
    pre_chat_enabled: true,
    enable_ai_bot: false,
    ai_chatbot: '',
    whatsapp_fallback_account: '',
    external_site: '',
    auto_embed_on_site: false,
  }
  dialogOpen.value = true
}

function openEdit(row: WidgetInbox) {
  form.value = {
    name: row.name,
    inbox_name: row.inbox_name,
    status: row.status || 'Active',
    widget_color: row.widget_color || '#16a34a',
    welcome_title: row.welcome_title || row.inbox_name,
    welcome_tagline: row.welcome_tagline || '',
    allowed_domains: row.allowed_domains || '',
    pre_chat_enabled: Boolean(row.pre_chat_enabled),
    enable_ai_bot: Boolean(row.enable_ai_bot),
    ai_chatbot: row.ai_chatbot || '',
    whatsapp_fallback_account: row.whatsapp_fallback_account || '',
    external_site: row.external_site || '',
    auto_embed_on_site: Boolean(row.auto_embed_on_site),
  }
  dialogOpen.value = true
}

async function save() {
  if (!form.value.inbox_name.trim()) {
    toast.error('Enter an inbox name.')
    return
  }
  saving.value = true
  try {
    await call('nudg.widget_api.save_widget_inbox', {
      name: form.value.name || undefined,
      inbox_name: form.value.inbox_name.trim(),
      status: form.value.status,
      widget_color: form.value.widget_color,
      welcome_title: form.value.welcome_title.trim() || form.value.inbox_name.trim(),
      welcome_tagline: form.value.welcome_tagline.trim(),
      allowed_domains: form.value.allowed_domains.trim(),
      pre_chat_enabled: form.value.pre_chat_enabled ? 1 : 0,
      enable_ai_bot: form.value.enable_ai_bot ? 1 : 0,
      ai_chatbot: form.value.ai_chatbot.trim() || undefined,
      whatsapp_fallback_account: form.value.whatsapp_fallback_account.trim() || undefined,
      external_site: form.value.external_site || undefined,
      auto_embed_on_site: form.value.auto_embed_on_site ? 1 : 0,
    })
    dialogOpen.value = false
    toast.success('Website Live Chat saved.')
    await load()
  } catch (err) {
    toast.error(errMsg(err))
  } finally {
    saving.value = false
  }
}

function snippetFor(token: string) {
  const origin = typeof window !== 'undefined' ? window.location.origin : ''
  return `<script>\n  window.nudgSettings = { websiteToken: "${token}" };\n<\/script>\n<script src="${origin}/assets/nudg/js/sdk.js" async><\/script>`
}

async function copySnippet(token: string) {
  try {
    await navigator.clipboard.writeText(snippetFor(token))
    toast.success('Embed snippet copied.')
  } catch {
    toast.error('Could not copy snippet.')
  }
}

async function revealHmacSecret(inboxName: string) {
  try {
    const res = await call<{ hmac_secret: string }>('nudg.widget_api.get_widget_hmac_secret', {
      inbox: inboxName,
    })
    hmacSecrets.value[inboxName] = res?.hmac_secret || ''
  } catch (err) {
    toast.error(errMsg(err))
  }
}

async function copyText(text: string, label: string) {
  try {
    await navigator.clipboard.writeText(text)
    toast.success(`${label} copied.`)
  } catch {
    toast.error(`Could not copy ${label.toLowerCase()}.`)
  }
}

function setUserSnippet() {
  return `window.nudgSDK.setUser(user.id, {\n  name: user.name,\n  email: user.email,\n  phone: user.phone,\n  identifier_hash: user.hmac_hash, // optional: HMAC-SHA256(hmac_secret, user.id)\n});`
}

onMounted(load)
</script>

<template>
  <div class="mx-auto max-w-4xl space-y-4 p-6">
    <div class="flex items-center justify-between">
      <div>
        <h2 class="text-base font-semibold text-ink-gray-9">Website Live Chat</h2>
        <p class="text-xs text-ink-gray-6">
          Embed a live chat widget on your website or Frappe portal to turn visitors into customers.
        </p>
      </div>
      <Button variant="solid" theme="green" icon-left="lucide-plus" label="New Web Widget" @click="openNew" />
    </div>

    <div v-if="loading" class="text-sm text-ink-gray-5">Loading widgets...</div>

    <div v-else-if="!inboxes.length" class="rounded-xl border border-outline-gray-2 bg-surface-white p-6 text-center text-sm text-ink-gray-6">
      No website live chat widgets yet. Create one to get your embed snippet.
    </div>

    <div v-else class="space-y-3">
      <div
        v-for="row in inboxes"
        :key="row.name"
        class="rounded-xl border border-outline-gray-2 bg-surface-white p-4 space-y-3"
      >
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2.5">
            <span class="h-3 w-3 rounded-full" :style="{ backgroundColor: row.widget_color || '#16a34a' }" />
            <span class="font-medium text-ink-gray-9">{{ row.inbox_name }}</span>
            <Badge :theme="row.status === 'Active' ? 'green' : 'gray'" variant="subtle" :label="row.status" />
          </div>
          <div class="flex items-center gap-2">
            <Button size="sm" variant="ghost" icon-left="lucide-external-link" label="Desk" :href="`/app/nudg-inbox/${encodeURIComponent(row.name)}`" />
            <Button size="sm" variant="subtle" label="Copy Script" icon-left="lucide-copy" @click="copySnippet(row.website_token)" />
            <Button size="sm" variant="ghost" label="Edit" @click="openEdit(row)" />
          </div>
        </div>
        <pre class="overflow-x-auto rounded-lg bg-surface-gray-1 p-3 text-xs text-ink-gray-8">{{ snippetFor(row.website_token) }}</pre>

        <div class="border-t border-outline-gray-1 pt-2">
          <Button
            size="sm"
            variant="ghost"
            :icon-right="identityOpen[row.name] ? 'lucide-chevron-up' : 'lucide-chevron-down'"
            label="Logged-In User Identity (Optional setUser + HMAC)"
            @click="identityOpen[row.name] = !identityOpen[row.name]"
          />
          <div v-if="identityOpen[row.name]" class="mt-2 space-y-2.5 rounded-lg bg-surface-gray-1 p-3 text-xs text-ink-gray-7">
            <p>
              If your website has logged-in users, call <code class="font-mono">window.nudgSDK.setUser(...)</code> to skip the Name &amp; Email prompt.
              To prevent impersonation, sign <code class="font-mono">user.id</code> on your server using this inbox's HMAC secret.
            </p>
            <div class="flex flex-wrap items-center gap-2">
              <Button
                v-if="!hmacSecrets[row.name]"
                size="sm"
                variant="subtle"
                icon-left="lucide-key-round"
                label="Reveal HMAC Secret"
                @click="revealHmacSecret(row.name)"
              />
              <template v-else>
                <code class="rounded bg-surface-white px-2 py-1 font-mono text-ink-gray-9 border border-outline-gray-2">{{ hmacSecrets[row.name] }}</code>
                <Button
                  size="sm"
                  variant="subtle"
                  icon-left="lucide-copy"
                  label="Copy Secret"
                  @click="copyText(hmacSecrets[row.name], 'HMAC Secret')"
                />
              </template>
              <Button
                size="sm"
                variant="subtle"
                icon-left="lucide-copy"
                label="Copy setUser Snippet"
                @click="copyText(setUserSnippet(), 'setUser snippet')"
              />
            </div>
            <pre class="overflow-x-auto rounded bg-surface-white p-2.5 text-[11px] text-ink-gray-8 border border-outline-gray-2">{{ setUserSnippet() }}</pre>
          </div>
        </div>
      </div>
    </div>

    <Dialog v-model="dialogOpen" :title="form.name ? 'Edit Web Widget' : 'New Web Widget'">
      <div class="space-y-3">
        <div class="grid grid-cols-2 gap-2">
          <FormControl label="Inbox Name" v-model="form.inbox_name" placeholder="Acme Website Support" />
          <div class="space-y-1">
            <label class="block text-xs font-medium text-ink-gray-7">Status</label>
            <Select v-model="form.status" :options="[{ label: 'Active', value: 'Active' }, { label: 'Disabled', value: 'Disabled' }]" />
          </div>
        </div>
        <FormControl label="Welcome Title" v-model="form.welcome_title" placeholder="Chat with us" />
        <FormControl label="Welcome Tagline" v-model="form.welcome_tagline" />
        <div class="grid grid-cols-2 gap-2">
          <div class="space-y-1">
            <label class="block text-xs font-medium text-ink-gray-7">Widget Color</label>
            <input type="color" v-model="form.widget_color" class="h-9 w-16 cursor-pointer rounded border border-outline-gray-3 bg-surface-white p-0.5" />
          </div>
          <div class="space-y-1">
            <label class="block text-xs font-medium text-ink-gray-7">External Site (Lead / Issue)</label>
            <Select v-model="form.external_site" :options="externalSites" />
          </div>
        </div>
        <FormControl label="Allowed Domains (optional, one per line)" type="textarea" v-model="form.allowed_domains" placeholder="acme.com" />
        <div class="grid grid-cols-2 gap-2">
          <FormControl label="WhatsApp Fallback Account" v-model="form.whatsapp_fallback_account" placeholder="WA Account name" />
          <FormControl label="AI Chatbot (WA Chatbot)" v-model="form.ai_chatbot" placeholder="WA Chatbot name" />
        </div>
        <Checkbox v-model="form.pre_chat_enabled" label="Ask Name & Email before chat" />
        <Checkbox v-model="form.enable_ai_bot" label="Enable AI Bot First-Responder" />
        <Checkbox v-model="form.auto_embed_on_site" label="Auto-embed on this Frappe site's web pages" />
      </div>
      <template #actions>
        <Button label="Cancel" @click="dialogOpen = false" />
        <Button variant="solid" theme="green" :loading="saving" label="Save" @click="save" />
      </template>
    </Dialog>
  </div>
</template>
