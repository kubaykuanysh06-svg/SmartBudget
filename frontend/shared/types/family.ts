import type { ProductReference } from './shopping'

export type Visibility = 'private' | 'personal' | 'shared'
export type SplitMethod = 'unassigned' | 'equal' | 'exact' | 'common'
export interface SplitDraft { method: SplitMethod; members: string[]; amounts: Record<string, string>; food?: boolean | null }
export interface FamilyOperationDraft { scope: Visibility; payer_id: string | null; lines: Record<number, SplitDraft> }
export interface FamilyAllocation { method: SplitMethod; shares: Record<string, string>; common: string; unassigned: string; food?: boolean | null }
export interface FamilyLine {
  name: string
  amount: string
  quantity?: string | null
  unit?: string | null
  price?: string | null
  discount?: string | null
  allocation?: FamilyAllocation | null
}
export interface FamilyOperation {
  id: string; editable: boolean; scope: Visibility; payer_id: string | null; owner_id: string; type: string
  receipt: boolean; merchant: string | null; description: string; day: string; amount: string; items: FamilyLine[]
}
export type Nutrient = 'kcal' | 'protein' | 'fat' | 'carbs'
export type Nutrients = Partial<Record<Nutrient, string | null>>
export type NutritionMode = 'gain' | 'maintain' | 'lose' | 'monitor'
export interface NutritionSettings { adult: boolean; mode: NutritionMode; shared: boolean; targets: Nutrients }
export interface FamilyMember { id: string; name: string; admin: boolean; nutrition?: NutritionSettings | null }
export interface FamilyBudget { month: string; limit: string; spent: string; remaining: string }
export interface FamilyOverview {
  family: { id: string; name: string } | null
  viewer_id?: string; admin?: boolean; members?: FamilyMember[]
  budgets?: Pick<FamilyBudget, 'month' | 'limit'>[]
}
export type FamilyScope = 'family' | 'shared' | 'member'
export type FamilyGroup = 'total' | 'food' | 'person' | 'product' | 'store' | 'category' | 'common' | 'unassigned'
export interface FamilyChange { current: string; previous: string; difference: string; percent: string | null }
export interface FamilyRow { key: string; amount: string }
export interface FamilyReport {
  total: FamilyChange; food: FamilyChange; previous_from: string; previous_to: string; count: number
  people: FamilyRow[]; stores: FamilyRow[]; categories: FamilyRow[]; common: string; unassigned: string; budgets: FamilyBudget[]
  products: (FamilyChange & { key: string; name: string; movement: { price_effect: string; quantity_effect: string } | null })[]
}
export interface FamilyReportLine { id: string; index: number; name: string; day: string; store: string; amount: string; quantity: string | null; unit: string | null }
export interface BasketItem { id: string; product: ProductReference; packs: number; checked: boolean }
export interface BasketPrice { id: string; name: string; address: string; distance_km: number; total: string | null; missing: string[]; verified: boolean; prices: { id: string; name: string; amount: string; day: string }[] }
export interface BasketComparison {
  branches: BasketPrice[]; available: boolean
  recommendation: { branch: string; total: string; verified: boolean; distance_km: number; alternative_name: string | null; savings: string | null } | null
}

