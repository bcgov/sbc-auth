import { createLocalVue, mount } from '@vue/test-utils'
import AgmExtensionBusinessDetail from '@/components/auth/staff/agm-extension/AgmExtensionBusinessDetail.vue'
import AgmExtensionDetail from '@/components/auth/staff/agm-extension/AgmExtensionDetail.vue'
import AgmExtensionPreviousCorrespondence
  from '@/components/auth/staff/agm-extension/AgmExtensionPreviousCorrespondence.vue'
import AgmExtensionReview from '@/views/auth/staff/AgmExtensionReview.vue'
import AgmExtensionReviewResult from '@/components/auth/staff/agm-extension/AgmExtensionReviewResult.vue'
import BusinessService from '@/services/business.services'
import { EventBus } from '@/event-bus'
import Vue from 'vue'
import VueRouter from 'vue-router'
import Vuetify from 'vuetify'
import flushPromises from 'flush-promises'

Vue.use(Vuetify)

const localVue = createLocalVue()
const vuetify = new Vuetify({})
const router = new VueRouter()

const getReview = (status = 'AWAITING_REVIEW', results = []) => ({
  id: 123,
  filingId: 456,
  filingType: 'agmExtension',
  filingLink: 'https://filingLink',
  businessIdentifier: 'BC0987322',
  legalName: 'CEDAR GROVE LTD.',
  status,
  submitter: 'Joe Enduser',
  submissionDate: '2026-08-01T19:00:00.000000+00:00',
  results,
  meta: {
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
})

const filing = {
  header: {},
  business: {},
  agmExtension: { year: '2026', isFirstAgm: true, extReqForAgmYear: false }
}

const business = {
  identifier: 'BC0987322',
  legalName: 'CEDAR GROVE LTD.',
  goodStanding: true,
  foundingDate: '2025-03-15T19:00:00.000000+00:00'
}

const declined = {
  status: 'REJECTED',
  comments: 'The directors asked to withdraw the request.',
  reviewer: 'Staffanie Stafford',
  creationDate: '2026-08-02T19:00:00.000000+00:00'
}

describe('AgmExtensionReview view', () => {
  let wrapper: any
  let push: any
  let submit: any

  const mountView = async (review: any, reviewFiling: any = filing, reviewBusiness: any = business) => {
    vi.spyOn(BusinessService, 'fetchReview').mockImplementation((): any => {
      return review ? Promise.resolve(review) : Promise.reject(new Error('not found'))
    })
    vi.spyOn(BusinessService, 'fetchFiling').mockImplementation((): any => {
      return reviewFiling ? Promise.resolve(reviewFiling) : Promise.reject(new Error('not found'))
    })
    vi.spyOn(BusinessService, 'searchBusiness').mockImplementation((): any => {
      return reviewBusiness
        ? Promise.resolve({ data: { business: reviewBusiness } })
        : Promise.reject(new Error('not found'))
    })

    wrapper = mount(AgmExtensionReview, {
      localVue,
      propsData: { reviewId: '123' },
      router,
      vuetify
    })

    // wait for things to stabilize
    await flushPromises()
  }

  beforeEach(() => {
    push = vi.spyOn(router, 'push').mockImplementation(() => Promise.resolve() as any)
    submit = vi.spyOn(BusinessService, 'submitAgmExtensionReviewResult').mockResolvedValue({} as any)
    vi.spyOn(EventBus, '$emit')
  })

  afterEach(() => {
    wrapper.destroy()
    vi.restoreAllMocks()
  })

  describe('a request that is awaiting review', () => {
    beforeEach(async () => {
      await mountView(getReview())
    })

    it('fetched the review, the filing and the business', () => {
      expect(BusinessService.fetchReview).toHaveBeenCalledWith(123)
      expect(BusinessService.fetchFiling).toHaveBeenCalledWith('https://filingLink')
      expect(BusinessService.searchBusiness).toHaveBeenCalledWith('BC0987322')
      expect(wrapper.vm.review).toBeTruthy()
      expect(wrapper.vm.filing).toBeTruthy()
      expect(wrapper.vm.business).toEqual(business)
    })

    it('rendered the component', () => {
      expect(wrapper.find('#agm-extension-review').exists()).toBe(true)
      expect(wrapper.find('.notify-dialog').exists()).toBe(true)
      expect(wrapper.find('.view-header').exists()).toBe(true)
      expect(wrapper.find('h1').text()).toBe('Annual General Meeting (AGM) Extension Request')
    })

    it('rendered the business detail', () => {
      const vcard = wrapper.find('#business-detail-vcard')
      expect(vcard.find('header').text()).toBe('Business Detail')
      expect(vcard.findComponent(AgmExtensionBusinessDetail).exists()).toBe(true)
      expect(vcard.find('#business-name').text()).toBe('CEDAR GROVE LTD.')
    })

    it('rendered the extension detail', () => {
      const vcard = wrapper.find('#extension-detail-vcard')
      expect(vcard.find('header').text()).toBe('Extension Detail')
      expect(vcard.findComponent(AgmExtensionDetail).exists()).toBe(true)
      expect(vcard.find('#is-first-agm').text()).toBe('Yes')
    })

    it('rendered the review without correspondence, as nobody has decided yet', () => {
      const vcard = wrapper.find('#agm-extension-review-result-vcard')
      expect(vcard.find('header').text()).toBe('Extension Request Review')
      expect(vcard.findComponent(AgmExtensionReviewResult).exists()).toBe(true)
      expect(vcard.findComponent(AgmExtensionPreviousCorrespondence).exists()).toBe(false)
    })

    it('rendered the actions in their own section below the review', () => {
      const div = wrapper.find('#actions-wrapper')
      expect(wrapper.find('#agm-extension-review-result-vcard #actions-wrapper').exists()).toBe(false)
      expect(div.find('.cancel-btn').text()).toBe('Cancel')
      expect(div.find('.submit-btn').text()).toContain('Submit')
    })

    it('does not count what the page starts on as a change', () => {
      expect(wrapper.vm.reviewResult).toEqual({ status: 'APPROVED', comment: '', extensionDate: '' })
      expect(wrapper.vm.haveUnsavedChanges).toBe(false)
    })

    it('goes back to the staff dashboard on Cancel', async () => {
      await wrapper.find('.cancel-btn').trigger('click')

      expect(submit).not.toHaveBeenCalled()
      expect(push).toHaveBeenCalledWith('/staff/dashboard')
    })

    it('submits the approval the rules recommend', async () => {
      await wrapper.find('.submit-btn').trigger('click')
      await flushPromises()

      expect(submit).toHaveBeenCalledWith(123, 'APPROVED', '', '')
      expect(push).toHaveBeenCalledWith('/staff/dashboard')
      expect(EventBus.$emit).toHaveBeenCalledWith('show-toast', {
        message: 'Review submitted successfully',
        type: 'primary',
        timeout: 3000
      })
      expect(wrapper.vm.isSubmitting).toBe(false)
    })

    it('submits a decline with its reason', async () => {
      await wrapper.find('#decline-radio').trigger('change')
      await flushPromises()
      expect(wrapper.vm.haveUnsavedChanges).toBe(true)

      const textarea = wrapper.find('#decline-reason')
      textarea.element.value = 'The directors asked to withdraw the request.'
      await textarea.trigger('input')

      await wrapper.find('.submit-btn').trigger('click')
      await flushPromises()

      expect(submit).toHaveBeenCalledWith(123, 'REJECTED', 'The directors asked to withdraw the request.', '')
      expect(wrapper.vm.haveUnsavedChanges).toBe(false)
      expect(push).toHaveBeenCalledWith('/staff/dashboard')
    })

    it('does not submit a decline without a reason', async () => {
      await wrapper.find('#decline-radio').trigger('change')
      await flushPromises()

      await wrapper.find('.submit-btn').trigger('click')
      await flushPromises()

      expect(submit).not.toHaveBeenCalled()
      expect(push).not.toHaveBeenCalled()
    })

    it('shows why the API refused the decision', async () => {
      submit.mockRejectedValue({
        response: { data: { message: 'AGM extension date must be after the current AGM deadline.' } }
      })

      await wrapper.find('.submit-btn').trigger('click')
      await flushPromises()

      expect(wrapper.vm.dialogTitle).toBe('Unable to submit review')
      expect(wrapper.vm.dialogText).toBe('AGM extension date must be after the current AGM deadline.')
      expect(push).not.toHaveBeenCalled()
      expect(wrapper.vm.isSubmitting).toBe(false)
    })

    it('shows a general message when the submit fails without a reason', async () => {
      submit.mockRejectedValue(new Error('Network Error'))

      await wrapper.find('.submit-btn').trigger('click')
      await flushPromises()

      expect(wrapper.vm.dialogTitle).toBe('Unable to submit review')
      expect(wrapper.vm.dialogText).toBe('An error occurred while submitting the review. Please try again.')
    })
  })

  it('lets staff approve a request that was declined, with a date', async () => {
    await mountView(getReview('REJECTED', [declined]))

    const vcard = wrapper.find('#agm-extension-review-result-vcard')
    expect(vcard.findComponent(AgmExtensionReviewResult).exists()).toBe(true)
    expect(vcard.findComponent(AgmExtensionPreviousCorrespondence).exists()).toBe(true)
    expect(wrapper.find('#actions-wrapper').exists()).toBe(true)

    // the recorded decline cannot be submitted again
    await wrapper.find('.submit-btn').trigger('click')
    await flushPromises()
    expect(submit).not.toHaveBeenCalled()

    await wrapper.find('#approve-radio').trigger('change')
    await flushPromises()
    await wrapper.find('.submit-btn').trigger('click')
    await flushPromises()

    expect(submit).toHaveBeenCalledWith(123, 'APPROVED', '', '2027-03-15')
  })

  it('shows an approved request as read only', async () => {
    const approved = { ...declined, status: 'APPROVED', comments: null }
    await mountView(getReview('APPROVED', [approved]))

    const vcard = wrapper.find('#agm-extension-review-result-vcard')
    expect(vcard.findComponent(AgmExtensionReviewResult).exists()).toBe(false)
    expect(vcard.findComponent(AgmExtensionPreviousCorrespondence).exists()).toBe(true)
    expect(vcard.findAll('.correspondence').length).toBe(2)
    expect(wrapper.find('#actions-wrapper').exists()).toBe(false)
  })

  it.each([
    ['the review', [null, filing, business]],
    ['the filing', [getReview(), null, business]],
    ['an AGM extension in the filing', [getReview(), { header: {}, business: {}, continuationIn: {} }, business]],
    ['the business', [getReview(), filing, null]]
  ])('shows an error without %s', async (_, [review, reviewFiling, reviewBusiness]) => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    await mountView(review, reviewFiling, reviewBusiness)

    expect(wrapper.find('.view-container').exists()).toBe(false)
    expect(wrapper.vm.isLoading).toBe(false)
    expect(wrapper.vm.dialogTitle).toBe('Unable to load review')
    expect(wrapper.vm.dialogText).toBe('An error occurred while loading the review. Please try again.')

    // closing the dialog goes back to the staff dashboard
    wrapper.vm.onDialogClose()
    expect(push).toHaveBeenCalledWith('/staff/dashboard')
  })
})
