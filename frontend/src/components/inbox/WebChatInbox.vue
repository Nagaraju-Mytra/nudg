<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { Avatar, Badge, Button, Dropdown, Select, TextInput, call, toast } from 'frappe-ui'
import { onDeskEvent } from '@/socket'

const props = defineProps<{
  conversationName?: string | null
}>()

function errMsg(err: unknown): string {
  return err instanceof Error ? err.message : String(err || 'Something went wrong.')
}

interface WebConversation {
  name: string
  inbox: string
  inbox_name?: string
  contact: string
  contact_name: string
  contact_email?: string
  status: 'Open' | 'Pending' | 'Snoozed' | 'Resolved'
  last_message_at?: string
  unread_count?: number
  csat_rating?: number
  linked_doctype?: string
  linked_document?: string
}

interface WebMessage {
  name: string
  content: string
  sent_or_received: 'Received' | 'Sent'
  sender_full_name: string
  creation: string
}

const statusFilter = ref<'all' | 'Open' | 'Pending' | 'Snoozed' | 'Resolved'>('Open')
const conversations = ref<WebConversation[]>([])
const selected = ref<string>('')
const thread = ref<{ conversation: WebConversation; contact: Record<string, any>; messages: WebMessage[] } | null>(null)
const replyText = ref('')
const sending = ref(false)
const loading = ref(true)

const statusOptions = [
  { value: 'all', label: 'All' },
  { value: 'Open', label: 'Open' },
  { value: 'Pending', label: 'Pending' },
  { value: 'Snoozed', label: 'Snoozed' },
  { value: 'Resolved', label: 'Resolved' },
]

async function createCrmRecord(targetDoctype: 'Lead' | 'Issue') {
  if (!selected.value) return
  try {
    const res = await call<{ linked_doctype: string; linked_document: string }>(
      'nudg.widget_api.create_linked_record',
      { conversation: selected.value, target_doctype: targetDoctype },
    )
    if (thread.value && res) {
      thread.value.conversation.linked_doctype = res.linked_doctype
      thread.value.conversation.linked_document = res.linked_document
    }
    toast.success(`${targetDoctype} ${res?.linked_document || ''} created.`)
  } catch (err) {
    toast.error(errMsg(err))
  }
}

const crmActionOptions = [
  { label: 'Create Lead', icon: 'lucide-user-plus', onClick: () => void createCrmRecord('Lead') },
  { label: 'Create Issue / Ticket', icon: 'lucide-ticket', onClick: () => void createCrmRecord('Issue') },
]

const activeConv = computed(() => thread.value?.conversation)

async function loadList() {
  loading.value = true
  try {
    conversations.value =
      (await call('nudg.widget_api.list_widget_conversations', { status: statusFilter.value })) || []
  } catch (err) {
    toast.error(errMsg(err))
  } finally {
    loading.value = false
  }
}

async function openThread(name: string) {
  selected.value = name
  try {
    thread.value = await call('nudg.widget_api.get_widget_thread', { conversation: name })
    const row = conversations.value.find((c) => c.name === name)
    if (row) row.unread_count = 0
    window.dispatchEvent(new CustomEvent('nudg:channels-updated'))
    scrollBottom()
  } catch (err) {
    toast.error(errMsg(err))
  }
}

async function sendReply() {
  const body = replyText.value.trim()
  if (!body || !selected.value) return
  sending.value = true
  try {
    const res = await call<{ message: WebMessage }>('nudg.widget_api.send_widget_reply', {
      conversation: selected.value,
      body,
    })
    replyText.value = ''
    if (thread.value && res?.message) {
      thread.value.messages.push(res.message)
    }
  } catch (err) {
    toast.error(errMsg(err))
  } finally {
    sending.value = false
  }
}

async function changeStatus(status: unknown) {
  const next = String(status || '')
  if (!selected.value || !next) return
  try {
    await call('nudg.widget_api.update_widget_conversation_status', {
      conversation: selected.value,
      status: next,
    })
    if (thread.value) thread.value.conversation.status = next as WebConversation['status']
    await loadList()
  } catch (err) {
    toast.error(errMsg(err))
  }
}

const threadBox = ref<HTMLElement | null>(null)
let timer: ReturnType<typeof setInterval> | undefined

function scrollBottom() {
  setTimeout(() => {
    if (threadBox.value) threadBox.value.scrollTop = threadBox.value.scrollHeight
  }, 20)
}

function formatTime(raw?: string) {
  if (!raw) return ''
  const dt = new Date(raw.replace(' ', 'T'))
  return Number.isNaN(dt.getTime()) ? '' : dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

onMounted(() => {
  if (props.conversationName) {
    void openThread(props.conversationName)
  } else {
    void loadList()
  }
  onDeskEvent('nudg_inbox', (payload: any) => {
    if (payload?.channel !== 'web_widget') return
    if (!props.conversationName) void loadList()
    if (payload.conversation && payload.conversation === selected.value) {
      void openThread(selected.value)
    }
  })
  timer = setInterval(() => {
    if (!props.conversationName) void loadList()
    if (selected.value) void openThread(selected.value)
  }, 3000)
})

watch(
  () => props.conversationName,
  (next) => {
    if (next) void openThread(next)
  },
)

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <div class="flex h-full min-w-0 flex-1 overflow-hidden bg-surface-gray-1">
    <aside v-if="!props.conversationName" class="w-80 shrink-0 border-r border-outline-gray-2 bg-surface-base flex flex-col">
      <div class="border-b border-outline-gray-2 p-3">
        <Select v-model="statusFilter" :options="statusOptions" @update:modelValue="loadList" />
      </div>
      <div class="flex-1 overflow-y-auto divide-y divide-outline-gray-1">
        <div v-if="loading && !conversations.length" class="p-4 text-sm text-ink-gray-5">Loading...</div>
        <div v-else-if="!conversations.length" class="p-6 text-center text-sm text-ink-gray-5">
          No website conversations yet.
        </div>
        <button
          v-for="row in conversations"
          :key="row.name"
          type="button"
          class="w-full px-3.5 py-3 text-left hover:bg-surface-gray-1 transition"
          :class="selected === row.name ? 'bg-surface-gray-1' : ''"
          @click="openThread(row.name)"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="truncate text-sm font-medium text-ink-gray-9">{{ row.contact_name }}</span>
            <Badge
              :theme="row.status === 'Open' ? 'green' : row.status === 'Resolved' ? 'gray' : 'amber'"
              variant="subtle"
              :label="row.status"
            />
          </div>
          <div class="mt-1 flex items-center justify-between text-xs text-ink-gray-5">
            <span class="truncate">{{ row.inbox_name || 'Web Widget' }}</span>
            <span v-if="row.unread_count" class="rounded-full bg-green-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
              {{ row.unread_count }}
            </span>
          </div>
        </button>
      </div>
    </aside>

    <main class="flex flex-1 flex-col min-w-0">
      <div v-if="!thread" class="grid flex-1 place-items-center text-sm text-ink-gray-5">
        Select a website conversation to view and reply.
      </div>
      <template v-else>
        <header class="flex items-center justify-between border-b border-outline-gray-2 bg-surface-base px-4 py-3">
          <div class="flex items-center gap-3 min-w-0">
            <Avatar :label="thread.contact.first_name || 'Visitor'" size="lg" />
            <div class="min-w-0">
              <div class="truncate font-semibold text-ink-gray-9">{{ thread.contact.first_name || 'Visitor' }}</div>
              <div class="truncate text-xs text-ink-gray-5">
                {{ [thread.contact.email_id, thread.contact.mobile_no, thread.contact.nudg_identifier].filter(Boolean).join(' · ') || 'Anonymous visitor' }}
              </div>
            </div>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <Badge
              v-if="activeConv?.linked_document"
              theme="blue"
              variant="subtle"
              :label="`${activeConv.linked_doctype}: ${activeConv.linked_document}`"
            />
            <Dropdown :options="crmActionOptions">
              <Button size="sm" variant="subtle" icon-left="lucide-plus" label="Create" />
            </Dropdown>
            <Badge v-if="activeConv?.csat_rating" theme="green" variant="subtle" :label="`CSAT: ${activeConv.csat_rating}/5`" />
            <Select
              :modelValue="activeConv?.status"
              :options="statusOptions.filter((o) => o.value !== 'all')"
              @update:modelValue="changeStatus"
            />
          </div>
        </header>

        <div ref="threadBox" class="flex-1 overflow-y-auto p-4 space-y-3">
          <div
            v-for="m in thread.messages"
            :key="m.name"
            class="flex flex-col max-w-lg"
            :class="m.sent_or_received === 'Sent' ? 'ml-auto items-end' : 'items-start'"
          >
            <span class="mb-1 text-[11px] text-ink-gray-5">
              {{ m.sender_full_name || (m.sent_or_received === 'Sent' ? 'Agent' : 'Visitor') }}
              <template v-if="formatTime(m.creation)"> · {{ formatTime(m.creation) }}</template>
            </span>
            <div
              class="rounded-xl px-3.5 py-2 text-sm shadow-xs"
              :class="m.sent_or_received === 'Sent' ? 'bg-green-600 text-white' : 'bg-surface-base border border-outline-gray-2 text-ink-gray-9'"
            >
              {{ m.content }}
            </div>
          </div>
        </div>

        <form class="flex items-center gap-2 border-t border-outline-gray-2 bg-surface-base p-3" @submit.prevent="sendReply">
          <TextInput
            v-model="replyText"
            type="text"
            placeholder="Reply to website visitor..."
            class="flex-1"
          />
          <Button type="submit" variant="solid" theme="green" icon-left="lucide-send" :loading="sending" label="Send" />
        </form>
      </template>
    </main>
  </div>
</template>
