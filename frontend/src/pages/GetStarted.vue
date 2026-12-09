<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Badge, Button, Checkbox, FormControl, call, toast } from 'frappe-ui'
import EmbeddedSignup from '@/components/EmbeddedSignup.vue'
import ManualConnectDialog from '@/components/ManualConnectDialog.vue'
import Stepper, { type StepperStep } from '@/components/Stepper.vue'
import { useDesk } from '@/stores/desk'
import { refreshWorkspaceChannels } from '@/stores/channels'
import { errorText } from '@/utils/errors'
import { sessionFullName } from '@/utils/frappeSession'

type ServiceId = 'whatsapp' | 'web_widget' | 'external_site'

const router = useRouter()
const desk = useDesk()
const fullName = computed(() => sessionFullName() || 'there')
const firstName = computed(() => fullName.value.split(/\s+/)[0] || fullName.value)
const activeCompany = computed(() => (Array.isArray(window.companies) && window.companies[0]) || '')

const selectedService = ref<ServiceId | null>(null)
const manualWhatsAppOpen = ref(false)
const saving = ref(false)

const completed = ref<{
  service: ServiceId
  label: string
  embedCode?: string
} | null>(null)

const widgetForm = ref({
  inbox_name: '',
  widget_color: '#16a34a',
  welcome_title: '',
  welcome_tagline: 'Ask us anything. We typically reply in a few minutes.',
  allowed_domains: '',
  pre_chat_enabled: true,
})

const siteForm = ref({
  site_name: '',
  site_url: '',
  api_key: '',
  api_secret: '',
})

const stepperSteps: StepperStep[] = [
  { title: 'Choose Channel' },
  { title: 'Configure' },
  { title: 'Start Messaging' },
]

const metaChannels = [
  {
    id: 'whatsapp',
    name: 'WhatsApp Business',
    description: 'Official Cloud API for inbox, templates, catalogs, and flows',
    ready: true,
  },
  {
    id: 'instagram',
    name: 'Instagram Direct',
    description: 'Reply to Instagram DMs and story mentions from Nudg',
    ready: false,
  },
  {
    id: 'messenger',
    name: 'Facebook Messenger',
    description: 'Connect your Facebook Page inbox to Nudg',
    ready: false,
  },
]

const serviceTitles: Record<ServiceId, string> = {
  whatsapp: 'Meta Messaging · WhatsApp Business',
  web_widget: 'Website Live Chat',
  external_site: 'External Site / ERPNext Sync',
}

const stepNumber = computed(() => {
  if (completed.value) return 3
  if (selectedService.value) return 2
  return 1
})

async function notifyChannelsUpdated() {
  await refreshWorkspaceChannels()
  window.dispatchEvent(new CustomEvent('nudg:channels-updated'))
}

async function onWhatsAppConnected() {
  await desk.refresh()
  await notifyChannelsUpdated()
  completed.value = {
    service: 'whatsapp',
    label: 'WhatsApp Business account connected',
  }
}

async function createWebWidget() {
  const inboxName = widgetForm.value.inbox_name.trim()
  if (!inboxName) {
    toast.error('Widget name is required.')
    return
  }
  saving.value = true
  try {
    const saved = (await call('nudg.widget_api.save_widget_inbox', {
      inbox_name: inboxName,
      widget_color: widgetForm.value.widget_color || '#16a34a',
      welcome_title: widgetForm.value.welcome_title.trim() || inboxName,
      welcome_tagline: widgetForm.value.welcome_tagline.trim(),
      allowed_domains: widgetForm.value.allowed_domains.trim(),
      pre_chat_enabled: widgetForm.value.pre_chat_enabled ? 1 : 0,
      status: 'Active',
    })) as { website_token?: string; inbox_name?: string }
    await desk.refresh()
    await notifyChannelsUpdated()
    const token = saved?.website_token || ''
    const origin = typeof window !== 'undefined' ? window.location.origin : ''
    const embedCode = token
      ? `<script>\n  window.nudgSettings = { websiteToken: "${token}", baseUrl: "${origin}" };\n<\/script>\n<script src="${origin}/assets/nudg/js/sdk.js" async><\/script>`
      : ''
    completed.value = {
      service: 'web_widget',
      label: saved?.inbox_name || inboxName,
      embedCode,
    }
    toast.success('Website Live Chat widget created.')
  } catch (caught) {
    toast.error(errorText(caught, 'Could not create Website Live Chat widget.'))
  } finally {
    saving.value = false
  }
}

async function connectExternalSite() {
  const siteName = siteForm.value.site_name.trim()
  const siteUrl = siteForm.value.site_url.trim()
  if (!siteName || !siteUrl) {
    toast.error('Site Name and Site URL are required.')
    return
  }
  saving.value = true
  try {
    await call('nudg.widget_api.save_external_site', {
      site_name: siteName,
      site_url: siteUrl,
      status: 'Pending',
      api_key: siteForm.value.api_key.trim(),
      api_secret: siteForm.value.api_secret.trim() || undefined,
      channels: [],
    })
    await desk.refresh()
    await notifyChannelsUpdated()
    completed.value = {
      service: 'external_site',
      label: siteName,
    }
    toast.success('External site connected.')
  } catch (caught) {
    toast.error(errorText(caught, 'Could not connect external site.'))
  } finally {
    saving.value = false
  }
}

async function copyEmbedCode() {
  if (!completed.value?.embedCode) return
  try {
    await navigator.clipboard.writeText(completed.value.embedCode)
    toast.success('Embed snippet copied to clipboard.')
  } catch {
    toast.error('Could not copy to clipboard.')
  }
}

function resetFlow() {
  completed.value = null
  selectedService.value = null
}

function goToWorkspace() {
  if (completed.value?.service === 'external_site') {
    void router.push('/external-sites')
    return
  }
  void router.push('/conversations')
}
</script>

<template>
  <div class="bg-nudg-hero h-full overflow-y-auto px-5 py-10 sm:px-10 sm:py-14">
    <div class="nudg-fade-up mx-auto max-w-4xl space-y-10">
      <!-- Step 1: Centered All-White Welcome Hero -->
      <section v-if="!selectedService && !completed" class="mx-auto max-w-2xl space-y-4 text-center">
        <div v-if="activeCompany" class="flex justify-center">
          <Badge :label="activeCompany" theme="blue" variant="subtle" size="md" />
        </div>

        <h1 class="text-3xl font-semibold tracking-tight text-ink-gray-9 sm:text-4xl">
          Welcome to Nudg, {{ firstName }}
        </h1>

        <p class="text-base leading-relaxed text-ink-gray-6">
          Configure a messaging channel below to unlock your team inbox, customer conversations, and workspace tools.
        </p>

        <div class="pt-3">
          <Stepper :steps="stepperSteps" :current-step="stepNumber" />
        </div>
      </section>

      <!-- Step 2 / 3 Header + Stepper -->
      <div v-else class="space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-4">
          <div class="space-y-1">
            <h1 class="text-2xl font-semibold tracking-tight text-ink-gray-9">
              {{ completed ? 'Your channel is ready' : serviceTitles[selectedService!] }}
            </h1>
            <p class="text-sm text-ink-gray-6">
              {{
                completed
                  ? 'Jump straight into your live workspace or add another communication channel.'
                  : 'Complete the configuration below to activate this channel in your workspace.'
              }}
            </p>
          </div>
          <Stepper :steps="stepperSteps" :current-step="stepNumber" class="w-auto" />
        </div>
      </div>

      <!-- Step 1: 2 Primary Channel Cards + 1 Optional Add-on Strip -->
      <div v-if="!selectedService && !completed" class="space-y-5">
        <div class="grid grid-cols-1 gap-5 md:grid-cols-2">
          <!-- Card 1: Unified Meta Messaging -->
          <div class="group flex flex-col justify-between rounded-2xl border border-outline-gray-2 bg-surface-white p-6 transition duration-200 hover:-translate-y-0.5 hover:border-outline-gray-3 hover:shadow-md">
            <div class="space-y-4">
              <div class="flex items-start justify-between gap-3">
                <div class="flex items-center gap-3">
                  <div class="flex h-9 w-9 items-center justify-center rounded-lg border border-outline-gray-2 bg-surface-white text-ink-gray-8">
                    <span class="lucide-message-circle size-4" />
                  </div>
                  <div>
                    <h2 class="text-base font-semibold text-ink-gray-9">Meta Messaging</h2>
                    <p class="text-xs text-ink-gray-5">WhatsApp, Instagram &amp; Messenger</p>
                  </div>
                </div>
                <Badge label="Meta Cloud" theme="gray" variant="subtle" size="sm" />
              </div>

              <div class="divide-y divide-outline-gray-1 rounded-lg border border-outline-gray-2">
                <div
                  v-for="ch in metaChannels"
                  :key="ch.id"
                  class="flex items-center justify-between gap-3 px-3.5 py-2.5"
                >
                  <div class="min-w-0">
                    <p class="text-xs font-medium text-ink-gray-9">{{ ch.name }}</p>
                    <p class="truncate text-[11px] text-ink-gray-5">{{ ch.description }}</p>
                  </div>
                  <Badge
                    v-if="ch.ready"
                    label="Ready"
                    theme="green"
                    variant="subtle"
                    size="sm"
                  />
                  <Badge
                    v-else
                    label="Coming soon"
                    theme="gray"
                    variant="subtle"
                    size="sm"
                  />
                </div>
              </div>
            </div>

            <Button
              variant="solid"
              theme="green"
              class="mt-5 w-full"
              label="Configure WhatsApp"
              icon-right="lucide-arrow-right"
              @click="selectedService = 'whatsapp'"
            />
          </div>

          <!-- Card 2: Website Live Chat -->
          <div class="group flex flex-col justify-between rounded-2xl border border-outline-gray-2 bg-surface-white p-6 transition duration-200 hover:-translate-y-0.5 hover:border-outline-gray-3 hover:shadow-md">
            <div class="space-y-4">
              <div class="flex items-start justify-between gap-3">
                <div class="flex items-center gap-3">
                  <div class="flex h-9 w-9 items-center justify-center rounded-lg border border-outline-gray-2 bg-surface-white text-ink-gray-8">
                    <span class="lucide-globe size-4" />
                  </div>
                  <div>
                    <h2 class="text-base font-semibold text-ink-gray-9">Website Live Chat</h2>
                    <p class="text-xs text-ink-gray-5">Embeddable Web Widget</p>
                  </div>
                </div>
                <Badge label="Web Widget" theme="gray" variant="subtle" size="sm" />
              </div>

              <p class="text-sm leading-relaxed text-ink-gray-6">
                Launch a clean, customizable chat widget on your website or storefront. Visitors start conversations
                that land straight in your Nudg inbox with zero WhatsApp dependency.
              </p>

              <ul class="space-y-2 text-xs text-ink-gray-6">
                <li class="flex items-center gap-2">
                  <span class="lucide-check size-3.5 text-ink-gray-7" />
                  <span>Custom brand color, welcome title, and pre-chat form</span>
                </li>
                <li class="flex items-center gap-2">
                  <span class="lucide-check size-3.5 text-ink-gray-7" />
                  <span>Instant one-line &lt;script&gt; embed snippet</span>
                </li>
                <li class="flex items-center gap-2">
                  <span class="lucide-check size-3.5 text-ink-gray-7" />
                  <span>Domain allowlist and HMAC identity verification</span>
                </li>
              </ul>
            </div>

            <Button
              variant="outline"
              class="mt-5 w-full"
              label="Create Web Widget"
              icon-right="lucide-arrow-right"
              @click="selectedService = 'web_widget'"
            />
          </div>
        </div>

        <!-- Optional Add-on Strip: External Site / ERPNext -->
        <div class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-outline-gray-2 bg-surface-gray-1/60 px-5 py-3.5">
          <div class="flex items-center gap-3">
            <div class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-outline-gray-2 bg-surface-white text-ink-gray-7">
              <span class="lucide-plug size-4" />
            </div>
            <div>
              <p class="text-xs font-medium text-ink-gray-9">
                Optional Add-on · External Site / ERPNext Sync
              </p>
              <p class="text-xs text-ink-gray-5">
                Already running ERPNext or Frappe? Link your site to sync contacts, orders, and channels.
              </p>
            </div>
          </div>
          <Button
            variant="subtle"
            size="sm"
            label="Connect site"
            icon-right="lucide-arrow-right"
            @click="selectedService = 'external_site'"
          />
        </div>
      </div>

      <!-- Step 2: End-to-End Service Setup -->
      <div v-else-if="selectedService && !completed" class="rounded-xl border border-outline-gray-2 bg-surface-white p-6">
        <div class="mb-5 flex items-center justify-between border-b border-outline-gray-1 pb-4">
          <Button
            variant="subtle"
            size="sm"
            icon-left="lucide-arrow-left"
            label="All channels"
            @click="selectedService = null"
          />
          <Badge
            :label="selectedService === 'whatsapp' ? 'Meta Cloud' : selectedService === 'web_widget' ? 'Web Widget' : 'Add-on'"
            theme="gray"
            variant="subtle"
          />
        </div>

        <!-- WhatsApp Setup -->
        <div v-if="selectedService === 'whatsapp'" class="space-y-4">
          <EmbeddedSignup @connected="onWhatsAppConnected" @manual="manualWhatsAppOpen = true" />
          <div class="flex items-center justify-between rounded-lg border border-outline-gray-2 bg-surface-gray-1 px-4 py-3 text-xs text-ink-gray-7">
            <span>Prefer to enter your Meta Phone Number ID and permanent Access Token manually?</span>
            <Button
              variant="outline"
              size="sm"
              label="Manual Cloud API setup"
              @click="manualWhatsAppOpen = true"
            />
          </div>
          <ManualConnectDialog v-model="manualWhatsAppOpen" @connected="onWhatsAppConnected" />
        </div>

        <!-- Website Live Chat Setup -->
        <form v-else-if="selectedService === 'web_widget'" class="space-y-4" @submit.prevent="createWebWidget">
          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormControl
              v-model="widgetForm.inbox_name"
              type="text"
              label="Widget / Inbox name"
              placeholder="Support Chat"
              required
            />
            <div>
              <label class="mb-1.5 block text-xs font-medium text-ink-gray-7">Brand color</label>
              <div class="flex items-center gap-2">
                <input
                  v-model="widgetForm.widget_color"
                  type="color"
                  class="h-8 w-10 cursor-pointer rounded border border-outline-gray-2 bg-surface-white p-0.5"
                />
                <FormControl v-model="widgetForm.widget_color" type="text" class="flex-1" />
              </div>
            </div>
          </div>

          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormControl
              v-model="widgetForm.welcome_title"
              type="text"
              label="Welcome title"
              placeholder="Hi there! 👋"
            />
            <FormControl
              v-model="widgetForm.allowed_domains"
              type="text"
              label="Allowed domains (optional)"
              placeholder="https://example.com, https://app.example.com"
            />
          </div>

          <FormControl
            v-model="widgetForm.welcome_tagline"
            type="textarea"
            label="Welcome tagline"
            :rows="2"
          />

          <label class="flex items-center gap-2 text-sm text-ink-gray-8">
            <Checkbox v-model="widgetForm.pre_chat_enabled" />
            <span>Ask visitor name &amp; email before starting chat</span>
          </label>

          <div class="flex justify-end gap-2 pt-2">
            <Button variant="subtle" label="Back" @click="selectedService = null" />
            <Button
              variant="solid"
              theme="green"
              label="Create Website Widget"
              loading-text="Creating…"
              :loading="saving"
              @click="createWebWidget"
            />
          </div>
        </form>

        <!-- External Site Setup -->
        <form v-else-if="selectedService === 'external_site'" class="space-y-4" @submit.prevent="connectExternalSite">
          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormControl
              v-model="siteForm.site_name"
              type="text"
              label="Site name"
              placeholder="My ERPNext Store"
              required
            />
            <FormControl
              v-model="siteForm.site_url"
              type="text"
              label="Site URL"
              placeholder="https://erp.example.com"
              required
            />
          </div>
          <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormControl
              v-model="siteForm.api_key"
              type="text"
              label="API Key (optional)"
              placeholder="Frappe REST API Key"
            />
            <FormControl
              v-model="siteForm.api_secret"
              type="password"
              label="API Secret (optional)"
              placeholder="Frappe REST API Secret"
            />
          </div>
          <div class="flex justify-end gap-2 pt-2">
            <Button variant="subtle" label="Back" @click="selectedService = null" />
            <Button
              variant="solid"
              theme="green"
              label="Connect External Site"
              loading-text="Connecting…"
              :loading="saving"
              @click="connectExternalSite"
            />
          </div>
        </form>
      </div>

      <!-- Step 3: Completion + Redirect to Workspace -->
      <div v-else-if="completed" class="space-y-5 rounded-xl border border-emerald-200 bg-surface-white p-6">
        <div class="flex items-start gap-3">
          <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
            <span class="lucide-check size-5" />
          </div>
          <div class="space-y-1">
            <h2 class="text-base font-semibold text-ink-gray-9">{{ completed.label }}</h2>
            <p class="text-sm text-ink-gray-6">
              Your channel is active and ready. Open your workspace to start receiving and replying to conversations.
            </p>
          </div>
        </div>

        <div v-if="completed.embedCode" class="space-y-2 rounded-lg border border-outline-gray-2 bg-surface-gray-1 p-4">
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-ink-gray-7">Paste this snippet before &lt;/body&gt; on your website</span>
            <Button variant="outline" size="sm" icon-left="lucide-copy" label="Copy snippet" @click="copyEmbedCode" />
          </div>
          <pre class="overflow-x-auto rounded bg-surface-white p-3 text-xs text-ink-gray-8">{{ completed.embedCode }}</pre>
        </div>

        <div class="flex flex-wrap justify-end gap-2">
          <Button variant="subtle" label="Connect another channel" @click="resetFlow" />
          <Button
            variant="solid"
            theme="green"
            label="Go to Workspace"
            icon-right="lucide-arrow-right"
            @click="goToWorkspace"
          />
        </div>
      </div>
    </div>
  </div>
</template>
