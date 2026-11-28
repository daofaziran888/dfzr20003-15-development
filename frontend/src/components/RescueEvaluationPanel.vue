<template>
  <section class="rescue-panel" data-testid="rescue-panel">
    <header class="panel-head">
      <div>
        <h3>抢救转评估 · 暂行采证</h3>
        <p class="panel-desc">
          复核件待复核期间不提前发回执；复核通过才签发暂行采证回执，回执只对复核件标出的技艺门类和复核事项有效。
        </p>
      </div>
      <button class="link" type="button" @click="reloadAll">刷新</button>
    </header>

    <p v-if="message" class="panel-message" data-testid="rescue-message">{{ message }}</p>
    <p v-if="error" class="error-text" data-testid="rescue-error">{{ error }}</p>

    <div class="rescue-grid">
      <article class="rescue-card">
        <h4>濒危等级复核件</h4>
        <table class="mini-table">
          <thead>
            <tr><th>复核编号</th><th>申请</th><th>拟定等级</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="review in reviews" :key="review.id" :data-testid="`review-${review.id}`">
              <td>{{ review.复核编号 }}</td>
              <td>{{ review.申请登记编号 }}</td>
              <td>{{ review.拟定濒危等级 }}</td>
              <td>{{ review.状态 }}</td>
              <td>
                <template v-if="review.状态 === '待复核'">
                  <button
                    class="link"
                    type="button"
                    :data-testid="`review-approve-${review.id}`"
                    @click="decide(review, true)"
                  >复核通过并发回执</button>
                  <button
                    class="link"
                    type="button"
                    :data-testid="`review-reject-${review.id}`"
                    @click="decide(review, false)"
                  >驳回</button>
                </template>
                <span v-else>—</span>
              </td>
            </tr>
            <tr v-if="!reviews.length">
              <td colspan="5" class="empty-state">暂无复核件</td>
            </tr>
          </tbody>
        </table>
      </article>

      <article class="rescue-card">
        <h4>周五取证事项（{{ matters.date || '—' }} {{ matters.slot || '' }}）</h4>
        <p class="panel-hint">{{ matters.artisan?.限制 }}</p>
        <div class="team-tabs">
          <button
            v-for="team in teams"
            :key="team"
            class="btn"
            type="button"
            :class="{ primary: activeTeam === team }"
            :data-testid="`team-${team}`"
            @click="activeTeam = team"
          >{{ team }}</button>
        </div>
        <table class="mini-table">
          <thead>
            <tr><th>申请</th><th>申请方</th><th>等级</th><th>回执</th><th>预约状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="matter in teamMatters" :key="matter.抢救申请ID">
              <td>{{ matter.登记编号 }}</td>
              <td>{{ matter.申请方 }}</td>
              <td>{{ matter.濒危等级 }}</td>
              <td>{{ matter.回执编号 || '未发出' }}</td>
              <td>
                {{ matter.预约状态 }}
                <span v-if="matter.访谈回执号">（访谈回执 {{ matter.访谈回执号 }}）</span>
                <span v-if="matter.可续办日期">（可续办 {{ matter.可续办日期 }}）</span>
              </td>
            </tr>
            <tr v-if="!teamMatters.length">
              <td colspan="5" class="empty-state">该团队暂无取证事项</td>
            </tr>
          </tbody>
        </table>
        <div class="panel-actions">
          <button
            class="btn primary"
            type="button"
            data-testid="book-pair"
            :disabled="booking"
            @click="bookBoth"
          >替两个团队同时提交预约</button>
        </div>
        <p v-if="bookingResult" class="booking-result" data-testid="booking-result">
          {{ bookingResult }}
        </p>
      </article>

      <article class="rescue-card">
        <h4>评估证据与评分批次</h4>
        <p class="panel-hint">正式评分须说明实际采用的获准采证批次；撤回后未发出的回执不算已交付证据。</p>
        <table class="mini-table">
          <thead>
            <tr><th>采证批次</th><th>回执状态</th><th>录音编号</th></tr>
          </thead>
          <tbody>
            <tr v-for="batch in batches" :key="batch.采证批次">
              <td>{{ batch.采证批次 }}</td>
              <td>{{ batch.回执状态 }}</td>
              <td>{{ batch.录音编号列表.join('、') }}</td>
            </tr>
            <tr v-if="!batches.length">
              <td colspan="3" class="empty-state">暂无已签收的获准批次</td>
            </tr>
          </tbody>
        </table>
        <form class="score-form" @submit.prevent="submitScore">
          <label>
            <span>评分结果</span>
            <input v-model="score" data-testid="score-input" placeholder="例如 88" />
          </label>
          <label>
            <span>采用采证批次</span>
            <input v-model="usedBatch" data-testid="used-batch" placeholder="例如 PEC-2026-0001" />
          </label>
          <button class="btn" type="submit" data-testid="submit-score">记录正式评分</button>
        </form>
        <form class="score-form" @submit.prevent="restore">
          <label>
            <span>按原编号还原录音</span>
            <input v-model="recordingNo" data-testid="recording-no" placeholder="REC-20261127-01" />
          </label>
          <button class="btn" type="submit" data-testid="restore-recording">还原</button>
        </form>
        <p v-if="restoreResult" class="booking-result" data-testid="restore-result">{{ restoreResult }}</p>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { fetchJson, postJson } from '@/api/client'

const props = defineProps<{ moduleKey: string }>()

const EVALUATION_ID = 4
const teams = ['抢救组', '评估员']
const activeTeam = ref('抢救组')
const reviews = ref<any[]>([])
const matters = ref<any>({ matters: [] })
const batches = ref<any[]>([])
const message = ref('')
const error = ref('')
const booking = ref(false)
const bookingResult = ref('')
const score = ref('')
const usedBatch = ref('')
const recordingNo = ref('REC-20261127-01')
const restoreResult = ref('')

const teamMatters = computed(() =>
  (matters.value.matters || []).filter((item: any) => item.申请方 === activeTeam.value),
)

function fail(e: unknown) {
  error.value = e instanceof Error ? e.message : '操作失败'
  message.value = ''
}

async function loadReviews() {
  const data = await fetchJson<any>('/api/rescue/reviews')
  reviews.value = data.items || []
}

async function loadMatters() {
  matters.value = await fetchJson<any>(`/api/rescue/matters?team=${encodeURIComponent(activeTeam.value)}`)
}

async function loadBatches() {
  const data = await fetchJson<any>(`/api/rescue/evidence/batches?evaluation_id=${EVALUATION_ID}`)
  batches.value = data.items || []
}

async function reloadAll() {
  error.value = ''
  try {
    await Promise.all([loadReviews(), loadMatters(), loadBatches()])
  } catch (e) {
    fail(e)
  }
}

async function decide(review: any, approved: boolean) {
  error.value = ''
  message.value = ''
  try {
    const result = await postJson<any>(`/api/rescue/reviews/${review.id}/decision`, {
      approved,
      approved_level: review.拟定濒危等级,
    })
    message.value = result.message
    await reloadAll()
  } catch (e) {
    fail(e)
  }
}

async function bookBoth() {
  booking.value = true
  error.value = ''
  try {
    const result = await postJson<any>('/api/rescue/interviews/pair', {})
    bookingResult.value = result.interview_receipt_holder
      ? `${result.interview_receipt_holder} 取得访谈回执 ${result.interview_receipt_no}；` +
        `${result.waitlisted} 未约上，可于 ${result.reschedule_date} 续办`
      : '两个团队都未取得访谈回执'
    await loadMatters()
  } catch (e) {
    fail(e)
  } finally {
    booking.value = false
  }
}

async function submitScore() {
  error.value = ''
  message.value = ''
  try {
    const result = await postJson<any>('/api/rescue/score', {
      evaluation_id: EVALUATION_ID,
      score: score.value,
      used_batch: usedBatch.value,
    })
    message.value = result.message
    await loadBatches()
  } catch (e) {
    fail(e)
  }
}

async function restore() {
  error.value = ''
  restoreResult.value = ''
  try {
    const result = await postJson<any>('/api/rescue/recordings/restore', {
      recording_no: recordingNo.value,
      evaluation_id: EVALUATION_ID,
    })
    restoreResult.value = result.message
  } catch (e) {
    fail(e)
  }
}

onMounted(reloadAll)
</script>
