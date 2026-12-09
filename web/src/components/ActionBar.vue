<script setup>
import { computed } from 'vue'
import ConfirmButton from './ConfirmButton.vue'
import { text } from '../text.js'

const props = defineProps({ stage: String })
defineEmits(['act'])

// Which buttons make sense at which stage. The Python engine still decides what is allowed.
const reviewable = computed(() => ['expert_draft', 'returned', 'test_draft'].includes(props.stage))
</script>

<template>
  <div class="card flex-row flex-wrap gap-3 bg-base-100 p-4">
    <ConfirmButton v-if="stage === 'held'" variant="btn-secondary" @confirm="$emit('act', 'restore')">
      {{ text.restore }}
    </ConfirmButton>
    <template v-else>
      <ConfirmButton v-if="reviewable" variant="btn-secondary" @confirm="$emit('act', 'approve')">
        {{ text.approve }}
      </ConfirmButton>
      <ConfirmButton v-if="stage === 'expert_draft'" @confirm="$emit('act', 'return')">{{ text.giveBack }}</ConfirmButton>
      <ConfirmButton v-if="stage === 'reviewed'" variant="btn-secondary" :ask="text.publishAsk"
                     @confirm="$emit('act', 'publish')">{{ text.publish }}</ConfirmButton>
      <ConfirmButton variant="btn-outline btn-error" :ask="text.removeAsk" @confirm="$emit('act', 'remove')">
        {{ text.remove }}
      </ConfirmButton>
    </template>
  </div>
</template>
