<script setup lang="ts">
import { computed } from 'vue'
import { Avatar, Button, Dropdown, type DropdownOptions } from 'frappe-ui'
import { useSessionStore } from '@/stores/session'
import { sessionFullName, sessionUserImage } from '@/utils/frappeSession'

const props = withDefaults(defineProps<{
  side?: 'right' | 'bottom'
  workspace?: boolean
  connectWhatsapp?: boolean
}>(), { side: 'bottom' })
const emit = defineEmits<{
  profile: []
  shortcuts: []
  connect: []
}>()

const session = useSessionStore()
const fullName = computed(() => sessionFullName() || session.user || 'Local preview')
const userImage = computed(() => sessionUserImage() || undefined)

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
          if (props.workspace) emit('profile')
          else window.location.assign('/me')
        },
      },
      ...(props.workspace ? [{
        label: 'Keyboard shortcuts',
        icon: 'lucide-keyboard',
        onClick: () => emit('shortcuts'),
      }] : []),
      ...(props.connectWhatsapp ? [{
        label: 'Connect WhatsApp',
        icon: 'lucide-plus-circle',
        onClick: () => emit('connect'),
      }] : []),
    ],
  },
  ...(session.isLive ? [{
    group: 'Session',
    hideLabel: true,
    options: [{
      label: 'Log out',
      icon: 'lucide-log-out',
      theme: 'red' as const,
      onClick: () => window.location.assign('/logout'),
    }],
  }] : []),
])
</script>

<template>
  <Dropdown :options="menuOptions" :side="side" align="end">
    <template #trigger>
      <Button
        variant="ghost"
        size="lg"
        class="!size-10 !rounded-full !p-0"
        :aria-label="`Profile menu for ${fullName}`"
        :title="fullName"
      >
        <Avatar :label="fullName" :image="userImage" size="lg" />
      </Button>
    </template>
  </Dropdown>
</template>
