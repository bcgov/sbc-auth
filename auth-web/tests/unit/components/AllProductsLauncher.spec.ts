import { Wrapper, createLocalVue, mount } from '@vue/test-utils'
import AllProductsLauncher from '@/components/auth/staff/AllProductsLauncher.vue'
import ConfigHelper from '@/util/config-helper'
import Vuetify from 'vuetify'
import { createI18n } from 'vue-i18n-composable'

describe('AllProductsLauncher.vue', () => {
  let wrapper: Wrapper<any>

  beforeEach(() => {
    const i18n = createI18n({
      locale: 'en',
      messages: {
        en: {
          viewAllProductsLauncherTitle: 'View All Products',
          viewAllProductsLauncherText: 'Open your product dashboard to access all the products selected for your account.',
          viewAllProductsLauncherBtn: 'View All Products'
        }
      }
    })
    wrapper = mount(AllProductsLauncher, { localVue: createLocalVue(), vuetify: new Vuetify({}), i18n })
  })

  afterEach(() => {
    wrapper.destroy()
  })

  it('renders icon, title, text and button', () => {
    expect(wrapper.find('.product-icon__list-border').exists()).toBe(true)
    expect(wrapper.find('h2').text()).toBe('View All Products')
    expect(wrapper.find('p').text())
      .toBe('Open your product dashboard to access all the products selected for your account.')
    expect(wrapper.find('.product-info__btn').text()).toContain('View All Products')
  })

  it('links to the dashboard in account view', () => {
    expect(wrapper.attributes('href')).toBe(`${ConfigHelper.getBcrosDashboardURL()}?useAccountView=true`)
  })
})
