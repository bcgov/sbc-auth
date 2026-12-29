import { createWrapper, expectTextContains, expectTextNotContains } from '../test-utils/vue-test-utils'
import OnlineBankingInstructions from '@/components/auth/common/OnlineBankingInstructions.vue'

describe('OnlineBankingInstructions.vue', () => {
  let wrapper: any

  afterEach(() => {
    wrapper?.destroy()
  })

  it('asks to save first when there is no payment identifier', () => {
    wrapper = createWrapper(OnlineBankingInstructions)

    expectTextContains(wrapper, 'must receive payment in full')
    expectTextContains(wrapper, 'Once you save this payment method, check back to view the payment instructions.')
    expectTextNotContains(wrapper, 'How to pay with online banking:')
  })

  it('shows the steps with the payment identifier', () => {
    wrapper = createWrapper(OnlineBankingInstructions, { paymentIdentifier: '472325' })

    expectTextContains(wrapper, 'How to pay with online banking:')
    expectTextContains(wrapper, 'Go to the bill payment page')
    expectTextContains(wrapper, 'Add "BC Registries" as payee')
    expectTextContains(wrapper, 'Enter this payment identifier exactly: 472325')
    expectTextContains(wrapper, '(Your bank may call this field "account number" or "customer number")')
    expectTextContains(wrapper, 'Submit your payment for the balance due at least 5 days before the due date.')
    expectTextContains(wrapper, 'must receive payment in full')
    expectTextNotContains(wrapper, 'Once you save this payment method')
  })
})
