<template>
  <div class="space-y-5">
    <h2 class="sb-page-title">{{ tr('Құпиясөзді қалпына келтіру', 'Восстановление пароля', 'Reset your password') }}</h2>
    <p v-if="submitted" role="status" class="rounded-lg bg-primary-500/10 px-3 py-2 text-sm">
      {{ tr('Егер бұл пошта тіркелген болса, қалпына келтіру сілтемесін жібереміз', 'Если этот адрес зарегистрирован, мы отправим ссылку для восстановления пароля.', 'If this email address is registered, we’ll send a password reset link.') }}
    </p>
    <form v-else class="space-y-4" novalidate @submit.prevent="submit">
      <p class="text-sm sb-muted">{{ tr('Тіркелу кезінде пайдаланған пошта мекенжайын енгізіңіз.', 'Введите адрес, который использовали при регистрации.', 'Enter the email address you used to register.') }}</p>
      <div>
        <label for="reset-email" class="mb-1 block text-sm font-medium">{{ t('Электрондық пошта') }}</label>
        <UInput id="reset-email" v-model="email" type="email" autocomplete="email" maxlength="320" icon="i-heroicons-envelope" required />
      </div>
      <p v-if="error" role="alert" class="text-sm text-rose-600">{{ error }}</p>
      <UButton type="submit" block :loading="busy">{{ tr('Сілтеме жіберу', 'Отправить ссылку', 'Send link') }}</UButton>
    </form>
    <NuxtLink to="/auth/login" class="sb-text-link inline-block text-sm">{{ tr('Кіру бетіне қайту', 'Вернуться ко входу', 'Back to sign in') }}</NuxtLink>
  </div>
</template>

<script setup lang="ts">
definePageMeta({ layout: 'auth' })

const { t, tr, language } = useLanguage()
const email = ref('')
const busy = ref(false)
const submitted = ref(false)
const error = ref('')

async function submit() {
  if (busy.value) return
  error.value = ''
  const address = email.value.trim()
  const invalidAddress = () => tr('Дұрыс пошта мекенжайын енгізіңіз.', 'Введите корректный адрес электронной почты.', 'Enter a valid email address.')
  if (!/^[^\s@]+@[^\s@]+$/.test(address)) {
    error.value = invalidAddress()
    return
  }
  busy.value = true
  try {
    await $fetch('/api/auth/password-reset/request', { method: 'POST', body: { email: address, language: language.value } })
    submitted.value = true
  } catch (failure) {
    const status = getErrorStatus(failure)
    if (status === 422) error.value = invalidAddress()
    else if (status === 503) {
      error.value = tr('Қалпына келтіру хатын жіберу қызметі қазір қолжетімсіз.', 'Отправка писем для восстановления пароля сейчас недоступна.', 'Password reset email is currently unavailable.')
    } else {
      error.value = tr('Сұрауды жіберу мүмкін болмады. Қайта көріңіз.', 'Не удалось отправить запрос. Попробуйте ещё раз.', 'Could not send the request. Try again.')
    }
  } finally {
    busy.value = false
  }
}
</script>

