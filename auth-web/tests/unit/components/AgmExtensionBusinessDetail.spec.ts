import { createLocalVue, mount } from '@vue/test-utils'
import AgmExtensionBusinessDetail from '@/components/auth/staff/agm-extension/AgmExtensionBusinessDetail.vue'
import Vue from 'vue'
import Vuetify from 'vuetify'

Vue.use(Vuetify)

const localVue = createLocalVue()
const vuetify = new Vuetify({})

const review = {
  id: 123,
  businessIdentifier: 'BC0987322',
  legalName: 'CEDAR GROVE (OLD NAME) LTD.',
  meta: { goodStanding: false }
}

const business = {
  identifier: 'BC0987322',
  legalName: 'CEDAR GROVE LTD.',
  goodStanding: true,
  // 02:00 UTC on March 1 is still February 29 in Vancouver
  foundingDate: '2024-03-01T02:00:00.000000+00:00'
}

describe('AgmExtensionBusinessDetail component', () => {
  let wrapper: any

  const mountComponent = (propsData: any) => mount(AgmExtensionBusinessDetail, { localVue, propsData, vuetify })

  afterEach(() => {
    wrapper.destroy()
  })

  it('renders the business as it is now', () => {
    wrapper = mountComponent({ review, business })

    const labels = wrapper.findAll('.row-label').wrappers.map(label => label.text())
    expect(labels).toEqual([
      'Business Name', 'Incorporation Number', 'Business in Good Standing', 'Incorporation Date'
    ])
    expect(wrapper.find('#business-name').text()).toBe('CEDAR GROVE LTD.')
    expect(wrapper.find('#incorporation-number').text()).toBe('BC0987322')
    expect(wrapper.find('#good-standing').text()).toBe('Yes')
    expect(wrapper.find('#incorporation-date').text()).toBe('February 29, 2024')
  })

  it('renders a business that is not in good standing', () => {
    wrapper = mountComponent({ review, business: { ...business, goodStanding: false } })

    expect(wrapper.find('#good-standing').text()).toBe('No')
  })

  it('falls back to what the review has', () => {
    wrapper = mountComponent({ review, business: {} })

    expect(wrapper.find('#business-name').text()).toBe('CEDAR GROVE (OLD NAME) LTD.')
    expect(wrapper.find('#incorporation-number').text()).toBe('BC0987322')
    expect(wrapper.find('#good-standing').text()).toBe('No')
    expect(wrapper.find('#incorporation-date').text()).toBe('[Unknown]')
  })
})
