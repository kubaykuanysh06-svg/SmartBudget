<template>
  <UModal :model-value="true" :prevent-close="busy" :ui="{ width: 'w-full sm:max-w-3xl' }" @update:model-value="close">
    <div class="max-h-[85vh] space-y-4 overflow-auto p-5">
      <div class="flex items-center justify-between gap-3">
        <h3 class="sb-section-title">{{ tr('Операция мәліметтері', 'Данные операции', 'Transaction details') }}</h3>
        <UButton size="sm" color="gray" variant="ghost" icon="i-heroicons-x-mark" :aria-label="t('Жабу')" :disabled="busy" @click="close(false)" />
      </div>
      <p v-if="error" role="alert" class="text-sm text-rose-600">{{ error }}</p>
      <p v-else-if="!operation" class="text-sm sb-muted">{{ t('Жүктелуде…') }}</p>
      <template v-if="operation">
        <div class="rounded-xl bg-[var(--sb-soft)] p-3 text-sm">
          <p class="font-bold">{{ operation.merchant || operation.description }} · {{ money(operation.amount) }}</p>
          <p>{{ operation.day }} · {{ visibility.find(row => row.value === operation?.scope)?.label }}</p>
          <p>{{ tr('Кім төледі', 'Кто заплатил', 'Paid by') }} · {{ nameOf(operation.payer_id) }}</p>
        </div>
        <ul v-if="operation.receipt" class="divide-y divide-[var(--sb-line)] text-sm">
          <li v-for="(line, index) in operation.items" :key="index" class="py-2">
            <p class="flex justify-between gap-3"><strong>{{ line.name }}</strong><span>{{ money(line.amount) }}</span></p>
            <p v-if="line.quantity" class="text-xs sb-muted">{{ line.quantity }} {{ line.unit }} · {{ money(line.price) }} · {{ tr('Жеңілдік', 'Скидка', 'Discount') }} {{ money(line.discount) }}</p>
          </li>
        </ul>
        <FamilySplitEditor v-if="operation.editable || operation.scope === 'shared'" v-model="draft" :members="family.members || []" :viewer="family.viewer_id || ''"
          :lines="operation.type === 'expense' ? operation.items : []" :disabled="busy || !operation.editable" />
        <NuxtLink v-if="duplicateId" :to="{ path: '/family', query: { tab: 'analytics', operation: duplicateId } }" class="text-sm text-primary-600 underline" @click="close(false)">
          {{ tr('Сақталған чекті ашу', 'Открыть сохранённый чек', 'Open the saved receipt') }}
        </NuxtLink>
        <div class="flex flex-wrap justify-end gap-2">
          <UButton v-if="operation.editable && operation.receipt" :to="{ path: '/transactions', query: { receipt: operation.id } }" variant="soft" @click="close(false)">
            {{ tr('Чекті ашу', 'Открыть чек', 'Open receipt') }}
          </UButton>
          <UButton v-if="operation.editable" :loading="busy" @click="save">{{ t('Сақтау') }}</UButton>
        </div>
      </template>
    </div>
  </UModal>
</template>

<script setup lang="ts">
import type { FamilyOperation, FamilyOverview } from '~~/shared/types/family'

const props = defineProps<{ id: string; family: FamilyOverview }>()
const emit = defineEmits<{ close: [] }>()
const { tr, t, money } = useLanguage()
const api = useApi()
const familyApi = useFamily()
const { visibility } = familyApi
const operation = ref<FamilyOperation | null>(null)
const draft = ref(emptyFamilyOperation())
const busy = ref(false)
const error = ref('')
const duplicateId = ref<string>()
const nameOf = (id: string | null) => props.family.members?.find(member => member.id === id)?.name || '—'

function close(open: boolean) {
  if (!open && !busy.value) emit('close')
}

async function load() {
  error.value = ''
  const id = props.id
  operation.value = null
  try {
    const result = await familyApi.operation(id)
    if (props.id !== id) return
    operation.value = result
    draft.value = familyOperationDraft(result)
  } catch {
    if (props.id === id) error.value = tr('Операция ашылмады.', 'Не удалось открыть операцию.', 'Could not open the transaction.')
  }
}
async function save() {
  error.value = ''
  duplicateId.value = undefined
  busy.value = true
  try {
    const value = await api.fetch<FamilyOperation>(`/family/operations/${props.id}`, { method: 'PUT', body: draft.value })
    operation.value = value
    draft.value = familyOperationDraft(value)
    familyApi.refreshFamily()
    emit('close')
  } catch (failure) {
    duplicateId.value = familyApi.duplicateId(failure)
    error.value = duplicateId.value
      ? tr('Бұл чек отбасында сақталған.', 'Этот чек уже сохранён в семье.', 'This receipt is already saved in the family.')
      : tr('Бөлу сақталмады. Таңдалған мүшелерді және сомаларды тексеріңіз.', 'Распределение не сохранено. Проверьте выбранных участников и суммы.', 'The split could not be saved. Check the selected members and amounts.')
  } finally {
    busy.value = false
  }
}
watch(() => props.id, load)
onMounted(load)
</script>
