import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

const KEY = 'p6calc.team'

// Which calculators are open, and the team's trial code (kept for this browser tab only).
export const useCalculators = defineStore('calculators', () => {
  const teamCode = ref(sessionStorage.getItem(KEY) || '')
  const rules = ref([])
  const trial = ref(false)
  const state = ref('idle') // idle | loading | ready | error

  const byCode = computed(() => Object.fromEntries(rules.value.map((rule) => [rule.code, rule])))

  function useTeamCode(code) {
    teamCode.value = code
    sessionStorage.setItem(KEY, code)
    state.value = 'idle'
  }

  // The page may ask twice while opening (before and after the code is read from the link).
  // Only the answer to the latest question counts, whichever arrives last.
  let asked = 0

  async function load(api) {
    const mine = ++asked
    state.value = 'loading'
    try {
      const data = await api.calculators(teamCode.value)
      if (mine !== asked) return
      rules.value = data.rules
      trial.value = data.trial
      state.value = 'ready'
    } catch {
      if (mine === asked) state.value = 'error'
    }
  }

  return { teamCode, rules, trial, state, byCode, useTeamCode, load }
})
