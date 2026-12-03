<template>
  <div class="space-y-5">
    <h2 class="sb-page-title">{{ overview?.family?.name || tr('Отбасы', 'Семья', 'Family') }}</h2>
    <p v-if="error" role="alert" class="text-sm text-rose-600">{{ error }}</p>
    <p v-if="loading && !overview" role="status" class="text-sm sb-muted">{{ t('Жүктелуде…') }}</p>
    <div v-else-if="overview && !overview.family" class="grid gap-3 md:grid-cols-2">
      <UCard>
        <template #header><h3 class="sb-section-title">{{ tr('Отбасы тобын құру', 'Создать семейную группу', 'Create a family group') }}</h3></template>
        <form class="space-y-3 text-sm" @submit.prevent="create">
          <label class="block">{{ tr('Топ атауы', 'Название группы', 'Group name') }}<UInput v-model="name" required maxlength="100" /></label>
          <UButton type="submit" :loading="busy">{{ t('Құру') }}</UButton>
        </form>
      </UCard>
      <UCard>
        <template #header><h3 class="sb-section-title">{{ tr('Отбасыға қосылу', 'Присоединиться к семье', 'Join a family') }}</h3></template>
        <form class="space-y-3 text-sm" @submit.prevent="join">
          <label class="block">{{ tr('Шақыру коды', 'Код приглашения', 'Invitation code') }}<UInput v-model="joinCode" required autocomplete="off" maxlength="64" /></label>
          <UButton type="submit" :loading="busy">{{ tr('Қосылу', 'Присоединиться', 'Join') }}</UButton>
        </form>
      </UCard>
    </div>
    <template v-else-if="overview?.family">
      <nav class="flex flex-wrap gap-2" :aria-label="tr('Отбасы бөлімдері', 'Разделы семьи', 'Family sections')">
        <UButton v-for="view in views" :key="view.value" :variant="tab === view.value ? 'solid' : 'soft'" :aria-current="tab === view.value ? 'page' : undefined"
          :to="{ path: '/family', query: { tab: view.value } }">{{ view.label }}</UButton>
      </nav>
      <div v-if="tab === 'overview'" class="grid gap-4 lg:grid-cols-2">
        <UCard>
          <template #header><h3 class="sb-section-title">{{ tr('Отбасы мүшелері', 'Участники семьи', 'Family members') }}</h3></template>
          <div class="space-y-3 text-sm">
            <ul class="divide-y divide-[var(--sb-line)]">
              <li v-for="member in overview.members" :key="member.id" class="py-2">
                <span class="font-semibold">{{ member.name }}</span>
                <span v-if="member.id === overview.viewer_id" class="ms-2 sb-muted">{{ tr('Өзің', 'Вы', 'You') }}</span>
                <span v-if="member.admin" class="ms-2 sb-muted">{{ tr('Әкімші', 'Администратор', 'Administrator') }}</span>
                <p v-if="member.nutrition?.adult && (member.nutrition.shared || member.id === overview.viewer_id)" class="text-xs sb-muted">
                  {{ modeName(member.nutrition.mode) }}
                  <span v-for="field in targetLabels" :key="field.key">
                    <template v-if="member.nutrition.targets[field.key] != null"> · {{ field.label }} {{ decimal(member.nutrition.targets[field.key]!) }}</template>
                  </span>
                </p>
              </li>
            </ul>
            <div v-if="overview.admin" class="space-y-2">
              <UButton variant="soft" icon="i-heroicons-user-plus" :loading="busy" @click="invite">{{ tr('Шақыру кодын жасау', 'Создать код приглашения', 'Create invitation code') }}</UButton>
              <div v-if="invitation" class="space-y-2 rounded-lg bg-[var(--sb-soft)] p-3">
                <p class="text-xs sb-muted">{{ tr('Код бір рет қолданылады және екі күн жарамды.', 'Код одноразовый и действует два дня.', 'The code works once and expires after two days.') }}</p>
                <label class="block">{{ tr('Шақыру коды', 'Код приглашения', 'Invitation code') }}<UInput :model-value="invitation" readonly class="font-mono" /></label>
                <UButton size="xs" variant="soft" @click="copy">{{ copied ? tr('Көшірілді', 'Скопировано', 'Copied') : tr('Көшіру', 'Скопировать', 'Copy') }}</UButton>
              </div>
            </div>
          </div>
        </UCard>
        <UCard>
          <template #header><h3 class="sb-section-title">{{ tr('Ортақ айлық бюджет', 'Общий месячный бюджет', 'Shared monthly budget') }}</h3></template>
          <div class="space-y-3 text-sm">
            <form v-if="overview.admin" class="flex flex-wrap items-end gap-2" @submit.prevent="saveBudget">
              <label>{{ tr('Ай', 'Месяц', 'Month') }}<UInput v-model="budgetMonth" type="month" required /></label>
              <label>{{ tr('Лимит (₸)', 'Лимит (₸)', 'Limit (₸)') }}<UInput v-model="limit" type="number" min="0" max="999999999999.99" step="0.01" required /></label>
              <UButton type="submit" :loading="busy">{{ t('Сақтау') }}</UButton>
            </form>
            <p v-if="!overview.budgets?.length" class="sb-muted">{{ tr('Ортақ лимит орнатылмаған.', 'Общий лимит ещё не установлен.', 'A shared limit has not been set.') }}</p>
            <ul v-else class="divide-y divide-[var(--sb-line)]">
              <li v-for="budget in overview.budgets" :key="budget.month" class="flex justify-between gap-2 py-2">
                <span>{{ monthLabel(budget.month.slice(0, 7)) }}</span><strong>{{ money(budget.limit) }}</strong>
              </li>
            </ul>
            <UButton :to="{ path: '/family', query: { tab: 'analytics' } }" variant="soft">
              {{ tr('Шығын мен қалдықты көру', 'Посмотреть расходы и остаток', 'View spending and balance') }}
            </UButton>
          </div>
        </UCard>
      </div>
      <FamilyAnalytics v-else-if="tab === 'analytics'" :family="overview" @operation="openOperation" />
      <FamilyNutrition v-else-if="tab === 'nutrition'" @operation="openOperation" @settings="refresh" />
      <FamilyBasket v-else-if="tab === 'basket'" />
      <FamilyOperationDialog v-if="operationId" :id="operationId" :family="overview" @close="closeOperation" />
    </template>
  </div>
</template>

<script setup lang="ts">
import dayjs from 'dayjs'
import type { FamilyOverview, Nutrient, NutritionMode } from '~~/shared/types/family'

const { tr, t, money, decimal, monthLabel } = useLanguage()
const route = useRoute()
const router = useRouter()
const api = useApi()
const familyApi = useFamily()
const overview = ref<FamilyOverview>()
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const name = ref('')
const joinCode = ref('')
const budgetMonth = ref(dayjs().format('YYYY-MM'))
const limit = ref('')
const invitation = ref('')
const copied = ref(false)
const localOperation = ref('')
const tab = computed(() => ['analytics', 'nutrition', 'basket'].includes(String(route.query.tab)) ? String(route.query.tab) : 'overview')
const operationId = computed(() => localOperation.value || (typeof route.query.operation === 'string' ? route.query.operation : ''))
const views = computed(() => [
  { value: 'overview', label: tr('Отбасы және бюджет', 'Семья и бюджет', 'Family and budget') },
  { value: 'analytics', label: tr('Отбасылық аналитика', 'Семейная аналитика', 'Family analytics') },
  { value: 'nutrition', label: tr('Тамақтану', 'Питание', 'Nutrition') },
  { value: 'basket', label: tr('Себет', 'Корзина', 'Basket') },
])
const targetLabels = computed<{ key: Nutrient; label: string }[]>(() => [
  { key: 'kcal', label: tr('ккал', 'ккал', 'kcal') },
  { key: 'protein', label: tr('Ақуыз (г)', 'Белки (г)', 'Protein (g)') },
  { key: 'fat', label: tr('Май (г)', 'Жиры (г)', 'Fat (g)') },
  { key: 'carbs', label: tr('Көмірсу (г)', 'Углеводы (г)', 'Carbs (g)') },
])
function modeName(mode: NutritionMode) {
  return ({
    gain: tr('Салмақ қосу', 'Набор веса', 'Gain weight'),
    maintain: tr('Салмақты сақтау', 'Поддержание веса', 'Maintain weight'),
    lose: tr('Салмақ азайту', 'Снижение веса', 'Lose weight'),
    monitor: tr('Мақсатсыз бақылау', 'Наблюдение без цели', 'Track without a goal'),
  })[mode]
}
function openOperation(id: string) { localOperation.value = id }
function closeOperation() {
  localOperation.value = ''
  if (route.query.operation) void router.replace({ query: { ...route.query, operation: undefined } })
}
function saveFailure() {
  error.value = tr('Деректер жаңартылмады. Өрістерді тексеріп, қайталап көр.', 'Не удалось обновить данные. Проверьте поля и повторите попытку.', 'Could not update the data. Check the fields and try again.')
}
async function refresh() {
  try { overview.value = await familyApi.loadFamily() }
  catch { saveFailure() }
  finally { loading.value = false }
}
async function submit(path: string, method: 'POST' | 'PUT', body: object) {
  error.value = ''
  busy.value = true
  try {
    overview.value = await api.fetch<FamilyOverview>(path, { method, body })
    familyApi.refreshFamily()
  } catch (failure) {
    if (path === '/family/join' && getErrorStatus(failure) === 404) {
      error.value = tr('Шақыру коды жарамсыз немесе мерзімі өткен.', 'Код приглашения недействителен или истёк.', 'The invitation code is invalid or expired.')
    } else saveFailure()
  } finally { busy.value = false }
}
const create = () => submit('/family', 'POST', { name: name.value.trim() })
const join = () => submit('/family/join', 'POST', { code: joinCode.value.trim() })
const saveBudget = () => submit('/family/budget', 'PUT', { month: budgetMonth.value + '-01', limit: limit.value })
async function invite() {
  error.value = ''
  copied.value = false
  busy.value = true
  try {
    const data = await api.fetch<{ code: string }>('/family/invitations', { method: 'POST' })
    invitation.value = data.code
  } catch { saveFailure() }
  finally { busy.value = false }
}
async function copy() {
  try { await navigator.clipboard.writeText(invitation.value); copied.value = true }
  catch { error.value = tr('Кодты өрістен белгілеп көшір.', 'Выделите и скопируйте код из поля.', 'Select and copy the code from the field.') }
}
watch(budgetMonth, value => { limit.value = overview.value?.budgets?.find(budget => budget.month === value + '-01')?.limit || '' })
onMounted(refresh)
</script>
