<template>
  <v-card elevation="0">
    <v-card-text class="heading-info py-7 px-8">
      <h2 class="mb-2">
        Transaction Amount: <span class="ml-2">${{ originalAmount.toFixed(2) }}</span><br>
        Balance Due: <span class="ml-2">${{ totalBalanceDue.toFixed(2) }}</span>
      </h2>
      <template v-if="overCredit">
        <p class="mb-6">
          Transaction will be completed with your account credit.<br>
          You now have <strong>${{ creditBalance.toFixed(2) }} remaining credit</strong> in your account.
        </p>
      </template>
      <template v-else-if="partialCredit">
        <p class="mb-6">
          Payment is partially covered with your account credit: ${{ credit }}<br>
          You now have <strong>${{ creditBalance.toFixed(2) }} remaining credit</strong> in your account.
        </p>
      </template>
      <p
        v-if="!overCredit"
        class="mb-6"
      >
        <strong>Must be paid by {{ paymentDueDate }}</strong><br>
        We must receive your full payment by this date or this transaction will be cancelled.
        Online banking payments can take 2 to 5 days to arrive.
      </p>
      <div
        v-if="!overCredit"
        class="mb-1"
      >
        <span class="payee-name">
          <strong>Payee Name:</strong>
          {{ payeeName }}
        </span>
        <span>
          <strong>Payment Identifier:</strong>
          {{ cfsAccountId }}
        </span>
      </div>
    </v-card-text>
    <v-card-text
      v-if="!overCredit"
      class="pt-7 pb-0 px-8"
    >
      <h3 class="mb-3">
        How to pay with online banking:
      </h3>
      <ol class="mb-5">
        <li>Sign in to your financial institution's online banking website or app</li>
        <li>Go to the bill payment page</li>
        <li>Add <b>"BC Registries"</b> as payee</li>
        <li>
          Make sure this payment identifier is entered exactly: <b>{{ cfsAccountId }}</b><br>
          (Your bank may label this field 'account number' or 'customer number')
        </li>
        <li v-if="paymentSubmitByDate">
          Submit your payment before {{ paymentSubmitByDate }}, because payments take time to process.
        </li>
        <li v-else>
          Submit your payment for the balance due
        </li>
      </ol>
      <v-divider class="my-6" />
    </v-card-text>
  </v-card>
</template>

<script lang="ts">
import { defineComponent, onMounted, reactive, toRefs, watch } from '@vue/composition-api'
import CommonUtils from '@/util/common-util'
import moment from 'moment'

const SUBMIT_BEFORE_DAYS = 5

// Empty once the submit-by day has passed, so step 5 never shows a past date.
function submitByDate (overdueDate?: string): string {
  if (!overdueDate) return ''
  const submitBy = moment.utc(overdueDate).subtract(SUBMIT_BEFORE_DAYS, 'days')
  if (!submitBy.isValid() || submitBy.isBefore(moment())) return ''
  return CommonUtils.formatUtcToPacificDate(submitBy.format('YYYY-MM-DDTHH:mm:ss'), 'MMMM D, YYYY')
}

export default defineComponent({
  name: 'PayWithOnlineBanking',
  props: {
    onlineBankingData: {
      type: Object,
      required: true
    },
    showPayWithOnlyCC: {
      type: Boolean,
      default: false
    }
  },
  setup (props) {
    const state = reactive({
      payWithCreditCard: false,
      totalBalanceDue: 0,
      cfsAccountId: '',
      payeeName: '',
      overCredit: false,
      creditBalance: 0,
      partialCredit: false,
      credit: 0,
      originalAmount: 0,
      paymentDueDate: '',
      paymentSubmitByDate: ''
    })

    const updateOnlineBankingData = () => {
      state.totalBalanceDue = props.onlineBankingData?.totalBalanceDue || 0
      state.payeeName = props.onlineBankingData?.payeeName
      state.cfsAccountId = props.onlineBankingData?.cfsAccountId || ''
      state.overCredit = props.onlineBankingData?.overCredit || false
      state.partialCredit = props.onlineBankingData?.partialCredit || false
      state.creditBalance = props.onlineBankingData?.creditBalance || 0
      state.credit = props.onlineBankingData?.credit || 0
      state.originalAmount = props.onlineBankingData?.originalAmount || 0
      state.paymentDueDate = CommonUtils.formatUtcToPacificDate(props.onlineBankingData?.overdueDate, 'MMMM D, YYYY')
      state.paymentSubmitByDate = submitByDate(props.onlineBankingData?.overdueDate)
    }

    watch(() => props.onlineBankingData, updateOnlineBankingData, { deep: true })

    onMounted(() => {
      updateOnlineBankingData()
    })

    return {
      ...toRefs(state)
    }
  }
})
</script>

<style lang="scss" scoped>
.bcol-payment-card {
  .heading-info {
    background: var(--v-primary-base);
    color: #fff !important;
    h2 {
      color: #fff !important;
    }
    .payee-name {
      padding-right: 16px;
      margin-right: 16px;
      border-right: 1px solid white;
    }
  }
  ol {
    li {
      margin-bottom: 4px;
    }
  }
  .pay-with-credit-card {
    ::v-deep {
      .v-input__slot {
        align-items: flex-start;
      }
      .v-label {
        display: block;
        color: #000;
        .subtxt {
          font-size: .875rem;
          margin-top: 6px;
        }
      }
    }
  }
}
</style>
