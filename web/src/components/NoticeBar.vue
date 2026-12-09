<script setup>
import { useNotice } from '../stores/notice.js'

const notice = useNotice()
</script>

<template>
  <div v-if="notice.message" role="status" class="alert mb-4"
       :class="notice.failed ? 'alert-error' : 'alert-success'">
    <span>{{ notice.message }}</span>
  </div>
</template>
