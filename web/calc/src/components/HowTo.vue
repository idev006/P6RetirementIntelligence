<script setup>
// How to claim a right. Only an expert may write these steps; until then a section says so once, plainly,
// in place of a toggle under every card that opens to nothing.
defineProps({ title: { type: String, default: 'ต้องทำอย่างไร' } })
</script>

<template>
  <div class="rounded-box bg-base-100 p-4 shadow-sm" data-testid="how-to">
    <p class="font-semibold text-primary">{{ title }}</p>
    <p class="mt-1">
      ยื่นที่ไหน ใช้เอกสารอะไร และภายในเมื่อไร ยังไม่มีข้อมูลที่ผู้เชี่ยวชาญตรวจแล้ว
    </p>
    <a href="/contact" class="btn btn-outline mt-2 h-12">ติดต่อเจ้าหน้าที่</a>
  </div>
</template>
