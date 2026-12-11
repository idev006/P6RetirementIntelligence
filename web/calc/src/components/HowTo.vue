<script setup>
// How to claim a right. Only an expert may write these steps; until then the page says so plainly.
defineProps({ title: { type: String, default: 'ต้องทำอย่างไร' } })
</script>

<template>
  <details class="mt-2 border-t border-base-300">
    <summary class="min-h-12 cursor-pointer pt-3 font-semibold text-primary">{{ title }}</summary>
    <p class="mt-1">
      ยื่นที่ไหน ใช้เอกสารอะไร และภายในเมื่อไร ยังไม่มีข้อมูลที่ผู้เชี่ยวชาญตรวจแล้ว
    </p>
    <a href="/contact" class="btn btn-outline mt-2 h-12">ติดต่อเจ้าหน้าที่</a>
  </details>
</template>
