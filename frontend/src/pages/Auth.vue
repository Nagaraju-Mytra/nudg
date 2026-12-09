<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Button, FormControl, call } from 'frappe-ui'
import logoUrl from '@/assets/logo.svg'
import { errorText } from '@/utils/errors'

const busy = ref(false)
const error = ref('')

const countries = ref<string[]>([])
const currencies = ref<string[]>([])

const form = ref({
  company_name: '',
  country: 'India',
  currency: 'INR',
  timezone: typeof Intl !== 'undefined' ? Intl.DateTimeFormat().resolvedOptions().timeZone || '' : '',
  industry: '',
})

const countryOptions = computed(() =>
  (countries.value.length ? countries.value : ['India', 'United States', 'United Kingdom', 'United Arab Emirates', 'Singapore']).map(
    (name) => ({ label: name, value: name }),
  ),
)

const currencyOptions = computed(() =>
  (currencies.value.length ? currencies.value : ['INR', 'USD', 'EUR', 'GBP', 'AED', 'SGD']).map((name) => ({
    label: name,
    value: name,
  })),
)

onMounted(async () => {
  try {
    const res = (await call('nudg.api.get_company_setup_options')) as {
      countries?: string[]
      currencies?: string[]
    }
    if (Array.isArray(res?.countries) && res.countries.length) countries.value = res.countries
    if (Array.isArray(res?.currencies) && res.currencies.length) currencies.value = res.currencies
  } catch {
    /* fallback lists remain usable */
  }
})

async function submitCompany() {
  error.value = ''
  if (!form.value.company_name.trim()) {
    error.value = 'Organization name is required.'
    return
  }

  busy.value = true
  try {
    await call('nudg.api.create_company', {
      company_name: form.value.company_name.trim(),
      country: form.value.country,
      currency: form.value.currency,
      timezone: form.value.timezone.trim(),
      industry: form.value.industry.trim(),
    })
    window.location.href = '/nudg'
  } catch (caught) {
    error.value = errorText(caught, 'Could not complete organization setup.')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="grid min-h-screen grid-cols-1 bg-surface-white lg:grid-cols-2">
    <!-- Left: Nudg Intro (desktop) -->
    <div class="bg-nudg-dark-hero hidden flex-col justify-between px-8 py-10 lg:flex lg:px-14 lg:py-14">
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-3">
          <img :src="logoUrl" alt="Nudg" class="h-8 w-8 rounded-lg" />
          <span class="text-lg font-semibold tracking-tight text-white">Nudg</span>
        </div>
        <span class="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] font-medium text-nudg-dark-muted">
          <span class="bg-nudg-accent h-1.5 w-1.5 animate-pulse rounded-full" />
          Organization Setup
        </span>
      </div>

      <div class="my-12 max-w-md space-y-6">
        <div class="space-y-3">
          <p class="text-nudg-accent text-xs font-medium uppercase tracking-widest">
            Workspace Onboarding
          </p>
          <h1 class="text-3xl font-semibold leading-tight tracking-tight text-white sm:text-4xl">
            Tell us about your organization.
          </h1>
          <p class="text-nudg-dark-muted text-sm leading-relaxed">
            Your company workspace keeps all WhatsApp Business numbers, Website Live Chat widgets, templates, and team
            permissions isolated in one place.
          </p>
        </div>

        <ul class="text-nudg-dark-muted space-y-3 text-sm">
          <li class="flex items-start gap-2.5">
            <span class="bg-nudg-accent mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full" />
            <span>Multi-account WhatsApp &amp; Web Chat inbox with per-company isolation.</span>
          </li>
          <li class="flex items-start gap-2.5">
            <span class="bg-nudg-accent mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full" />
            <span>Two-way Meta Commerce catalogs, template studio, and interactive Flows.</span>
          </li>
        </ul>
      </div>

      <p class="text-nudg-dark-subtle text-xs">
        Powered by Frappe Framework
      </p>
    </div>

    <!-- Right: Post-Signup Organization Setup -->
    <div class="bg-nudg-hero flex items-center justify-center px-6 py-10 sm:px-12">
      <div class="nudg-fade-up w-full max-w-md space-y-6 rounded-2xl border border-outline-gray-2 bg-surface-white p-7 shadow-sm">
        <div class="flex items-center gap-2.5 lg:hidden">
          <img :src="logoUrl" alt="Nudg" class="h-7 w-7 rounded-lg" />
          <span class="text-base font-semibold tracking-tight text-ink-gray-9">Nudg</span>
        </div>

        <div class="space-y-1">
          <h2 class="text-2xl font-semibold text-ink-gray-9">Set up your organization</h2>
          <p class="text-sm text-ink-gray-6">
            Add your company details before connecting WhatsApp numbers or chat widgets.
          </p>
        </div>

        <div
          v-if="error"
          class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
        >
          {{ error }}
        </div>

        <form class="space-y-4" @submit.prevent="submitCompany">
          <FormControl
            v-model="form.company_name"
            type="text"
            label="Company name"
            placeholder="Acme Commerce"
            required
          />
          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <FormControl
              v-model="form.country"
              type="select"
              label="Country"
              :options="countryOptions"
            />
            <FormControl
              v-model="form.currency"
              type="select"
              label="Currency"
              :options="currencyOptions"
            />
          </div>
          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <FormControl
              v-model="form.timezone"
              type="text"
              label="Timezone"
              placeholder="Asia/Kolkata"
            />
            <FormControl
              v-model="form.industry"
              type="text"
              label="Industry"
              placeholder="Retail / SaaS"
            />
          </div>

          <Button
            variant="solid"
            theme="green"
            class="w-full"
            size="md"
            label="Create organization"
            :loading="busy"
            @click="submitCompany"
          />
        </form>
      </div>
    </div>
  </div>
</template>
