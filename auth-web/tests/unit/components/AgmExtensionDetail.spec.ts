import { createLocalVue, mount } from '@vue/test-utils'
import AgmExtensionDetail from '@/components/auth/staff/agm-extension/AgmExtensionDetail.vue'
import Vue from 'vue'
import Vuetify from 'vuetify'

Vue.use(Vuetify)

const localVue = createLocalVue()
const vuetify = new Vuetify({})

describe('AgmExtensionDetail component', () => {
  let wrapper: any

  const mountComponent = (agmExtension: any) => mount(AgmExtensionDetail, {
    localVue,
    propsData: { filing: { header: {}, business: {}, agmExtension } },
    vuetify
  })

  const rows = () => wrapper.findAll('section').wrappers.map(section => [
    section.find('.row-label').text(),
    section.find('.col-sm-9').text()
  ])

  afterEach(() => {
    wrapper.destroy()
  })

  it('renders a first AGM without an earlier extension', () => {
    wrapper = mountComponent({ year: '2026', isFirstAgm: true, extReqForAgmYear: false })

    expect(rows()).toEqual([
      ['Is this the first AGM?', 'Yes'],
      ['Has an extension been requested for this AGM year already?', 'No']
    ])
  })

  it('renders a later AGM with an earlier extension', () => {
    wrapper = mountComponent({
      year: '2026',
      isFirstAgm: false,
      prevAgmRefDate: '2025-06-15',
      extReqForAgmYear: true,
      expireDateCurrExt: '2027-03-15'
    })

    expect(rows()).toEqual([
      ['Is this the first AGM?', 'No'],
      ['AGM Year', '2026'],
      ['Most recent annual reference date or AGM date', 'June 15, 2025'],
      ['Has an extension been requested for this AGM year already?', 'Yes'],
      ['Date of extension expiry', 'March 15, 2027']
    ])
  })

  it('renders a missing date as unknown', () => {
    wrapper = mountComponent({ year: '2026', isFirstAgm: false, extReqForAgmYear: false })

    expect(wrapper.find('#previous-agm-date').text()).toBe('[Unknown]')
  })

  it('renders nothing for a filing that is not an AGM extension', () => {
    wrapper = mountComponent(undefined)

    expect(wrapper.find('#agm-extension-detail').exists()).toBe(false)
  })
})
