<template>
  <div class="hx-pmain opportunity-page hx-tool-page">
    <HxOverview
      :title="$t('views.opportunity.title')"
      :context="$t('views.opportunity.subtitle')"
      :metrics="overviewMetrics"
    >
      <template #actions>
        <el-button @click="$router.push('/opportunity/records')">{{ $t('views.opportunity.myRecords') }}</el-button>
        <el-button
          v-if="hasPermission(RoleConst.WORKSPACE_MANAGE.getWorkspaceRole, 'OR')"
          @click="$router.push('/opportunity/cases')"
        >{{ $t('views.opportunity.caseManagement') }}</el-button>
        <el-button
          v-if="hasPermission(RoleConst.WORKSPACE_MANAGE.getWorkspaceRole, 'OR')"
          @click="$router.push('/opportunity/settings')"
        >{{ $t('views.opportunity.settings') }}</el-button>
      </template>
    </HxOverview>
    <div class="hx-workspace">
      <aside class="opportunity-sidebar">
        <section class="hx-panel">
          <h3 class="hx-panel__title">{{ $t('views.opportunity.create') }}</h3>
          <RequirementInput
            v-model="requirement"
            :loading="creating"
            :primary="!analysis"
            @submit="onCreate"
          />
        </section>
        <section class="hx-panel opportunity-history">
          <h3 class="hx-panel__title">{{ $t('views.opportunity.history') }}</h3>
          <div v-if="history.length === 0" class="hx-empty">{{ $t('views.opportunity.noHistory') }}</div>
          <div v-else ref="historyListRef" class="history-list">
            <button
              v-for="item in history"
              :key="item.id"
              type="button"
              class="hx-rcard"
              :class="{ 'is-on': analysis?.id === item.id }"
              @click="openAnalysis(item.id)"
            >
              <div class="flex-between">
                <span class="hx-tag" :class="statusTone(item.status)">{{ statusLabel(item.status) }}</span>
                <span class="history-time">{{ formatTime(item.create_time) }}</span>
              </div>
              <p class="ellipsis-2 history-text">{{ item.original_requirement }}</p>
            </button>
          </div>
        </section>
      </aside>
      <section class="hx-panel opportunity-result" v-loading="loading">
        <div v-if="!analysis" class="hx-empty">{{ $t('views.opportunity.emptyResultHint') }}</div>
        <template v-else>
          <AnalysisProgress
            :status="analysis.status"
            :error="analysis.error_message"
            :progress="analysis.result_snapshot?.progress"
            :cancelling="cancelling"
            @cancel="onCancelInFlight"
          />
          <CandidateCards
            v-if="showCandidates"
            class="mt-16"
            :candidates="candidates"
            :selected-code="selectedCode"
            @select="selectedCode = $event"
            @open-evidence="openEvidence"
          />
          <ClarificationPanel
            v-if="analysis.status === 'NEED_CLARIFICATION'"
            class="mt-16"
            :questions="analysis.clarification_questions || []"
            :loading="creating"
            @submit="onClarify"
          />
          <AnalysisActions
            v-if="analysis.status !== 'ANALYZING'"
            class="mt-16"
            :analysis="analysis"
            :selected="selectedCode"
            @decision="onDecision"
            @retry="onRetry"
            @export="onExport"
          />
          <RequirementProfilePanel
            v-if="analysis.requirement_profile"
            class="mt-16"
            :profile="analysis.requirement_profile"
            :version="analysis.requirement_profile_version"
            :pending-recommendation="analysis.status === 'ANALYZING'"
            @show-history="requirementHistoryVisible = true"
          />
          <el-collapse v-if="showCandidates" class="mt-16">
            <el-collapse-item :title="$t('views.opportunity.matchDetail')" name="matrix">
              <MatchMatrix
                :requirements="analysis.requirement_profile?.requirements || []"
                :candidates="candidates"
                @open-evidence="openEvidence"
              />
            </el-collapse-item>
          </el-collapse>
          <CaseReferences
            v-if="showCandidates || (analysis.result_snapshot?.case_enhancement && analysis.status !== 'ANALYZING')"
            class="mt-16"
            :candidates="candidates"
            :enhancement="analysis.result_snapshot?.case_enhancement"
            @open-evidence="openEvidence"
          />
          <AuditTimeline
            class="mt-16"
            :logs="analysis.audit_logs || []"
            :report="analysis.report"
          />
        </template>
      </section>
    </div>
    <EvidenceDrawer v-model="evidenceVisible" :evidence="activeEvidence" />
    <RequirementHistoryDrawer
      v-model="requirementHistoryVisible"
      :analysis-id="analysis?.id"
    />
  </div>
</template>
<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { hasPermission } from '@/utils/permission'
import { RoleConst } from '@/utils/permission/data'
import { createIdempotencyKey } from '@/utils/id'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import opportunityApi from '@/api/opportunity'
import type { CandidateResult, EvidenceItem, OpportunityAnalysis } from '@/api/type/opportunity'
import { formatOpportunityTime } from './utils/time'
import { shouldRefreshHistory, useAnalysisPolling } from './composables/useAnalysisPolling'
import RequirementInput from './components/RequirementInput.vue'
import AnalysisProgress from './components/AnalysisProgress.vue'
import RequirementProfilePanel from './components/RequirementProfile.vue'
import ClarificationPanel from './components/ClarificationPanel.vue'
import CandidateCards from './components/CandidateCards.vue'
import MatchMatrix from './components/MatchMatrix.vue'
import EvidenceDrawer from './components/EvidenceDrawer.vue'
import AnalysisActions from './components/AnalysisActions.vue'
import CaseReferences from './components/CaseReferences.vue'
import AuditTimeline from './components/AuditTimeline.vue'
import RequirementHistoryDrawer from './components/RequirementHistoryDrawer.vue'
import HxOverview from './components/HxOverview.vue'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const requirement = ref('')
const creating = ref(false)
const loading = ref(false)
const historyListRef = ref<HTMLElement>()
const analysis = ref<OpportunityAnalysis>()
const history = ref<OpportunityAnalysis[]>([])
const selectedCode = ref('')
const evidenceVisible = ref(false)
const activeEvidence = ref<EvidenceItem[]>([])
const requirementHistoryVisible = ref(false)
const submitting = ref(false)
const cancelling = ref(false)

const applyAnalysis = (data: OpportunityAnalysis) => {
  analysis.value = data
  const scored = (data.result_snapshot?.candidates || []).filter((item: CandidateResult) => Number(item.score) > 0)
  if (!selectedCode.value || !scored.some((item) => item.product_code === selectedCode.value)) {
    selectedCode.value = scored[0]?.product_code || ''
  }
}

const poller = useAnalysisPolling<OpportunityAnalysis>({
  fetch: async (id) => {
    const res = await opportunityApi.getAnalysis(id)
    return res.data
  },
  onUpdate: (data) => {
    const previous = analysis.value?.status
    applyAnalysis(data)
    if (shouldRefreshHistory(previous, data.status)) {
      history.value = history.value.map((item) => (
        item.id === data.id ? { ...item, status: data.status } : item
      ))
      loadHistory()
    }
  },
})

const candidates = computed(() =>
  (analysis.value?.result_snapshot?.candidates || [])
    .filter((item) => Number(item.score) > 0)
    .sort((a, b) => (a.rank || 99) - (b.rank || 99)),
)

const showCandidates = computed(
  () => Boolean(candidates.value.length && analysis.value?.status !== 'ANALYZING'),
)

const overviewMetrics = computed(() => [
  { label: '当前列表', value: history.value.length, hint: '最近 10 条' },
  { label: '当前状态', value: analysis.value ? statusLabel(analysis.value.status) : '未选择' },
  { label: '候选产品', value: candidates.value.length, hint: '当前分析' },
])

const statusTone = (status?: string) => {
  if (status === 'CONFIRMED') return 'is-ok'
  if (status === 'FAILED') return 'is-bad'
  if (status === 'NEED_CLARIFICATION' || status === 'WAITING_CONFIRMATION') return 'is-warn'
  if (status === 'ANALYZING') return 'is-on'
  return ''
}

const formatTime = formatOpportunityTime

const statusLabel = (status?: string) => {
  const map: Record<string, string> = {
    ANALYZING: t('views.opportunity.analyzing'),
    NEED_CLARIFICATION: t('views.opportunity.clarification'),
    WAITING_CONFIRMATION: t('views.opportunity.waiting'),
    CONFIRMED: t('views.opportunity.confirmed'),
    FAILED: t('views.opportunity.failed'),
    CLOSED: t('views.opportunity.closed'),
  }
  return map[status || ''] || status || '-'
}

const loadHistory = () => {
  opportunityApi.listAnalyses({ current_page: 1, page_size: 10 }).then((res) => {
    history.value = res.data?.records || []
  })
}

const loadAnalysis = (id: string, silent = false) => {
  if (!silent) loading.value = true
  return poller
    .load(id)
    .catch(() => undefined)
    .finally(() => {
      if (!silent) loading.value = false
    })
}

const openAnalysis = (id: string) => {
  router.push(`/opportunity/${id}`)
}

const onCreate = async () => {
  if (!requirement.value.trim() || submitting.value) return
  submitting.value = true
  try {
    const settingRes = await opportunityApi.getSetting()
    const setting = settingRes.data || {}
    if (!setting.llm_model_id || !setting.product_knowledge_id) {
      ElMessage.warning(t('views.opportunity.engineRequiredBeforeAnalyze'))
      await router.push('/opportunity/settings?tab=engine')
      return
    }
    const res = await opportunityApi.createAnalysis({
      idempotency_key: createIdempotencyKey(),
      requirement: requirement.value.trim(),
    }, creating)
    loadHistory()
    const id = res.data?.id
    if (!id) {
      ElMessage.error(t('views.opportunity.failed'))
      return
    }
    await router.push(`/opportunity/${id}`)
    await loadAnalysis(id)
  } finally {
    submitting.value = false
  }
}

const onClarify = (answer: string) => {
  if (!analysis.value) return
  opportunityApi.submitClarification(analysis.value.id, answer, creating).then((res) => {
    applyAnalysis(res.data)
    if (poller.shouldKeepPolling(res.data.status)) poller.start(res.data.id)
  })
}

const onDecision = (
  action: 'ACCEPT' | 'RESELECT' | 'REJECT' | 'NO_MATCH' | 'CANCEL',
  productCode?: string,
) => {
  if (!analysis.value) return
  ElMessageBox.prompt('请填写本次操作说明（可选）', '商机决策', {
    confirmButtonText: '确认', cancelButtonText: '取消', inputPlaceholder: '例如：进入技术确认或不适配原因',
  }).then(({ value }) => {
      opportunityApi.submitDecision(analysis.value!.id, {
        action, product_code: productCode, reason: value || '',
      }).then((res) => {
        analysis.value = res.data
        loadHistory()
        if (action === 'ACCEPT' || action === 'RESELECT') {
          ElMessage.success(t('views.opportunity.recordCreatedHint'))
        }
      })
  }).catch(() => undefined)
}

const onCancelInFlight = () => {
  if (!analysis.value || cancelling.value) return
  cancelling.value = true
  ElMessageBox.confirm(
    t('views.opportunity.cancelInFlightHint'),
    t('views.opportunity.cancelAnalysis'),
    {
      confirmButtonText: t('views.opportunity.confirmCancel'),
      cancelButtonText: t('views.opportunity.keepRunning'),
      type: 'warning',
    },
  ).then(() => {
    if (!analysis.value) return
    return opportunityApi.submitDecision(analysis.value.id, { action: 'CANCEL', reason: '' }).then((res) => {
      applyAnalysis(res.data)
      poller.stop()
      loadHistory()
      ElMessage.success(t('views.opportunity.cancelled'))
    })
  }).catch(() => undefined)
    .finally(() => {
      cancelling.value = false
    })
}

const onExport = () => {
  if (!analysis.value) return
  opportunityApi.exportReport(analysis.value.id, analysis.value.report?.report_no, loading)
}

const onRetry = () => {
  if (!analysis.value) return
  opportunityApi.retryAnalysis(analysis.value.id, creating).then((res) => {
    applyAnalysis(res.data)
    if (poller.shouldKeepPolling(res.data.status)) poller.start(res.data.id)
  })
}

const openEvidence = (items: EvidenceItem[]) => {
  activeEvidence.value = items
  evidenceVisible.value = true
}

watch([() => analysis.value?.id, () => history.value], async () => {
  await nextTick()
  const list = historyListRef.value
  const active = list?.querySelector<HTMLElement>('.hx-rcard.is-on')
  if (!list || !active) return
  const bounds = list.getBoundingClientRect()
  const selected = active.getBoundingClientRect()
  // Keep the active record visible after route remounts without scrolling the main page.
  if (selected.top < bounds.top) list.scrollTop -= bounds.top - selected.top
  else if (selected.bottom > bounds.bottom) list.scrollTop += selected.bottom - bounds.bottom
}, { flush: 'post' })

watch(
  () => route.params.id,
  (id) => {
    const analysisId = Array.isArray(id) ? id[0] : id
    if (typeof analysisId === 'string' && analysisId && analysisId !== 'settings') {
      loadAnalysis(analysisId)
    }
  },
  { immediate: true },
)

loadHistory()
onUnmounted(() => poller.stop())
</script>
<style scoped>
.opportunity-sidebar {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.opportunity-sidebar > .hx-panel {
  flex-shrink: 0;
  margin-top: 0;
}
.opportunity-sidebar > .opportunity-history {
  display: flex;
  flex-direction: column;
  min-height: 0;
  flex-shrink: 1;
}
.opportunity-history > .hx-panel__title {
  flex-shrink: 0;
}
.history-list {
  display: grid;
  align-content: start;
  gap: 10px;
  min-height: 0;
  max-height: min(42dvh, 360px);
  overflow-y: auto;
  overscroll-behavior-y: contain;
  scrollbar-gutter: stable;
  padding: 2px;
}
.opportunity-result {
  align-self: start;
}
@media (min-width: 1200px) and (min-height: 720px) {
  .opportunity-sidebar {
    position: sticky;
    top: calc(var(--app-header-height) + 16px);
    max-height: calc(100dvh - 220px);
  }
  .opportunity-sidebar > .opportunity-history {
    flex: 1 1 auto;
    overflow: hidden;
  }
  .history-list {
    max-height: none;
  }
}
.history-time {
  font-size: 11px;
  color: var(--muted);
}
.history-text {
  margin: 8px 0 0;
  color: var(--ink2);
  font-size: 12.5px;
  line-height: 1.5;
}
.ellipsis-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
