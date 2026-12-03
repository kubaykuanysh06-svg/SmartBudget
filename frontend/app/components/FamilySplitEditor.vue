<template>
  <div class="space-y-3 rounded-xl border border-[var(--sb-line)] p-3 text-sm">
    <div class="grid gap-3 sm:grid-cols-2">
      <label>{{ tr('Операция түрі', 'Вид операции', 'Transaction visibility') }}
        <USelect v-model="scope" :options="visibility" :disabled="disabled" />
      </label>
      <label v-if="scope === 'shared'">{{ tr('Кім төледі', 'Кто заплатил', 'Paid by') }}
        <USelect v-model="payer" :options="members.map(member => ({ value: member.id, label: member.name }))" :disabled="disabled" />
      </label>
    </div>
    <p v-if="scope === 'private'" class="sb-muted">{{ tr('Бұл операцияны өзің ғана көресің.', 'Эту операцию видите только вы.', 'Only you can see this transaction.') }}</p>
    <template v-else-if="lines.length">
      <p v-if="scope === 'shared'" class="sb-muted">{{ tr('Нақты үлестен артылған сома бөлінбей қалады.', 'Остаток после точных долей остаётся нераспределённым.', 'Any amount left after exact shares stays unallocated.') }}</p>
      <details v-for="(line, index) in lines" :key="index" class="rounded-lg bg-[var(--sb-soft)] px-3 py-2">
        <summary class="cursor-pointer font-semibold">
          {{ line.name || tr('Тауар', 'Товар', 'Item') }} · {{ money(line.amount) }}
          <span v-if="scope === 'shared'" class="font-normal sb-muted">· {{ methods.find(method => method.value === lineDraft(index).method)?.label }}</span>
        </summary>
        <div class="mt-2 grid gap-2">
          <label v-if="scope === 'shared'">{{ tr('Бөлу тәсілі', 'Способ деления', 'Split method') }}
            <USelect :model-value="lineDraft(index).method" :options="methods" :disabled="disabled" @update:model-value="change(index, { method: $event as SplitMethod })" />
          </label>
          <label>{{ tr('Азық-түлік есебіне қосу', 'Учитывать как продукты', 'Count as food spending') }}
            <USelect :model-value="foodValue(index)" :options="foodOptions" :disabled="disabled" @update:model-value="change(index, { food: $event === 'auto' ? null : $event === 'yes' })" />
          </label>
          <div v-if="scope === 'shared' && lineDraft(index).method === 'equal'" class="flex flex-wrap gap-3">
            <label v-for="member in members" :key="member.id" class="flex items-center gap-1.5">
              <input type="checkbox" :disabled="disabled" :checked="lineDraft(index).members.includes(member.id)" @change="toggle(index, member.id)">
              {{ member.name }}
            </label>
          </div>
          <div v-if="scope === 'shared' && lineDraft(index).method === 'exact'" class="grid gap-2 sm:grid-cols-3">
            <label v-for="member in members" :key="member.id">{{ member.name }} (₸)
              <UInput type="number" min="0" step="0.01" :disabled="disabled" :model-value="lineDraft(index).amounts[member.id] ?? ''" @update:model-value="setAmount(index, member.id, String($event ?? ''))" />
            </label>
          </div>
          <p v-if="scope === 'shared' && disabled && line.allocation" class="sb-muted">
            {{ Object.entries(line.allocation.shares).map(([id, value]) => (members.find(member => member.id === id)?.name || '—') + ' · ' + money(value)).join(' / ') }}
            <span v-if="Number(line.allocation.unassigned) > 0"> · {{ tr('Бөлінбеген', 'Нераспределённое', 'Unallocated') }} {{ money(line.allocation.unassigned) }}</span>
          </p>
        </div>
      </details>
    </template>
  </div>
</template>

<script setup lang="ts">
import type { FamilyLine, FamilyMember, FamilyOperationDraft, SplitDraft, SplitMethod, Visibility } from '~~/shared/types/family'

const model = defineModel<FamilyOperationDraft>({ required: true })
const props = defineProps<{ members: FamilyMember[]; viewer: string; lines: FamilyLine[]; disabled?: boolean }>()
const { visibility, methods } = useFamily()
const { tr, money } = useLanguage()
const foodOptions = computed(() => [
  { value: 'auto', label: tr('Санат бойынша', 'По категории', 'By category') },
  { value: 'yes', label: tr('Иә', 'Да', 'Yes') },
  { value: 'no', label: tr('Жоқ', 'Нет', 'No') },
])
const scope = computed({
  get: () => model.value.scope,
  set: (value: Visibility) => { model.value = { ...model.value, scope: value } },
})
const payer = computed({
  get: () => model.value.payer_id || props.viewer,
  set: (value: string) => { model.value = { ...model.value, payer_id: value } },
})
const lineDraft = (index: number): SplitDraft => model.value.lines[index] || { method: 'unassigned', members: [], amounts: {} }
function foodValue(index: number) {
  const food = lineDraft(index).food
  return food == null ? 'auto' : food ? 'yes' : 'no'
}
function change(index: number, update: Partial<SplitDraft>) {
  model.value = { ...model.value, lines: { ...model.value.lines, [index]: { ...lineDraft(index), ...update } } }
}
function toggle(index: number, id: string) {
  const selected = lineDraft(index).members
  change(index, { members: selected.includes(id) ? selected.filter(value => value !== id) : [...selected, id] })
}
function setAmount(index: number, id: string, value: string) {
  const amounts = { ...lineDraft(index).amounts }
  if (value.trim()) amounts[id] = value
  else delete amounts[id]
  change(index, { amounts })
}
</script>
