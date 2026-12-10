<script setup>
defineProps({ rule: { type: Object, required: true } })
</script>

<template>
  <details class="collapse collapse-arrow bg-base-100 shadow-sm">
    <summary class="collapse-title font-bold text-primary">กฎหมายที่ใช้คำนวณ</summary>
    <div class="collapse-content space-y-3">
      <p class="font-semibold">{{ rule.reference }}</p>
      <blockquote class="border-l-4 border-accent pl-4 text-neutral/80">{{ rule.quote }}</blockquote>
      <a class="link link-secondary" :href="rule.url" target="_blank" rel="noopener noreferrer">เปิดเอกสารต้นฉบับ</a>
    </div>
  </details>
</template>
