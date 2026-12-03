<template>
  <div class="space-y-4">
    <UCard>
      <template #header><h3 class="sb-section-title">{{ tr('Ортақ сатып алу тізімі', 'Общий список покупок', 'Shared shopping list') }}</h3></template>
      <div class="space-y-3 text-sm">
        <p v-if="error" role="alert" class="text-rose-600">{{ error }}</p>
        <ul v-if="items.length" class="divide-y divide-[var(--sb-line)]">
          <li v-for="item in items" :key="item.id" class="flex flex-wrap items-center justify-between gap-2 py-2">
            <label class="flex min-w-0 items-center gap-2">
              <input type="checkbox" :checked="item.checked" :disabled="editing" @change="toggle(item)">
              <span :class="item.checked ? 'line-through sb-muted' : ''">
                {{ item.product.name }} · {{ item.packs }}
                <span v-if="item.product.package_size" class="sb-muted">× {{ item.product.package_size }} {{ item.product.package_unit }}</span>
              </span>
            </label>
            <div class="flex items-center gap-1">
              <UButton size="xs" color="gray" variant="ghost" icon="i-heroicons-pencil-square" :aria-label="t('Өңдеу')" @click="edit(item)" />
              <UButton size="xs" color="gray" variant="ghost" icon="i-heroicons-trash" :aria-label="tr('Тізімнен өшіру', 'Удалить из списка', 'Remove from list')" :disabled="editing" @click="remove(item.id)" />
            </div>
          </li>
        </ul>
        <p v-else-if="!listBusy" class="sb-muted">{{ tr('Сатып алу тізімі бос.', 'Список покупок пуст.', 'The shopping list is empty.') }}</p>
        <form class="space-y-2 rounded-xl bg-[var(--sb-soft)] p-3" @submit.prevent="save">
          <div class="flex flex-wrap items-end gap-2">
            <label class="min-w-[12rem] flex-1">{{ tr('Тауар атауы', 'Название товара', 'Product name') }}<UInput v-model="product.name" required maxlength="255" /></label>
            <label class="w-32">{{ tr('Қаптама саны', 'Число упаковок', 'Number of packs') }}<UInput v-model="packs" type="number" min="1" max="99" required /></label>
          </div>
          <details :open="showDetails || undefined">
            <summary class="cursor-pointer py-1 font-medium">{{ tr('Сәйкестендіру деректері', 'Данные для сопоставления', 'Product matching details') }}</summary>
            <p class="my-1 text-xs sb-muted">{{ tr('Дәл салыстыру үшін штрихкодты немесе тауардың толық сипаттарын енгіз. Сүттің майлылығын да белгіле.', 'Для точного сравнения укажите штрихкод или полные характеристики товара. Для молока укажите жирность.', 'For an exact match, enter a barcode or full product details. Include the fat percentage for milk.') }}</p>
            <div class="grid gap-2 sm:grid-cols-3">
              <label>{{ tr('Штрихкод', 'Штрихкод', 'Barcode') }}<UInput v-model="product.barcode" inputmode="numeric" maxlength="14" /></label>
              <label>{{ tr('Бренд', 'Бренд', 'Brand') }}<UInput v-model="product.brand" maxlength="120" /></label>
              <label>{{ tr('Түрі', 'Вид', 'Variant') }}<UInput v-model="product.variant" maxlength="120" /></label>
              <label>{{ tr('Майлылығы (%)', 'Жирность (%)', 'Fat (%)') }}<UInput v-model="product.fat_percent" type="number" min="0" max="100" step="0.001" /></label>
              <label>{{ tr('Қаптама көлемі', 'Размер упаковки', 'Package size') }}<UInput v-model="product.package_size" type="number" min="0.001" max="100000" step="0.001" /></label>
              <label>{{ tr('Өлшем', 'Единица', 'Unit') }}<USelect v-model="product.package_unit" :options="packUnits" /></label>
            </div>
          </details>
          <div class="flex flex-wrap gap-2">
            <UButton type="submit" :loading="editing">{{ editId ? t('Сақтау') : tr('Тізімге қосу', 'Добавить в список', 'Add to list') }}</UButton>
            <UButton v-if="editId" type="button" variant="ghost" @click="reset">{{ t('Бас тарту') }}</UButton>
            <UButton to="/deals" variant="ghost">{{ tr('Жеке тауар бағасын салыстыру', 'Сравнить цены отдельных товаров', 'Compare individual products') }}</UButton>
          </div>
        </form>
      </div>
    </UCard>

    <UCard>
      <template #header><h3 class="sb-section-title">{{ tr('Себет бағасын салыстыру', 'Сравнение стоимости корзины', 'Compare basket prices') }}</h3></template>
      <div class="space-y-4 text-sm">
        <div class="flex flex-wrap items-end gap-2">
          <UButton variant="soft" icon="i-heroicons-map-pin" :loading="locating" @click="locate">{{ tr('Орнымды анықтау', 'Определить местоположение', 'Use my location') }}</UButton>
          <label>{{ tr('Радиус (км)', 'Радиус (км)', 'Radius (km)') }}<USelect v-model="radius" :options="[1, 3, 5, 10, 15]" /></label>
        </div>
        <form class="flex flex-wrap items-end gap-2" @submit.prevent="searchPlace">
          <label class="min-w-[12rem] flex-1">{{ tr('Қала немесе аудан', 'Город или район', 'City or district') }}<UInput v-model="address" required minlength="2" maxlength="160" /></label>
          <UButton type="submit" :loading="placeBusy">{{ tr('Орынды іздеу', 'Найти место', 'Find location') }}</UButton>
        </form>
        <p v-if="locationError" role="status" class="text-amber-700 dark:text-amber-300">{{ locationError }}</p>
        <div v-if="places.length" class="flex flex-wrap gap-2">
          <UButton v-for="place in places" :key="place.name + place.lat" variant="outline" color="gray" @click="choose(place)">{{ place.name }}</UButton>
        </div>
        <div v-if="point" class="flex flex-wrap items-center gap-2">
          <strong>{{ selectedName }}</strong>
          <UButton :loading="comparing" :disabled="!items.some(item => !item.checked)" @click="compare">{{ tr('Себетті салыстыру', 'Сравнить корзину', 'Compare basket') }}</UButton>
        </div>
        <p v-if="comparisonError" role="alert" class="text-rose-600">{{ comparisonError }}</p>
        <template v-if="comparison">
          <p v-if="!comparison.available" class="text-amber-700 dark:text-amber-300">{{ tr('Карта дереккөзі уақытша қолжетімсіз.', 'Источник карты временно недоступен.', 'The map source is temporarily unavailable.') }}</p>
          <div v-if="recommendation && comparison.recommendation" class="rounded-xl bg-[var(--sb-soft)] p-3">
            <h4 class="font-bold">{{ tr('Ұсынылған филиал', 'Рекомендуемый филиал', 'Recommended branch') }} · {{ recommendation.name }}</h4>
            <p>{{ money(comparison.recommendation.total) }} · {{ distance(comparison.recommendation.distance_km) }} · {{ evidence(comparison.recommendation.verified) }}</p>
            <p v-if="comparison.recommendation.savings !== null">{{ tr('Ең жақын балама', 'Ближайшая альтернатива', 'Nearest alternative') }} · {{ comparison.recommendation.alternative_name }} · {{ tr('Үнем', 'Экономия', 'Savings') }} {{ money(comparison.recommendation.savings) }}</p>
            <p v-else class="sb-muted">{{ tr('Салыстыруға толық екінші себет табылмады.', 'Вторая полная корзина для сравнения не найдена.', 'No second complete basket was found for comparison.') }}</p>
          </div>
          <p v-else class="sb-muted">{{ tr('Толық себетке жеткілікті дерек табылмады.', 'Недостаточно данных для полной корзины.', 'There is insufficient data for a complete basket.') }}</p>
          <section v-for="branch in comparison.branches" :key="branch.id" class="rounded-lg border border-[var(--sb-line)] p-3">
            <div class="flex justify-between gap-2"><strong>{{ branch.name }}</strong><span>{{ distance(branch.distance_km) }}</span></div>
            <p v-if="branch.address" class="sb-muted">{{ branch.address }}</p>
            <p v-if="branch.total !== null">{{ money(branch.total) }} · {{ evidence(branch.verified) }}</p>
            <p v-else class="text-amber-700 dark:text-amber-300">{{ tr('Жетіспейді немесе баға дерегі жоқ', 'Отсутствует или цена неизвестна', 'Missing or price unavailable') }} · {{ branch.missing.join(', ') }}</p>
            <details v-if="branch.prices.length" class="mt-1 text-xs sb-muted">
              <summary class="cursor-pointer">{{ tr('Себет жолдары', 'Позиции корзины', 'Basket lines') }}</summary>
              <p v-for="row in branch.prices" :key="row.id">{{ row.name }} · {{ money(row.amount) }} · {{ row.day }}</p>
            </details>
          </section>
        </template>
      </div>
    </UCard>
  </div>
</template>

<script setup lang="ts">
import type { BasketComparison, BasketItem } from '~~/shared/types/family'
import type { Place, Point, ProductReference } from '~~/shared/types/shopping'

const { tr, t, language, money, decimal } = useLanguage()
const api = useApi()
const route = useRoute()
const router = useRouter()
const items = ref<BasketItem[]>([])
const listBusy = ref(false)
const editing = ref(false)
const editId = ref('')
const error = ref('')
const emptyProduct = (): ProductReference => ({ name: '', brand: '', barcode: '', variant: '', fat_percent: '', package_size: '', package_unit: '' })
const product = ref(emptyProduct())
const packs = ref<number | string>(1)
const showDetails = ref(false)
const packUnits = computed(() => [
  { value: '', label: '—' }, { value: 'l', label: tr('л', 'л', 'L') }, { value: 'ml', label: tr('мл', 'мл', 'mL') },
  { value: 'kg', label: tr('кг', 'кг', 'kg') }, { value: 'g', label: tr('г', 'г', 'g') }, { value: 'pc', label: tr('дана', 'шт.', 'item') },
])
const point = ref<Point | null>(null)
const radius = ref(3)
const address = ref('')
const selectedName = ref('')
const places = ref<Place[]>([])
const locationError = ref('')
const placeBusy = ref(false)
const locating = ref(false)
const comparing = ref(false)
const comparisonError = ref('')
const comparison = ref<BasketComparison>()
const recommendation = computed(() => comparison.value?.branches.find(row => row.id === comparison.value?.recommendation?.branch))
const distance = (value: number) => decimal(value) + ' ' + tr('км', 'км', 'km')
const evidence = (verified: boolean) => verified
  ? tr('Бүгінгі баға мен қор расталды', 'Цена и наличие подтверждены сегодня', 'Price and stock verified today')
  : tr('Тарихи не расталмаған баға есебі', 'Оценка по прошлым или неподтверждённым ценам', 'Estimate from historical or unverified prices')
let listRequest = 0
let compareRequest = 0

function invalidate() {
  comparison.value = undefined
  comparisonError.value = ''
  comparing.value = false
  compareRequest++
}
async function load() {
  const request = ++listRequest
  listBusy.value = true
  try {
    const result = await api.fetch<BasketItem[]>('/family/basket')
    if (request === listRequest) {
      if (JSON.stringify(items.value) !== JSON.stringify(result)) invalidate()
      items.value = result
    }
  } catch {
    if (request === listRequest) failed()
  } finally { if (request === listRequest) listBusy.value = false }
}
function failed() { error.value = tr('Тізім жаңартылмады. Қайталап көр.', 'Не удалось обновить список. Повторите попытку.', 'Could not update the list. Try again.') }
function reset() { editId.value = ''; product.value = emptyProduct(); packs.value = 1; showDetails.value = false }
function edit(item: BasketItem) { editId.value = item.id; product.value = { ...item.product }; packs.value = item.packs; showDetails.value = true }

async function save() {
  error.value = ''
  editing.value = true
  try {
    const body = { product: Object.fromEntries(Object.entries(product.value).map(([key, value]) => [key, String(value ?? '').trim()])), packs: Number(packs.value), checked: items.value.find(item => item.id === editId.value)?.checked || false }
    await api.fetch(editId.value ? `/family/basket/${editId.value}` : '/family/basket', { method: editId.value ? 'PUT' : 'POST', body })
    reset()
    if (route.query.name) void router.replace({ query: { tab: 'basket' } })
    await load()
  } catch { failed() }
  finally { editing.value = false }
}
async function toggle(item: BasketItem) {
  error.value = ''
  editing.value = true
  try { await api.fetch(`/family/basket/${item.id}`, { method: 'PUT', body: { ...item, checked: !item.checked } }) }
  catch { failed() }
  finally { await load(); editing.value = false }
}
async function remove(id: string) {
  error.value = ''
  editing.value = true
  try {
    await api.fetch(`/family/basket/${id}`, { method: 'DELETE' })
    if (editId.value === id) reset()
    await load()
  } catch { failed() }
  finally { editing.value = false }
}
function fromLink() {
  if (typeof route.query.name !== 'string') return
  reset()
  product.value = Object.fromEntries(Object.keys(emptyProduct()).map(key => [key, typeof route.query[key] === 'string' ? route.query[key] : ''])) as unknown as ProductReference
  const units: Record<string, string> = { л: 'l', мл: 'ml', кг: 'kg', г: 'g', шт: 'pc', дана: 'pc' }
  product.value.package_unit = units[product.value.package_unit || ''] || product.value.package_unit
  showDetails.value = true
}
function choose(place: Place) {
  point.value = { lat: place.lat, lon: place.lon }
  selectedName.value = place.name
  places.value = []
  locationError.value = ''
  invalidate()
}
function locationFallback() {
  locationError.value = tr('Орналасу қолжетімсіз. Қала немесе аудан атауын енгіз.', 'Геолокация недоступна. Укажите город или район.', 'Location is unavailable. Enter a city or district.')
}
function locate() {
  locationError.value = ''
  if (!navigator.geolocation || !window.isSecureContext) { locationFallback(); return }
  locating.value = true
  navigator.geolocation.getCurrentPosition(({ coords }) => {
    locating.value = false
    choose({ lat: coords.latitude, lon: coords.longitude, name: tr('Ағымдағы орын', 'Текущее местоположение', 'Current location') })
  }, () => { locating.value = false; locationFallback() }, { timeout: 10000, maximumAge: 60000 })
}
async function searchPlace() {
  locationError.value = ''
  placeBusy.value = true
  places.value = []
  try {
    const query = address.value.trim()
    if (query.length >= 2) places.value = await api.fetch<Place[]>('/shopping/places', { query: { query, lang: language.value } })
    if (!places.value.length) locationError.value = tr('Орын табылмады. Қала атауын қоса жаз.', 'Место не найдено. Добавьте название города.', 'Location not found. Include the city name.')
  } catch { locationFallback() }
  finally { placeBusy.value = false }
}
async function compare() {
  if (!point.value) return
  const request = ++compareRequest
  comparing.value = true
  comparison.value = undefined
  comparisonError.value = ''
  try {
    const response = await api.fetch<BasketComparison>('/family/basket/compare', { method: 'POST', body: { ...point.value, radius: Number(radius.value) } })
    if (request === compareRequest) comparison.value = response
  } catch {
    if (request === compareRequest) comparisonError.value = tr('Себет бағасы жүктелмеді.', 'Не удалось загрузить цены корзины.', 'Could not load basket prices.')
  } finally { if (request === compareRequest) comparing.value = false }
}
watch(radius, invalidate)
watch(() => route.query.name, fromLink)
onMounted(() => { fromLink(); void load(); window.addEventListener('focus', load) })
onBeforeUnmount(() => window.removeEventListener('focus', load))
</script>
