<template>
  <div class="space-y-4">
    <div class="flex flex-wrap gap-2">
      <UButton :variant="view === 'purchased' ? 'solid' : 'soft'" @click="view = 'purchased'">{{ tr('Сатып алынған азық-түлік', 'Купленные продукты', 'Purchased food') }}</UButton>
      <UButton :variant="view === 'diary' ? 'solid' : 'soft'" @click="view = 'diary'">{{ tr('Тамақтану күнделігі', 'Дневник питания', 'Food diary') }}</UButton>
    </div>
    <p v-if="error" role="alert" class="text-sm text-rose-600">{{ error }}</p>
    <UCard v-if="view === 'purchased'">
      <template #header><h3 class="sb-section-title">{{ tr('Сатып алынған азық-түлік', 'Купленные продукты', 'Purchased food') }}</h3></template>
      <div class="space-y-3">
        <div class="flex flex-wrap items-end gap-2 text-sm">
          <label>{{ tr('Ай', 'Месяц', 'Month') }}<UInput v-model="purchaseMonth" type="month" /></label>
        </div>
        <p v-if="!purchases.length && !purchaseBusy" class="text-sm sb-muted">{{ tr('Бұл айда азық-түлік чектері табылмады.', 'За этот месяц чеки на продукты не найдены.', 'No food receipt lines found for this month.') }}</p>
        <ul class="divide-y divide-[var(--sb-line)] text-sm">
          <li v-for="row in purchases" :key="row.id + '-' + row.index" class="flex flex-wrap items-center justify-between gap-3 py-2">
            <div><strong>{{ row.name }}</strong><p class="sb-muted">{{ row.day }} · {{ row.store }} · {{ row.quantity }} {{ measureLabel(row.unit) }}</p></div>
            <div class="flex flex-wrap items-center gap-2">
              <strong>{{ money(row.amount) }}</strong>
              <UButton size="xs" variant="ghost" @click="emit('operation', row.id)">{{ tr('Чекті ашу', 'Открыть чек', 'Open receipt') }}</UButton>
              <UButton size="xs" variant="soft" @click="startMeal(row.name)">{{ tr('Күнделікке енгізу', 'Записать в дневник', 'Log in diary') }}</UButton>
            </div>
          </li>
        </ul>
        <UButton v-if="purchaseBusy || purchases.length < purchaseTotal" :loading="purchaseBusy" size="sm" variant="soft" @click="loadPurchases(false)">{{ tr('Тағы көрсету', 'Показать ещё', 'Show more') }}</UButton>
      </div>
    </UCard>

    <template v-else>
      <UCard>
        <template #header><h3 class="sb-section-title">{{ tr('Жеке мақсаттар', 'Личные цели', 'Personal goals') }}</h3></template>
        <form class="space-y-3 text-sm" @submit.prevent="saveGoals">
          <label class="flex items-center gap-2"><input v-model="goals.adult" type="checkbox" @change="adultChanged">{{ tr('Мен ересекпін', 'Я совершеннолетний(-яя)', 'I am an adult') }}</label>
          <template v-if="goals.adult">
            <label class="block max-w-sm">{{ tr('Бақылау режимі', 'Режим наблюдения', 'Tracking mode') }}<USelect v-model="goals.mode" :options="modes" /></label>
            <p class="sb-muted">{{ tr('Күндік мақсаттарды қалауыңша енгіз.', 'Введите свои дневные цели при желании.', 'Enter your own daily targets if you choose.') }}</p>
            <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <label v-for="field in fields" :key="field.key">{{ field.label }} ({{ field.unit }})
                <UInput v-model="goals.targets[field.key]" type="number" min="0" max="100000" step="0.001" />
              </label>
            </div>
            <label class="flex items-center gap-2"><input v-model="goals.shared" type="checkbox">{{ tr('Мақсаттарымды отбасымен бөлісу', 'Поделиться целями с семьёй', 'Share my goals with the family') }}</label>
          </template>
          <UButton type="submit" :loading="savingGoals">{{ t('Сақтау') }}</UButton>
          <span v-if="savedGoals" class="ms-2 sb-muted" role="status">{{ tr('Мақсаттар сақталды.', 'Цели сохранены.', 'Goals saved.') }}</span>
        </form>
      </UCard>
      <UCard>
        <template #header><h3 class="sb-section-title">{{ tr('Тамақтану күнделігі', 'Дневник питания', 'Food diary') }}</h3></template>
        <div class="space-y-5">
          <label class="block max-w-xs text-sm">{{ t('Күні') }}<UInput v-model="day" type="date" required /></label>
          <form class="space-y-3 rounded-xl bg-[var(--sb-soft)] p-3 text-sm" @submit.prevent="saveMeal">
            <div class="grid gap-2 sm:grid-cols-[2fr_1fr_1fr]">
              <label>{{ tr('Тағам', 'Продукт или блюдо', 'Food or meal') }}<UInput v-model="meal.name" required maxlength="255" /></label>
              <label>{{ tr('Нақты жеген мөлшер', 'Съеденное количество', 'Amount consumed') }}<UInput v-model="meal.amount" type="number" min="0.001" max="100000" step="0.001" required /></label>
              <label>{{ tr('Өлшем', 'Единица', 'Unit') }}<USelect v-model="meal.unit" :options="units" @update:model-value="meal.basis = ''" /></label>
            </div>
            <label class="block max-w-md">{{ tr('Тағамдық құндылық нені негізге алады', 'На какое количество указана пищевая ценность', 'Nutrition values are given per') }}<USelect v-model="meal.basis" :options="bases" /></label>
            <template v-if="meal.basis">
              <label class="block max-w-md">{{ tr('Дереккөзі (қаптама немесе дерекқор)', 'Источник (упаковка или база данных)', 'Source (package label or database)') }}<UInput v-model="meal.source" required maxlength="255" /></label>
              <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <label v-for="field in fields" :key="field.key">{{ field.label }} ({{ field.unit }})
                  <UInput v-model="meal.nutrients[field.key]" type="number" min="0" max="100000" step="0.001" />
                </label>
              </div>
            </template>
            <UButton type="submit" :loading="mealBusy">{{ tr('Күнделікке қосу', 'Добавить в дневник', 'Add to diary') }}</UButton>
          </form>
          <div v-if="diary" class="grid gap-3 md:grid-cols-2">
            <section v-for="period in totals" :key="period.label" class="rounded-xl border border-[var(--sb-line)] p-3 text-sm">
              <h4 class="mb-2 font-bold">{{ period.label }}</h4>
              <dl class="space-y-1">
                <div v-for="field in fields" :key="field.key" class="flex flex-wrap justify-between gap-x-2">
                  <dt>{{ field.label }}</dt>
                  <dd>{{ period.data[field.key].amount === null ? '—' : decimal(period.data[field.key].amount!) + ' ' + field.unit }}
                    <template v-if="period.data[field.key].target !== null"> / {{ decimal(period.data[field.key].target!) }} {{ field.unit }}</template>
                    <small v-if="period.data[field.key].missing" class="sb-muted"> · {{ tr('Ішінара', 'Неполные данные', 'Partial data') }}</small>
                  </dd>
                </div>
              </dl>
            </section>
          </div>
          <p v-if="diary && !diary.items.length" class="text-sm sb-muted">{{ tr('Бұл күнде күнделік жазбасы жоқ.', 'За этот день записей нет.', 'No diary entries for this day.') }}</p>
          <ul v-if="diary" class="divide-y divide-[var(--sb-line)] text-sm">
            <li v-for="item in diary.items" :key="item.id" class="flex justify-between gap-2 py-2">
              <div><strong>{{ item.name }} · {{ decimal(item.amount) }} {{ measureLabel(item.unit) }}</strong>
                <p class="sb-muted">{{ fields.filter(field => item.consumed[field.key] != null).map(field => field.label + ' ' + decimal(item.consumed[field.key]!) + ' ' + field.unit).join(' · ') }}</p>
                <p v-if="fields.some(field => item.consumed[field.key] == null)" class="text-xs text-amber-700 dark:text-amber-300">{{ tr('Тағамдық дерек толық емес', 'Пищевая ценность указана не полностью', 'Missing nutrition data') }}</p>
                <p v-if="item.source" class="text-xs sb-muted">{{ item.source }}</p>
              </div>
              <UButton type="button" color="gray" variant="ghost" icon="i-heroicons-trash" :disabled="mealBusy" :aria-label="tr('Жазбаны өшіру', 'Удалить запись', 'Delete entry')" @click="remove(item.id)" />
            </li>
          </ul>
        </div>
      </UCard>
    </template>
  </div>
</template>

<script setup lang="ts">
import dayjs from 'dayjs'
import type { FamilyReportLine, Nutrient, NutritionMode, NutritionSettings, Nutrients } from '~~/shared/types/family'
type Stats = Record<Nutrient, { amount: string | null; target: string | null; missing: number }>
type Diary = { day_total: Stats; week_total: Stats; week_from: string; week_to: string; settings: NutritionSettings
  items: { id: string; name: string; amount: string; unit: string; source: string; consumed: Nutrients }[] }
const emit = defineEmits<{ operation: [id: string]; settings: [] }>()
const { tr, t, money, decimal } = useLanguage()
const { revision } = useFamily()
const api = useApi()
const view = ref('purchased')
const day = ref(dayjs().format('YYYY-MM-DD'))
const purchaseMonth = ref(day.value.slice(0, 7))
const purchases = ref<FamilyReportLine[]>([])
const purchaseTotal = ref(0)
const purchaseBusy = ref(false)
const error = ref('')
const diary = ref<Diary>()
const goals = ref<NutritionSettings>({ adult: false, mode: 'monitor', shared: false, targets: {} })
const savingGoals = ref(false)
const savedGoals = ref(false)
const mealBusy = ref(false)
const emptyMeal = () => ({ name: '', amount: '', unit: 'g', basis: '', source: '', nutrients: {} as Nutrients })
const meal = ref(emptyMeal())
const modes = computed<{ value: NutritionMode; label: string }[]>(() => [
  { value: 'monitor', label: tr('Мақсатсыз бақылау', 'Наблюдение без цели', 'Track without a goal') },
  { value: 'gain', label: tr('Салмақ қосу', 'Набор веса', 'Gain weight') },
  { value: 'maintain', label: tr('Салмақты сақтау', 'Поддержание веса', 'Maintain weight') },
  { value: 'lose', label: tr('Салмақ азайту', 'Снижение веса', 'Lose weight') },
])
const measureLabel = (unit: string | null) => ({ g: tr('г', 'г', 'g'), kg: tr('кг', 'кг', 'kg'), ml: tr('мл', 'мл', 'mL'), l: tr('л', 'л', 'L'), pc: tr('дана', 'шт.', 'item') } as Record<string, string>)[unit || ''] || unit || ''
const units = computed(() => ['g', 'kg', 'ml', 'l', 'pc'].map(value => ({ value, label: measureLabel(value) })))
const bases = computed(() => [
  { value: '', label: tr('Дерек жоқ', 'Данных нет', 'No nutrition data') },
  ['g', 'kg'].includes(meal.value.unit) ? { value: '100g', label: '100 ' + measureLabel('g') }
    : meal.value.unit === 'pc' ? { value: 'pc', label: '1 ' + measureLabel('pc') } : { value: '100ml', label: '100 ' + measureLabel('ml') },
])
const fields = computed<{ key: Nutrient; label: string; unit: string }[]>(() => [
  { key: 'kcal', label: tr('Энергия', 'Энергия', 'Energy'), unit: tr('ккал', 'ккал', 'kcal') },
  { key: 'protein', label: tr('Ақуыз', 'Белки', 'Protein'), unit: measureLabel('g') },
  { key: 'fat', label: tr('Май', 'Жиры', 'Fat'), unit: measureLabel('g') },
  { key: 'carbs', label: tr('Көмірсу', 'Углеводы', 'Carbohydrates'), unit: measureLabel('g') },
])
const totals = computed(() => diary.value ? [
  { label: tr('Күндік есеп', 'За день', 'Daily total'), data: diary.value.day_total },
  { label: tr('Апталық есеп', 'За неделю', 'Weekly total') + ' · ' + diary.value.week_from + ' — ' + diary.value.week_to, data: diary.value.week_total },
] : [])
const cleaned = (data: Nutrients) => Object.fromEntries(Object.entries(data).filter(([, value]) => value !== '' && value != null))
function failed() {
  error.value = tr('Деректер жүктелмеді немесе сақталмады. Өрістерді тексеріп, қайталаңыз.', 'Данные не загрузились или не сохранились. Проверьте поля и повторите попытку.', 'Could not load or save the data. Check the fields and try again.')
}
function startMeal(name: string) { meal.value = { ...emptyMeal(), name }; view.value = 'diary' }
function adultChanged() {
  if (!goals.value.adult) goals.value = { adult: false, shared: false, mode: 'monitor', targets: {} }
}
let purchaseVersion = 0
async function loadPurchases(reset: boolean) {
  if (!/^\d{4}-\d{2}$/.test(purchaseMonth.value)) return
  const version = ++purchaseVersion
  if (reset) { purchases.value = []; purchaseTotal.value = 0 }
  purchaseBusy.value = true
  error.value = ''
  try {
    const date_from = purchaseMonth.value + '-01'
    const result = await api.fetch<{ rows: FamilyReportLine[]; total: number }>('/family/analytics/lines', {
      query: { date_from, date_to: dayjs(date_from).endOf('month').format('YYYY-MM-DD'), scope: 'family', group: 'purchased', offset: purchases.value.length },
    })
    if (version === purchaseVersion) { purchases.value.push(...result.rows); purchaseTotal.value = result.total }
  } catch {
    if (version === purchaseVersion) failed()
  } finally {
    if (version === purchaseVersion) purchaseBusy.value = false
  }
}
let goalsLoaded = false
let diaryVersion = 0
async function loadDiary() {
  if (!day.value) return
  const requested = ++diaryVersion
  error.value = ''
  try {
    const data = await api.fetch<Diary>('/family/nutrition', { query: { day: day.value } })
    if (requested !== diaryVersion) return
    diary.value = data
    if (!goalsLoaded) {
      goals.value = { ...goals.value, ...data.settings, targets: { ...data.settings.targets } }
      goalsLoaded = true
    }
  } catch {
    if (requested === diaryVersion) failed()
  }
}
async function saveGoals() {
  error.value = ''
  savedGoals.value = false
  savingGoals.value = true
  try {
    await api.fetch('/family/nutrition', { method: 'PUT', body: { ...goals.value, targets: cleaned(goals.value.targets) } })
    savedGoals.value = true
    emit('settings')
    await loadDiary()
  } catch { failed() }
  finally { savingGoals.value = false }
}
async function saveMeal() {
  error.value = ''
  mealBusy.value = true
  try {
    await api.fetch('/family/nutrition/meals', { method: 'POST', body: {
      ...meal.value, day: day.value, basis: meal.value.basis || null,
      nutrients: meal.value.basis ? cleaned(meal.value.nutrients) : {}, source: meal.value.basis ? meal.value.source : '',
    } })
    meal.value = emptyMeal()
    await loadDiary()
  } catch { failed() }
  finally { mealBusy.value = false }
}
async function remove(id: string) {
  mealBusy.value = true
  try {
    await api.fetch(`/family/nutrition/meals/${id}`, { method: 'DELETE' })
    await loadDiary()
  } catch { failed() }
  finally { mealBusy.value = false }
}
watch([purchaseMonth, revision], () => { if (view.value === 'purchased') void loadPurchases(true) })
watch(day, () => { diary.value = undefined; void loadDiary() })
watch(view, value => { if (value === 'diary') void loadDiary(); else void loadPurchases(true) })
onMounted(() => loadPurchases(true))
</script>
