<template>
  <div>
    <v-divider class="mb-7" />
    <template v-if="paymentIdentifier">
      <p class="mb-2">
        How to pay with online banking:
      </p>
      <ol class="mb-4">
        <li>Sign in to your financial institution's online banking website or app</li>
        <li>Go to the bill payment page</li>
        <li>Add "<strong>BC Registries</strong>" as payee</li>
        <li>
          Enter this payment identifier exactly: <strong>{{ paymentIdentifier }}</strong><br>
          (Your bank may call this field "account number" or "customer number")
        </li>
        <li>Submit your payment for the balance due at least 5 days before the due date.</li>
      </ol>
    </template>
    <p :class="{ 'mb-0': paymentIdentifier }">
      BC Registries and Online Services <strong>must receive payment in full</strong> from your financial
      institution prior to the release of items purchased through this service. Receipt of an online
      banking payment generally takes 3-4 days from when you make the payment with your financial
      institution.
    </p>
    <p
      v-if="!paymentIdentifier"
      class="mb-0"
    >
      Once you save this payment method, check back to view the payment instructions.
    </p>
  </div>
</template>

<script lang="ts">
import { defineComponent } from '@vue/composition-api'

export default defineComponent({
  name: 'OnlineBankingInstructions',
  props: {
    // CFS account number; empty until Online Banking is the saved payment method.
    paymentIdentifier: {
      type: String,
      default: ''
    }
  }
})
</script>
