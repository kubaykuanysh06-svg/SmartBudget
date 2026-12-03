<template>
  <div class="space-y-5">
    <h2 class="sb-page-title">{{ tr('Жаңа құпиясөз', 'Новый пароль', 'New password') }}</h2>
    <p v-if="state === 'checking'" role="status" class="text-sm sb-muted">
      {{ tr('Сілтеме тексерілуде…', 'Проверяем ссылку…', 'Checking the link…') }}
    </p>
    <div v-else-if="state === 'invalid' || state === 'error'" class="space-y-4">
      <p role="alert" class="text-sm text-rose-600">
        {{ state === 'invalid'
          ? tr('Сілтеменің мерзімі өткен немесе ол бұрын қолданылған.', 'Ссылка истекла или уже была использована.', 'This link has expired or has already been used.')
          : tr('Сілтемені тексеру мүмкін болмады. Қайта көріңіз.', 'Не удалось проверить ссылку. Попробуйте ещё раз.', 'Could not check the link. Try again.') }}
      </p>
      <UButton v-if="state === 'error'" variant="soft" @click="check">{{ t('Қайталау') }}</UButton>
      <UButton to="/auth/forgot-password">{{ tr('Жаңа сілтеме сұрау', 'Запросить новую ссылку', 'Request a new link') }}</UButton>
    </div>
    <form v-else class="space-y-4" novalidate @submit.prevent="submit">
      <div>
        <label for="new-password" class="mb-1 block text-sm font-medium">{{ tr('Жаңа құпиясөз', 'Новый пароль', 'New password') }}</label>
        <UInput id="new-password" v-model="password" type="password" autocomplete="new-password" required maxlength="128" aria-describedby="new-password-help" />
        <p id="new-password-help" class="mt-1 text-xs sb-muted">
          {{ tr('Кемінде 8 таңба, UTF-8 бойынша ең көбі 72 байт.', 'Минимум 8 символов и максимум 72 байта в UTF-8.', 'At least 8 characters and at most 72 bytes in UTF-8.') }}
        </p>
      </div>
      <div>
        <label for="confirm-password" class="mb-1 block text-sm font-medium">{{ tr('Құпиясөзді қайталаңыз', 'Повторите пароль', 'Repeat your password') }}</label>
        <UInput id="confirm-password" v-model="confirmation" type="password" autocomplete="new-password" required maxlength="128" />
      </div>
      <p v-if="error" role="alert" class="text-sm text-rose-600">{{ error }}</p>
      <UButton type="submit" :loading="busy" block>{{ tr('Жаңа құпиясөзді сақтау', 'Сохранить новый пароль', 'Save new password') }}</UButton>
    </form>
  </div>
</template>

<script setup lang="ts">
definePageMeta({ layout: 'auth' })

const { tr, t, language } = useLanguage()
const auth = useAuth()
const notice = useState('password-reset-success', () => false)
const state = ref<'checking' | 'invalid' | 'valid' | 'error'>('checking')
const password = ref('')
const confirmation = ref('')
const error = ref('')
const busy = ref(false)
let token = ''

async function check() {
  if (!/^[A-Za-z0-9_-]{43}$/.test(token)) {
    state.value = 'invalid'
    return
  }
  state.value = 'checking'
  try {
    await $fetch('/api/auth/password-reset/check', { method: 'POST', body: { token } })
    state.value = 'valid'
  } catch (failure) {
    state.value = [400, 422].includes(getErrorStatus(failure) || 0) ? 'invalid' : 'error'
  }
}

async function submit() {
  if (busy.value) return
  error.value = ''
  if (Array.from(password.value).length < 8 || new TextEncoder().encode(password.value).length > 72) {
    error.value = tr('Құпиясөз кемінде 8 таңбадан тұруы және 72 UTF-8 байттан аспауы керек.', 'Пароль должен содержать от 8 символов и занимать до 72 байтов в UTF-8.', 'Use at least 8 characters and no more than 72 UTF-8 bytes.')
    return
  }
  if (password.value !== confirmation.value) {
    error.value = tr('Екі құпиясөз сәйкес келмейді.', 'Пароли не совпадают.', 'The passwords do not match.')
    return
  }
  busy.value = true
  try {
    await $fetch('/api/auth/password-reset/confirm', {
      method: 'POST', body: { token, password: password.value, password_confirmation: confirmation.value },
    })
    token = ''
    password.value = ''
    confirmation.value = ''
    auth.clearSession()
    notice.value = true
    await navigateTo('/auth/login', { replace: true })
  } catch (failure) {
    if (getErrorStatus(failure) === 400) state.value = 'invalid'
    else error.value = tr('Құпиясөз сақталмады. Өрістерді тексеріп, қайта көріңіз.', 'Не удалось сохранить пароль. Проверьте поля и попробуйте ещё раз.', 'Could not save the password. Check both fields and try again.')
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  const link = new URLSearchParams(window.location.hash.slice(1))
  token = link.get('token') || ''
  const selected = link.get('lang')
  if (selected === 'kk' || selected === 'ru' || selected === 'en') language.value = selected
  void check()
})
</script>

