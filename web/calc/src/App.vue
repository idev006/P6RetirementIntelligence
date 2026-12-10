<script setup>
import { inject, watch } from 'vue'
import { useRoute, useRouter, RouterView } from 'vue-router'
import { useCalculators } from './stores/calculators.js'
import TrialBanner from './components/TrialBanner.vue'

const api = inject('api')
const store = useCalculators()
const route = useRoute()
const router = useRouter()

// A team link carries the trial code once; it is remembered for the tab and taken out of the address.
watch(() => route.query.team, (code) => {
  if (!code) return
  store.useTeamCode(String(code))
  router.replace({ path: route.path, query: {} })
  store.load(api)
}, { immediate: true })

if (!route.query.team) store.load(api)
</script>

<template>
  <div class="min-h-screen">
    <TrialBanner v-if="store.trial" />
    <RouterView />
    <footer class="mx-auto max-w-2xl px-5 pb-10 pt-6 text-center text-sm text-neutral/60">
      ข้อมูลที่กรอกใช้คำนวณแล้วทิ้ง ไม่มีการบันทึก<br />
      ผลเป็นประมาณการ ยอดจริงยืนยันกับต้นสังกัดหรือกรมบัญชีกลาง
    </footer>
  </div>
</template>
