<script setup>
defineProps({ rows: Array, stages: Object })
</script>

<template>
  <table class="table">
    <tbody>
      <tr v-for="r in rows" :key="r.faq_id" class="hover">
        <td>
          <RouterLink class="link link-primary" :to="`/faq/${r.faq_id}`">{{ r.question }}</RouterLink>
          <div class="text-sm opacity-70">{{ r.faq_id }} · {{ r.category }}</div>
        </td>
        <td class="text-sm">{{ stages[r.stage] }}</td>
      </tr>
    </tbody>
  </table>
</template>
