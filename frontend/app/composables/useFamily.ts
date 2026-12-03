import type { FamilyOperation, FamilyOperationDraft, FamilyOverview, SplitDraft } from '~~/shared/types/family'

export function emptyFamilyOperation(): FamilyOperationDraft {
  return { scope: 'private', payer_id: null, lines: {} }
}

export function familyOperationDraft(operation: FamilyOperation): FamilyOperationDraft {
  const lines: Record<number, SplitDraft> = {}
  operation.items.forEach(({ allocation }, index) => {
    if (allocation) lines[index] = {
      method: allocation.method, members: Object.keys(allocation.shares), amounts: { ...allocation.shares },
      food: allocation.food ?? null,
    }
  })
  return { scope: operation.scope, payer_id: operation.payer_id, lines }
}

export function useFamily() {
  const api = useApi()
  const { tr } = useLanguage()
  const revision = useState('family-revision', () => 0)
  const loadFamily = () => api.fetch<FamilyOverview>('/family')
  const operation = (id: string) => api.fetch<FamilyOperation>(`/family/operations/${id}`)
  const refreshFamily = () => { revision.value++ }
  const visibility = computed(() => [
    { value: 'private', label: tr('Жеке · тек өзіме', 'Личное · только мне', 'Personal · only me') },
    { value: 'personal', label: tr('Жеке · отбасымен бөлісу', 'Личное · поделиться с семьёй', 'Personal · share with family') },
    { value: 'shared', label: tr('Ортақ', 'Общее', 'Shared') },
  ])
  const methods = computed(() => [
    { value: 'unassigned', label: tr('Әзірше бөлмеу', 'Оставить нераспределённым', 'Leave unallocated') },
    { value: 'common', label: tr('Бүкіл отбасыға ортақ', 'На всю семью', 'For the whole family') },
    { value: 'equal', label: tr('Тең бөлу', 'Разделить поровну', 'Split equally') },
    { value: 'exact', label: tr('Нақты сомалар', 'Точные суммы', 'Exact amounts') },
  ])
  function duplicateId(failure: unknown) {
    const detail = (failure as { data?: { detail?: { code?: string; id?: string } } })?.data?.detail
    return detail?.code === 'duplicate_family_receipt' ? detail.id : undefined
  }
  return { revision, refreshFamily, loadFamily, operation, visibility, methods, duplicateId }
}

