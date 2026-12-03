<template>
  <UCard>
    <template #header>
      <h3 class="sb-section-title">{{ tr('Отбасылық аналитика', 'Семейная аналитика', 'Family analytics') }}</h3>
    </template>
    <div class="space-y-4">
      <div class="flex flex-wrap items-end gap-3 text-sm">
        <label>{{ tr('Кімнің шығыны', 'Чьи расходы', 'Whose spending') }}<USelect v-model="scope" :options="scopes" /></label>
        <label v-if="scope === 'member'">{{ tr('Отбасы мүшесі', 'Член семьи', 'Family member') }}<USelect v-model="memberId" :options="memberOptions" /></label>
        <label>{{ tr('Кезең', 'Период', 'Period') }}<USelect v-model="period" :options="periods" /></label>
      </div>
      <form v-if="period === 'custom'" class="flex flex-wrap items-end gap-3 text-sm" @submit.prevent="applyCustom">
        <label>{{ t('Басталу күні') }}<UInput v-model="startDay" type="date" required /></label>
        <label>{{ t('Аяқталу күні') }}<UInput v-model="endDay" type="date" required /></label>
        <UButton type="submit">{{ tr('Қолдану', 'Применить', 'Apply') }}</UButton>
      </form>
      <p v-if="invalid" role="alert" class="text-sm text-rose-600">{{ tr('1–366 күндік кезеңді таңдаңыз.', 'Выберите период от 1 до 366 дней.', 'Choose a period between 1 and 366 days.') }}</p>
      <p v-if="busy" role="status" class="text-sm sb-muted">{{ t('Жүктелуде…') }}</p>
      <p v-else-if="error" role="alert" class="text-sm text-rose-600">{{ tr('Отбасы есебі жүктелмеді.', 'Не удалось загрузить семейный отчёт.', 'Could not load the family report.') }}</p>
      <template v-else-if="report">
        <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <button v-for="card in cards" :key="card.group" type="button" class="rounded-xl bg-[var(--sb-soft)] p-3 text-left hover:ring-1 hover:ring-primary-500"
            @click="drill(card.group, '', card.label)">
            <span class="block text-xs sb-muted">{{ card.label }}</span><strong class="text-xl tabular-nums">{{ money(card.value) }}</strong>
          </button>
        </div>
        <p class="text-sm">{{ summary }}</p>
        <p class="text-xs sb-muted">{{ tr('Алдыңғы тең кезең', 'Предыдущий равный период', 'Previous period of equal length') }} · {{ report.previous_from }} — {{ report.previous_to }}</p>
        <div class="grid gap-4 lg:grid-cols-3">
          <section v-for="section in groups" :key="section.group">
            <h4 class="mb-2 text-sm font-bold">{{ section.label }}</h4>
            <div v-if="!section.rows.length" class="text-sm sb-muted">—</div>
            <button v-for="row in section.rows" :key="row.key" type="button" class="mb-2 block w-full rounded-lg border border-[var(--sb-line)] p-2 text-left text-sm hover:bg-[var(--sb-soft)]"
              @click="drill(section.group, row.key, rowLabel(section.group, row.key))">
              <span class="flex justify-between gap-2"><span>{{ rowLabel(section.group, row.key) }}</span><strong class="shrink-0">{{ money(row.amount) }}</strong></span>
              <span class="mt-1 block h-1 rounded-full bg-[var(--sb-soft)]" aria-hidden="true"><span class="block h-1 rounded-full bg-primary-500" :style="{ width: (100 * Number(row.amount) / (Number(section.total) || 1)) + '%' }" /></span>
            </button>
          </section>
        </div>
        <section>
          <h4 class="mb-2 text-sm font-bold">{{ tr('Шығынды өзгерткен тауарлар', 'Товары, повлиявшие на расходы', 'Products driving spending changes') }}</h4>
          <p v-if="!report.products.some(row => Number(row.difference))" class="text-sm sb-muted">{{ tr('Осы кезеңдерде азық-түлік шығысының өзгерісі жоқ.', 'Расходы на продукты за эти периоды не изменились.', 'Food spending did not change across these periods.') }}</p>
          <button v-for="row in report.products.filter(item => Number(item.difference)).slice(0, 12)" :key="row.key" type="button"
            class="mb-2 block w-full rounded-lg border border-[var(--sb-line)] p-2 text-left text-sm hover:bg-[var(--sb-soft)]" @click="drill('product', row.key, row.name)">
            <span class="flex justify-between gap-2"><strong>{{ row.name }}</strong><span>{{ signed(row.difference) }}</span></span>
            <span v-if="row.movement" class="mt-1 block text-xs sb-muted">{{ tr('Бірлік бағасының әсері', 'Вклад цены за единицу', 'Unit price effect') }} {{ signed(row.movement.price_effect) }} · {{ tr('Мөлшердің әсері', 'Вклад количества', 'Quantity effect') }} {{ signed(row.movement.quantity_effect) }}</span>
          </button>
        </section>
        <section>
          <h4 class="mb-2 text-sm font-bold">{{ tr('Ортақ айлық бюджет қалдығы', 'Остаток общего месячного бюджета', 'Shared monthly budget balance') }}</h4>
          <p v-if="!report.budgets.length" class="text-sm sb-muted">{{ tr('Бұл айларға ортақ лимит қойылмаған.', 'На эти месяцы общий лимит не установлен.', 'No shared limit is set for these months.') }}</p>
          <button v-for="budget in report.budgets" :key="budget.month" type="button" class="mb-2 block w-full rounded-lg bg-[var(--sb-soft)] p-2 text-left text-sm"
            @click="drillBudget(budget.month)">
            {{ monthLabel(budget.month.slice(0, 7)) }} · {{ money(budget.spent) }} / {{ money(budget.limit) }} ·
            <strong :class="Number(budget.remaining) < 0 ? 'text-rose-600' : ''">{{ Number(budget.remaining) < 0 ? tr('Лимиттен асты', 'Превышение', 'Over budget') : tr('Қалды', 'Осталось', 'Remaining') }} {{ money(Math.abs(Number(budget.remaining))) }}</strong>
          </button>
        </section>
      </template>
    </div>
    <UModal v-model="drillOpen" :ui="{ width: 'w-full sm:max-w-2xl' }">
      <div class="max-h-[80vh] space-y-3 overflow-auto p-5">
        <div class="flex justify-between gap-3">
          <h3 class="sb-section-title">{{ drillTitle }}</h3>
          <UButton color="gray" variant="ghost" icon="i-heroicons-x-mark" :aria-label="t('Жабу')" @click="drillOpen = false" />
        </div>
        <p v-if="drillError" role="alert" class="text-sm text-rose-600">{{ tr('Чек жолдары жүктелмеді.', 'Не удалось загрузить строки чеков.', 'Could not load receipt lines.') }}</p>
        <p v-else-if="drillBusy && !drillRows.length" role="status" class="text-sm sb-muted">{{ t('Жүктелуде…') }}</p>
        <p v-else-if="!drillRows.length" class="text-sm sb-muted">{{ tr('Бұл кезеңде жолдар жоқ.', 'За этот период нет строк.', 'No lines for this period.') }}</p>
        <ul class="divide-y divide-[var(--sb-line)]">
          <li v-for="row in drillRows" :key="row.id + '-' + row.index">
            <button type="button" class="flex w-full justify-between gap-3 py-2 text-left text-sm hover:text-primary-600" @click="drillOpen = false; emit('operation', row.id)">
              <span><strong>{{ row.name }}</strong><span class="block text-xs sb-muted">{{ row.day }} · {{ row.store }}</span></span><span class="shrink-0">{{ money(row.amount) }}</span>
            </button>
          </li>
        </ul>
        <UButton v-if="drillRows.length < drillTotal" :loading="drillBusy" variant="soft" @click="loadDrill">{{ tr('Тағы көрсету', 'Показать ещё', 'Show more') }}</UButton>
      </div>
    </UModal>
  </UCard>
</template>

<script setup lang="ts">
import dayjs from 'dayjs'
import type { FamilyGroup, FamilyOverview, FamilyReport, FamilyReportLine, FamilyScope } from '~~/shared/types/family'

const props = defineProps<{ family: FamilyOverview }>()
const emit = defineEmits<{ operation: [id: string] }>()
const api = useApi()
const { revision } = useFamily()
const { tr, t, money, monthLabel, categoryLabel } = useLanguage()
const period = ref('month')
const scope = ref<FamilyScope>('family')
const memberId = ref(props.family.viewer_id || '')
const today = () => dayjs().format('YYYY-MM-DD')
const startDay = ref(dayjs().startOf('month').format('YYYY-MM-DD'))
const endDay = ref(today())
const custom = ref({ date_from: startDay.value, date_to: endDay.value })
const invalid = ref(false)
const busy = ref(true)
const error = ref(false)
const report = ref<FamilyReport>()
const query = computed(() => ({
  ...(period.value === 'custom' ? custom.value : {
    date_from: (period.value === 'week' ? dayjs().subtract(6, 'day') : dayjs().startOf('month')).format('YYYY-MM-DD'),
    date_to: today(),
  }),
  scope: scope.value, member_id: scope.value === 'member' ? memberId.value : undefined,
}))
const scopes = computed(() => [
  { value: 'family', label: tr('Бүкіл отбасы', 'Вся семья', 'Whole family') },
  { value: 'shared', label: tr('Ортақ шығын', 'Общие расходы', 'Shared spending') },
  { value: 'member', label: tr('Жеке мүше', 'Отдельный участник', 'Individual member') },
])
const periods = computed(() => [
  { value: 'week', label: tr('Соңғы 7 күн', 'Последние 7 дней', 'Last 7 days') },
  { value: 'month', label: t('Осы ай') },
  { value: 'custom', label: tr('Еркін кезең', 'Свой период', 'Custom range') },
])
const memberOptions = computed(() => props.family.members?.map(row => ({ value: row.id, label: row.name })) || [])
const signed = (value: string) => (Number(value) > 0 ? '+' : '') + money(value)
function rowLabel(group: FamilyGroup, key: string) {
  if (group === 'person') return memberOptions.value.find(row => row.value === key)?.label || '—'
  return group === 'category' ? categoryLabel(key || null, 'Санатсыз') : key || '—'
}
const cards = computed<{ group: FamilyGroup; value: string; label: string }[]>(() => report.value ? [
  { group: 'total', value: report.value.total.current, label: tr('Жалпы шығын', 'Общие расходы', 'Total spending') },
  { group: 'food', value: report.value.food.current, label: tr('Азық-түлік шығыны', 'Расходы на продукты', 'Food spending') },
  { group: 'common', value: report.value.common, label: tr('Бүкіл отбасыға ортақ', 'На всю семью', 'For the whole family') },
  { group: 'unassigned', value: report.value.unassigned, label: tr('Бөлінбеген сома', 'Нераспределённая сумма', 'Unallocated amount') },
] : [])
const groups = computed(() => report.value ? [
  { group: 'person' as const, label: tr('Әр адамның үлесі', 'Доли участников', 'Member shares'), rows: report.value.people, total: report.value.total.current },
  { group: 'store' as const, label: tr('Азық-түлік · дүкендер', 'Продукты · магазины', 'Food · stores'), rows: report.value.stores, total: report.value.food.current },
  { group: 'category' as const, label: tr('Азық-түлік · санаттар', 'Продукты · категории', 'Food · categories'), rows: report.value.categories, total: report.value.food.current },
] : [])
const summary = computed(() => {
  const value = report.value
  if (!value) return ''
  const spent = money(value.food.current), change = signed(value.food.difference)
  return tr(`Азық-түлікке ${spent} жұмсалды. Алдыңғы тең кезеңмен айырма ${change}.`, `На продукты потрачено ${spent}. Разница с предыдущим равным периодом ${change}.`, `Food spending was ${spent}. The change from the previous equal period was ${change}.`)
})
function applyCustom() {
  const days = dayjs(endDay.value).diff(dayjs(startDay.value), 'day') + 1
  invalid.value = !Number.isFinite(days) || days < 1 || days > 366
  if (!invalid.value) custom.value = { date_from: startDay.value, date_to: endDay.value }
}
let version = 0
async function load() {
  const request = ++version
  busy.value = true
  error.value = false
  try {
    const result = await api.fetch<FamilyReport>('/family/analytics', { query: query.value })
    if (request === version) report.value = result
  } catch {
    if (request === version) error.value = true
  } finally {
    if (request === version) busy.value = false
  }
}
const drillOpen = ref(false)
const drillTitle = ref('')
const drillRows = ref<FamilyReportLine[]>([])
const drillTotal = ref(0)
const drillBusy = ref(false)
const drillError = ref(false)
let drillVersion = 0
let filters: Record<string, unknown> = {}
function drill(group: FamilyGroup, key: string, title: string, override = {}) {
  filters = { ...query.value, group, key, ...override }
  drillVersion++
  drillRows.value = []
  drillTotal.value = 0
  drillTitle.value = title
  drillOpen.value = true
  void loadDrill()
}
function drillBudget(month: string) {
  drill('total', '', monthLabel(month.slice(0, 7)), {
    date_from: month, date_to: dayjs(month).endOf('month').format('YYYY-MM-DD'), scope: 'shared', member_id: undefined,
  })
}
async function loadDrill() {
  const request = drillVersion
  drillBusy.value = true
  drillError.value = false
  try {
    const result = await api.fetch<{ rows: FamilyReportLine[]; total: number }>('/family/analytics/lines', {
      query: { ...filters, offset: drillRows.value.length },
    })
    if (request === drillVersion) {
      drillRows.value.push(...result.rows)
      drillTotal.value = result.total
    }
  } catch {
    if (request === drillVersion) drillError.value = true
  } finally {
    if (request === drillVersion) drillBusy.value = false
  }
}
watch([query, revision], load)
onMounted(() => { void load(); window.addEventListener('focus', load) })
onBeforeUnmount(() => window.removeEventListener('focus', load))
</script>
