<script setup>
import { inject } from 'vue'
import { RouterLink } from 'vue-router'
import { GROUPS } from '../calculators/index.js'
import { useCalculators } from '../stores/calculators.js'
import CalcIcon from '../components/CalcIcon.vue'

const api = inject('api')
const store = useCalculators()
const isOpen = (calculator) => Boolean(store.byCode[calculator.code]?.open)
</script>

<template>
  <header class="bg-gradient-to-br from-primary to-secondary px-5 pb-14 pt-8 text-white">
    <div class="mx-auto max-w-2xl">
      <p class="text-white/70">ตำรวจภูธรภาค 6</p>
      <h1 class="mt-1 text-3xl font-bold">คำนวณสิทธิเกษียณ</h1>
      <p class="mt-2 text-white/80">เลือกเรื่องที่อยากรู้ กรอกตัวเลข แล้วดูวิธีคิดพร้อมกฎหมายที่ใช้</p>
    </div>
  </header>

  <main class="mx-auto -mt-8 max-w-2xl space-y-6 px-4">
    <div v-if="store.state === 'error'" role="alert" class="alert alert-error text-white">
      <span>ติดต่อระบบไม่ได้</span>
      <button class="btn btn-sm" @click="store.load(api)">ลองใหม่</button>
    </div>
    <div v-else-if="store.state === 'ready' && !store.rules.some((r) => r.open)" class="rounded-box bg-base-100 p-4 shadow">
      <p>เครื่องคำนวณยังไม่เปิดใช้ อยู่ระหว่างให้ผู้เชี่ยวชาญตรวจสูตร</p>
      <p class="mt-1 font-semibold">กรุณาเปิดเครื่องคำนวณจากเมนูในแชต LINE</p>
    </div>

    <component
      :is="store.byCode['CAL-07']?.open ? RouterLink : 'div'" :to="store.byCode['CAL-07']?.open ? '/all' : undefined"
      data-testid="all-rights" :aria-disabled="!store.byCode['CAL-07']?.open"
      class="block rounded-box border-2 border-primary bg-base-100 p-5 shadow-lg"
      :class="store.byCode['CAL-07']?.open ? 'transition hover:-translate-y-0.5' : 'opacity-50'"
    >
      <strong class="block text-xl text-primary">ออกจากราชการแล้ว ได้อะไร →</strong>
      <span class="text-neutral/70">ภาพรวมทุกกรณีในตารางเดียว</span>
    </component>

    <component
      :is="store.byCode['CAL-07']?.open ? RouterLink : 'div'" :to="store.byCode['CAL-07']?.open ? '/me' : undefined"
      data-testid="my-rights" :aria-disabled="!store.byCode['CAL-07']?.open"
      class="block rounded-box border-2 border-secondary bg-base-100 p-5 shadow-lg"
      :class="store.byCode['CAL-07']?.open ? 'transition hover:-translate-y-0.5' : 'opacity-50'"
    >
      <strong class="block text-xl text-primary">สิทธิของฉันเมื่อเกษียณ →</strong>
      <span class="text-neutral/70">ดูทั้งหมดในหน้าเดียว: ได้อะไร เท่าไร เมื่อไร</span>
    </component>

    <section v-for="group in GROUPS" :key="group.title">
      <h2 class="mb-3 rounded-btn bg-base-100 px-4 py-2 font-bold text-primary shadow-sm">{{ group.title }}</h2>
      <div class="grid gap-3 sm:grid-cols-3">
        <component
          :is="isOpen(item) ? RouterLink : 'div'" v-for="item in group.items" :key="item.slug"
          :to="isOpen(item) ? `/c/${item.slug}` : undefined" :aria-disabled="!isOpen(item)"
          class="flex items-center gap-4 rounded-box bg-base-100 p-4 shadow-sm transition sm:flex-col sm:items-start"
          :class="isOpen(item) ? 'hover:-translate-y-0.5 hover:shadow-lg' : 'opacity-50'"
        >
          <span class="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-secondary/10 text-secondary">
            <CalcIcon :path="item.icon" class="h-8 w-8" />
          </span>
          <span>
            <strong class="block leading-snug">{{ item.title }}</strong>
            <span class="text-sm text-neutral/60">{{ item.blurb }}</span>
          </span>
        </component>
      </div>
    </section>
  </main>
</template>
