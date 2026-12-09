<script setup>
import { computed } from 'vue'
import ConfirmButton from './ConfirmButton.vue'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const props = defineProps({ stage: String })
defineEmits(['act'])

const session = useSession()
// Which buttons make sense at which stage, for the role of the person signed in.
// The Python engine still decides what is allowed.
const reviewable = computed(() => ['expert_draft', 'returned', 'test_draft', 'ai_draft'].includes(props.stage))
const show = computed(() => ({
  restore: props.stage === 'held' && session.can('restore'),
  approve: reviewable.value && session.can('approve'),
  giveBack: ['expert_draft', 'ai_draft'].includes(props.stage) && session.can('return'),
  publish: props.stage === 'reviewed' && session.can('publish'),
  remove: props.stage !== 'held' && session.can('remove'),
}))
const any = computed(() => Object.values(show.value).some(Boolean))
</script>

<template>
  <div v-if="any" class="card flex-row flex-wrap gap-3 bg-base-100 p-4">
    <ConfirmButton v-if="show.restore" variant="btn-secondary" @confirm="$emit('act', 'restore')">{{ text.restore }}</ConfirmButton>
    <ConfirmButton v-if="show.approve" variant="btn-secondary" @confirm="$emit('act', 'approve')">{{ text.approve }}</ConfirmButton>
    <ConfirmButton v-if="show.giveBack" @confirm="$emit('act', 'return')">{{ text.giveBack }}</ConfirmButton>
    <ConfirmButton v-if="show.publish" variant="btn-secondary" :ask="text.publishAsk" @confirm="$emit('act', 'publish')">
      {{ text.publish }}
    </ConfirmButton>
    <ConfirmButton v-if="show.remove" variant="btn-outline btn-error" :ask="text.removeAsk" @confirm="$emit('act', 'remove')">
      {{ text.remove }}
    </ConfirmButton>
  </div>
</template>
