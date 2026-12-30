import { createLocalVue, mount } from '@vue/test-utils'
import AgmExtensionPreviousCorrespondence
  from '@/components/auth/staff/agm-extension/AgmExtensionPreviousCorrespondence.vue'
import Vue from 'vue'
import Vuetify from 'vuetify'

Vue.use(Vuetify)

const localVue = createLocalVue()
const vuetify = new Vuetify({})

const review = {
  id: 123,
  status: 'APPROVED',
  submitter: 'Joe Enduser',
  submissionDate: '2024-07-29T19:00:00.000000+00:00',
  results: [
    {
      status: 'REJECTED',
      comments: 'The request period for this AGM has expired.',
      reviewer: 'Staffanie Stafford',
      creationDate: '2024-07-30T16:30:00.000000+00:00'
    },
    {
      status: 'APPROVED',
      comments: null,
      reviewer: 'Stefan Staffer',
      creationDate: '2024-08-01T23:05:00.000000+00:00'
    }
  ]
}

const filing = { header: { submitter: 'jenduser' }, business: {}, agmExtension: {} }

describe('AgmExtensionPreviousCorrespondence component', () => {
  let wrapper: any

  const mountComponent = (propsData: any) => mount(AgmExtensionPreviousCorrespondence, {
    localVue,
    propsData,
    vuetify
  })

  const correspondences = () => wrapper.findAll('.correspondence').wrappers.map(item => item.text())

  afterEach(() => {
    wrapper.destroy()
  })

  it('renders the label', () => {
    wrapper = mountComponent({ review, filing })

    expect(wrapper.find('#agm-extension-previous-correspondence .row-label').text()).toBe('Previous Correspondence')
  })

  it('lists the decisions newest first, then the request', () => {
    wrapper = mountComponent({ review, filing })

    expect(correspondences()).toEqual([
      'Aug 1, 2024 at 4:05 pm Pacific time, Request Approved, Stefan Staffer',
      'Jul 30, 2024 at 9:30 am Pacific time, Request Declined, Staffanie Stafford',
      'Jul 29, 2024 at 12:00 pm Pacific time, Request Submitted, Joe Enduser'
    ])
  })

  it('takes the submitter from the filing when the review has none', () => {
    wrapper = mountComponent({ review: { ...review, submitter: undefined, results: [] }, filing })

    expect(correspondences()).toEqual([
      'Jul 29, 2024 at 12:00 pm Pacific time, Request Submitted, jenduser'
    ])
  })

  it('leaves out results that are not a decision and names that are missing', () => {
    const results = [
      { status: 'AWAITING_REVIEW', reviewer: 'Nobody', creationDate: '2024-07-29T19:00:00.000000+00:00' },
      { status: 'REJECTED', reviewer: null, creationDate: '2024-07-30T16:30:00.000000+00:00' }
    ]
    wrapper = mountComponent({
      review: { ...review, submitter: undefined, results },
      filing: { ...filing, header: {} }
    })

    expect(correspondences()).toEqual([
      'Jul 30, 2024 at 9:30 am Pacific time, Request Declined',
      'Jul 29, 2024 at 12:00 pm Pacific time, Request Submitted'
    ])
  })
})
