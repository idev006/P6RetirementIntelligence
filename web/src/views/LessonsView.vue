<script setup>
import { onMounted } from 'vue'
import { useLessons } from '../stores/lessons.js'
import { useNotice } from '../stores/notice.js'
import { useSession } from '../stores/session.js'
import { text } from '../text.js'

const store = useLessons()
const notice = useNotice()
const session = useSession()

async function refresh() {
  const reply = await store.fetchAll()
  if (reply.kind === 'error') notice.report(reply)
}
async function decide(lesson, decision) {
  notice.report(await store.decide(lesson.key, decision))
  await refresh()
}
onMounted(refresh)
</script>

<template>
  <div class="card mb-4 bg-base-100 p-6">
    <h2 class="text-2xl">{{ text.lessons }}</h2>
    <p class="my-2 opacity-70">{{ text.lessonsHint }}</p>
    <p v-if="!session.can('lesson')" class="text-sm opacity-70">{{ text.lessonNeedsReviewer }}</p>
  </div>

  <p v-if="!store.lessons.length" class="card mb-3 bg-base-100 p-6">{{ text.lessonsNone }}</p>
  <article v-for="x in store.lessons" :key="x.key" class="card mb-3 bg-base-100 p-5">
    <p class="text-sm opacity-70">{{ text.lessonAsked }}</p>
    <h3 class="text-lg">{{ x.text }}</h3>
    <p class="mt-2 text-sm opacity-70">{{ text.lessonPicked }}</p>
    <p><RouterLink class="link" :to="`/faq/${x.faq_id}`">{{ x.question }}</RouterLink>
      <small class="opacity-70"> ({{ x.faq_id }})</small></p>
    <p class="text-sm opacity-70">{{ text.unmetCount(x.times) }} · {{ text.unmetLast(x.last) }}</p>
    <div v-if="session.can('lesson')" class="mt-3 flex flex-wrap gap-2">
      <button type="button" class="btn btn-primary btn-sm" @click="decide(x, 'accept')">{{ text.lessonAccept }}</button>
      <button type="button" class="btn btn-outline btn-sm" @click="decide(x, 'reject')">{{ text.lessonReject }}</button>
    </div>
  </article>

  <template v-if="store.doubtful.length">
    <h2 class="mb-2 mt-6 text-xl">{{ text.doubtful }}</h2>
    <article v-for="(x, i) in store.doubtful" :key="i" class="card mb-3 bg-base-100 p-5">
      <p>{{ x.text }}</p>
      <p class="text-sm opacity-70">{{ text.doubtfulAgain }}: {{ x.again }}</p>
      <p class="text-sm">{{ text.doubtfulAnswered }}:
        <RouterLink class="link" :to="`/faq/${x.faq_id}`">{{ x.question }}</RouterLink></p>
    </article>
  </template>
</template>
