<script setup>
import { onMounted } from 'vue'
import ConfirmButton from '../components/ConfirmButton.vue'
import DataTable from '../components/DataTable.vue'
import { useDaily } from '../stores/daily.js'
import { useNotice } from '../stores/notice.js'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const daily = useDaily()
const notice = useNotice()
const session = useSession()
const columns = [
  { key: 'started', label: text.dailyStarted, td: 'whitespace-nowrap text-sm' },
  { key: 'trigger', label: text.dailyTrigger, td: 'whitespace-nowrap text-sm' },
  { key: 'status', label: text.colStatus, td: 'whitespace-nowrap' },
  { key: 'summary', label: text.dailySummary, th: 'min-w-[16rem]', td: 'min-w-[16rem] max-w-[34rem] text-sm' },
]

async function run() {
  notice.report(await daily.runNow())
}
onMounted(async () => {
  const reply = await daily.fetchStatus()
  if (reply.kind === 'error') notice.report(reply)
})
</script>

<template>
  <div class="card mb-4 bg-base-100 p-6">
    <h2 class="text-2xl">{{ text.daily }}</h2>
    <p class="my-2 opacity-70">{{ text.dailyHint }}</p>
    <dl class="my-3 grid gap-x-6 gap-y-1 sm:grid-cols-[max-content_1fr]">
      <dt class="font-bold">{{ text.dailyTimer }}</dt>
      <dd>{{ daily.status.enabled ? text.dailyOn(daily.status.time) : text.dailyOff }}</dd>
      <dt class="font-bold">{{ text.dailyNext }}</dt>
      <dd>{{ daily.status.next }}</dd>
      <dt class="font-bold">{{ text.dailyScope }}</dt>
      <dd>{{ text.dailyScopeOf(daily.status.limit, daily.status.days) }}</dd>
    </dl>
    <p class="text-sm opacity-70">{{ text.dailyWhoSets }}</p>
    <div class="mt-4">
      <ConfirmButton v-if="session.can('daily_run')" variant="btn-primary" :ask="text.dailyRunAsk" @confirm="run">
        {{ daily.status.running ? text.dailyRunning : text.dailyRun }}
      </ConfirmButton>
    </div>
  </div>

  <div class="card bg-base-100 p-6">
    <h3 class="text-lg">{{ text.dailyRuns }}</h3>
    <p v-if="!daily.status.runs.length" class="my-2">{{ text.dailyNone }}</p>
    <DataTable v-else :columns="columns" :rows="daily.status.runs" :caption="text.dailyRuns">
      <template #cell-trigger="{ row }">{{ text.dailyTriggers[row.trigger] || row.trigger }} · {{ row.by }}</template>
      <template #cell-status="{ row }"><span :class="{ 'badge badge-error': row.status === 'failed', 'badge badge-success': row.status === 'ok', 'badge': row.status === 'running' }">{{ text.dailyStatus[row.status] || row.status }}</span></template>
    </DataTable>
  </div>
</template>
