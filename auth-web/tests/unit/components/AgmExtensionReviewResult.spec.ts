import { createLocalVue, mount } from '@vue/test-utils'
import AgmExtensionReviewResult from '@/components/auth/staff/agm-extension/AgmExtensionReviewResult.vue'
import Vue from 'vue'
import Vuetify from 'vuetify'
import flushPromises from 'flush-promises'

Vue.use(Vuetify)

const localVue = createLocalVue()
const vuetify = new Vuetify({})

const eligibleMeta = {
  eligibility: {
    eligible: true,
    reasons: [],
    extensionDuration: 6,
    totalApprovedExt: 6,
    expireDateApprovedExt: '2027-03-15'
  },
  goodStanding: true,
  warnings: []
}

const notEligibleMeta = (reasons: Array<string>) => ({
  eligibility: { eligible: false, reasons },
  goodStanding: true,
  warnings: []
})

const getReview = (meta: any, status = 'AWAITING_REVIEW', results = []) => ({
  id: 123,
  status,
  businessIdentifier: 'BC0987322',
  submissionDate: '2026-08-01T19:00:00.000000+00:00',
  results,
  meta
})

// a first AGM that is due on September 15, 2026
const filing = {
  header: {},
  business: {},
  agmExtension: { year: '2026', isFirstAgm: true, extReqForAgmYear: false }
}
const business = { goodStanding: true, foundingDate: '2025-03-15T19:00:00.000000+00:00' }

describe('AgmExtensionReviewResult component', () => {
  let wrapper: any

  const mountComponent = async (review: any, currentBusiness: any = business) => {
    wrapper = mount(AgmExtensionReviewResult, {
      localVue,
      propsData: { review, filing, business: currentBusiness },
      vuetify
    })
    await flushPromises()
  }

  const select = async (id: string) => {
    await wrapper.find(id).trigger('change')
    await flushPromises()
  }

  const lastResult = () => {
    const emitted = wrapper.emitted('review-result')
    return emitted[emitted.length - 1][0]
  }

  // the rendered text with its whitespace collapsed
  const text = (selector: string) => wrapper.find(selector).text().replace(/\s+/g, ' ')

  const errors = () => wrapper.findAll('.v-messages__message').wrappers.map(message => message.text())

  afterEach(() => {
    wrapper.destroy()
  })

  describe('a request the rules grant', () => {
    beforeEach(async () => {
      await mountComponent(getReview(eligibleMeta))
    })

    it('tells staff the business is eligible', () => {
      expect(text('#recommendation')).toBe(
        'Eligible for first extension: The business is eligible for an AGM extension until March 15, 2027.'
      )
      expect(wrapper.find('#recommendation .mdi-check').exists()).toBe(true)
      // only a decline recommendation can be closed
      expect(wrapper.find('#recommendation .v-alert__dismissible').exists()).toBe(false)
    })

    it('starts on Approve with nothing more to enter', () => {
      expect(wrapper.find('label.font-weight-bold').text()).toBe('Decision')
      expect(wrapper.find('#approve-radio').element.checked).toBe(true)
      expect(wrapper.find('#extension-date').exists()).toBe(false)
      expect(wrapper.find('#decline-reason').exists()).toBe(false)

      expect(wrapper.emitted('review-result')).toEqual([
        [{ status: 'APPROVED', comment: '', extensionDate: '' }]
      ])
      expect(wrapper.vm.validate()).toBe(true)
    })

    it('needs a reason when staff decline instead', async () => {
      await select('#decline-radio')

      const textarea = wrapper.find('#decline-reason')
      expect(textarea.element.value).toBe('')
      expect(wrapper.vm.validate()).toBe(false)
      await flushPromises()
      expect(errors()).toEqual(['A decline reason is required'])

      textarea.element.value = '  The directors asked to withdraw the request.  '
      await textarea.trigger('input')

      expect(wrapper.vm.validate()).toBe(true)
      expect(lastResult()).toEqual({
        status: 'REJECTED',
        comment: 'The directors asked to withdraw the request.',
        extensionDate: ''
      })
    })
  })

  it('tells staff which additional extension the business is eligible for', async () => {
    const meta = { ...eligibleMeta, eligibility: { ...eligibleMeta.eligibility, extensionDuration: 3 } }
    // an extension to December 15, 2026 was already granted for this AGM
    const extended = {
      ...filing,
      agmExtension: { ...filing.agmExtension, extReqForAgmYear: true, expireDateCurrExt: '2026-12-15' }
    }
    wrapper = mount(AgmExtensionReviewResult, {
      localVue,
      propsData: { review: getReview(meta), filing: extended, business },
      vuetify
    })
    await flushPromises()

    expect(text('#recommendation')).toBe(
      'Eligible for an additional extension of less than six months: The business is eligible for an ' +
      'additional AGM extension until March 15, 2027, based on the remaining extension entitlement.'
    )
  })

  describe('a request the rules decline', () => {
    beforeEach(async () => {
      await mountComponent(getReview(notEligibleMeta(['REQUEST_PERIOD_EXPIRED'])))
    })

    it('tells staff why, and lets them close the message', async () => {
      expect(text('#recommendation')).toBe(
        'Extension cannot be granted: The request period for this AGM has expired.'
      )
      expect(wrapper.find('#recommendation .mdi-alert').exists()).toBe(true)

      await wrapper.find('#recommendation .v-alert__dismissible').trigger('click')
      await flushPromises()
      expect(wrapper.find('#recommendation').isVisible()).toBe(false)
    })

    it('starts on Decline with the reason filled in', () => {
      expect(wrapper.find('#decline-radio').element.checked).toBe(true)
      expect(wrapper.find('#decline-reason').element.value)
        .toBe('The extension cannot be granted because the request period for this AGM has expired.')
      expect(wrapper.find('#decline-reason').attributes('disabled')).toBeUndefined()
      expect(wrapper.find('#extension-date').exists()).toBe(false)

      expect(wrapper.vm.validate()).toBe(true)
      expect(lastResult()).toEqual({
        status: 'REJECTED',
        comment: 'The extension cannot be granted because the request period for this AGM has expired.',
        extensionDate: ''
      })
    })

    it('needs a date after the current deadline when staff approve instead', async () => {
      await select('#approve-radio')

      expect(wrapper.find('#decline-reason').exists()).toBe(false)
      expect(wrapper.find('#extension-date').element.value).toBe('')
      // the first day staff can pick is the day after the AGM is due
      expect(wrapper.vm.extensionDateMin).toBe('2026-09-16')
      expect(wrapper.vm.pickerDate).toBe('2026-09')

      expect(wrapper.vm.validate()).toBe(false)
      await flushPromises()
      expect(errors()).toEqual(['An AGM extension date is required'])

      await wrapper.setData({ extensionDate: '2026-09-15' })
      expect(wrapper.vm.validate()).toBe(false)
      await flushPromises()
      expect(errors()).toEqual(['The AGM extension date must be after the current AGM deadline.'])

      await wrapper.setData({ extensionDate: '2026-12-15' })
      await flushPromises()
      expect(wrapper.find('#extension-date').element.value).toBe('December 15, 2026')
      expect(wrapper.vm.validate()).toBe(true)
      expect(lastResult()).toEqual({ status: 'APPROVED', comment: '', extensionDate: '2026-12-15' })
    })
  })

  it('lists every reason when the rules decline for several', async () => {
    const review = getReview(notEligibleMeta(['MAXIMUM_EXTENSION_REACHED', 'REQUEST_PERIOD_EXPIRED']))
    await mountComponent(review, { ...business, goodStanding: false })

    expect(text('#recommendation')).toBe(
      'The extension cannot be granted for the following reasons: ' +
      'The business is not in good standing. ' +
      'The request period for this AGM has expired. ' +
      'The business has reached the maximum extension period allowed for this AGM.'
    )
    expect(wrapper.findAll('#recommendation ol li').length).toBe(3)
    expect(wrapper.find('#decline-reason').element.value).toBe(
      'The extension cannot be granted for the following reasons:\n' +
      '1. The business is not in good standing.\n' +
      '2. The request period for this AGM has expired.\n' +
      '3. The business has reached the maximum extension period allowed for this AGM.'
    )
  })

  it('recommends a decline when the business is no longer in good standing', async () => {
    await mountComponent(getReview(eligibleMeta), { ...business, goodStanding: false })

    expect(text('#recommendation')).toBe('Extension cannot be granted: The business is not in good standing.')
    expect(wrapper.find('#decline-radio').element.checked).toBe(true)

    // staff can still approve, starting from the date the rules gave
    await select('#approve-radio')
    expect(wrapper.find('#extension-date').element.value).toBe('March 15, 2027')
    expect(wrapper.vm.validate()).toBe(true)
    expect(lastResult()).toEqual({ status: 'APPROVED', comment: '', extensionDate: '2027-03-15' })
  })

  describe('a request that was declined', () => {
    const results = [
      {
        status: 'REJECTED',
        comments: 'The newest reason.',
        reviewer: 'Staffanie Stafford',
        creationDate: '2026-08-03T19:00:00.000000+00:00'
      },
      {
        status: 'REJECTED',
        comments: 'An older reason.',
        reviewer: 'Staffanie Stafford',
        creationDate: '2026-08-02T19:00:00.000000+00:00'
      }
    ]

    beforeEach(async () => {
      await mountComponent(getReview(eligibleMeta, 'REJECTED', results))
    })

    it('shows the recorded reason, which cannot be changed', () => {
      expect(wrapper.find('#decline-radio').element.checked).toBe(true)
      expect(wrapper.find('#decline-reason').element.value).toBe('The newest reason.')
      expect(wrapper.find('#decline-reason').attributes('disabled')).toBe('disabled')
    })

    it('cannot be declined again', async () => {
      expect(wrapper.vm.validate()).toBe(false)
      await flushPromises()
      expect(errors()).toEqual(['Select Approve to change the decision.'])
    })

    it('can be approved with a date', async () => {
      await select('#approve-radio')

      // the date is always asked for when a decline is changed
      expect(wrapper.find('#extension-date').element.value).toBe('March 15, 2027')
      expect(wrapper.vm.validate()).toBe(true)
      expect(lastResult()).toEqual({ status: 'APPROVED', comment: '', extensionDate: '2027-03-15' })
    })
  })

  describe('a request without a rule result', () => {
    beforeEach(async () => {
      await mountComponent(getReview(undefined))
    })

    it('has no recommendation and no decision to start on', async () => {
      expect(wrapper.find('#recommendation').exists()).toBe(false)
      expect(wrapper.find('#approve-radio').element.checked).toBe(false)
      expect(wrapper.find('#decline-radio').element.checked).toBe(false)

      expect(wrapper.vm.validate()).toBe(false)
      await flushPromises()
      expect(errors()).toEqual(['A decision is required'])
    })

    it('needs a date when staff approve', async () => {
      await select('#approve-radio')

      expect(wrapper.find('#extension-date').exists()).toBe(true)
      expect(wrapper.vm.validate()).toBe(false)
    })
  })
})
