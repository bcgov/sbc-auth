
import { Account, Permission } from '@/util/constants'
import { createLocalVue, mount, shallowMount } from '@vue/test-utils'
import AccountSettings from '@/views/auth/AccountSettings.vue'
import DeveloperAccess from '@/components/auth/account-settings/advance-settings/DeveloperAccess.vue'
import ExistingAPIKeys from '@/components/auth/account-settings/advance-settings/ExistingAPIKeys.vue'
import LaunchDarklyService from 'sbc-common-components/src/services/launchdarkly.services'

import VueRouter from 'vue-router'
import Vuetify from 'vuetify'
import flushPromises from 'flush-promises'
import { useOrgStore } from '@/stores/org'
import { useUserStore } from '@/stores/user'

const vuetify = new Vuetify({})

// Prevent the warning "[Vuetify] Unable to locate target [data-app]"
document.body.setAttribute('data-app', 'true')

describe('DeveloperAccess.vue', () => {
  let wrapper: any
  let wrapperFactory: any
  const config = {
    'AUTH_API_URL': 'https://localhost:8080/api/v1/11',
    'PAY_API_URL': 'https://pay-api-dev.apps.silver.devops.gov.bc.ca/api/v1',
    'API_DOCUMENTATION_URL': 'https://developer.bcregistry.daxiom.ca/'
  }

  sessionStorage['AUTH_API_CONFIG'] = JSON.stringify(config)

  beforeEach(() => {
    const localVue = createLocalVue()
    localVue.use(VueRouter)
    const router = new VueRouter()

    const $t = vi.fn(() => 'test trans data')

    wrapperFactory = (propsData) => {
      return shallowMount(DeveloperAccess, {
        localVue,
        router,
        vuetify,
        mocks: { $t },
        propsData: {
          ...propsData
        }
      })
    }

    wrapper = wrapperFactory({ userProfile: {} })
  })

  afterEach(() => {
    vi.resetModules()
    vi.clearAllMocks()
    wrapper.destroy()
  })

  it('is a Vue instance', () => {
    expect(wrapper.vm).toBeTruthy()
  })

  it('renders the components properly and DeveloperAccess should be  shown', () => {
    expect(wrapper.findComponent(ExistingAPIKeys).exists()).toBe(true)
    expect(wrapper.find('h2').text()).toBe('Developer Access')
  })

  it.each([
    [false, 'prod', 'developerAccessSubtitle'],
    [true, '', 'developerAccessSubtitle'],
    [true, 'sandbox', 'developerAccessSubtitleSandbox'],
    [true, 'prod', 'developerAccessSubtitleProd']
  ])('with EnableCreateApiKey %s and environment "%s" uses %s', (flag, environment, key) => {
    vi.spyOn(LaunchDarklyService, 'getFlag').mockReturnValue(flag)
    useOrgStore().apiKeysEnvironment = environment as any
    wrapper.destroy()
    wrapper = wrapperFactory({})
    expect(wrapper.vm.$t).toHaveBeenLastCalledWith(key, expect.anything())
  })
})

describe('AccountSettings with Developer Access route', () => {
  let wrapper: any

  const mountAccountSettings = async (orgType: Account) => {
    const orgStore = useOrgStore()
    useUserStore().currentUser = { roles: [] } as any
    orgStore.currentOrganization = {} as any
    vi.spyOn(orgStore, 'syncOrganization').mockImplementation(async () => {
      orgStore.currentOrganization = { id: 1, orgType } as any
      return orgStore.currentOrganization
    })
    vi.spyOn(orgStore, 'syncMembership').mockImplementation(async () => {
      orgStore.permissions = [Permission.VIEW_DEVELOPER_ACCESS]
      return {} as any
    })
    const page = { render: h => h('div') }
    const router = new VueRouter({
      mode: 'abstract',
      routes: [{
        path: '/account/:orgId/settings',
        component: AccountSettings,
        props: true,
        children: [
          { path: 'account-info', name: 'account-info', component: page },
          { path: 'developer-access', name: 'developer-access', component: page }
        ]
      }]
    })
    await router.push('/account/1/settings/developer-access')
    wrapper = mount({ render: h => h('router-view') }, { router, vuetify })
    await flushPromises()
    return router
  }

  afterEach(() => {
    wrapper.destroy()
    vi.restoreAllMocks()
  })

  it('redirects to Account Info on load when the account cannot access Developer Access', async () => {
    const router = await mountAccountSettings(Account.BASIC)
    expect(router.currentRoute.name).toBe('account-info')
  })

  it('redirects to Account Info after switching to an account without access', async () => {
    const router = await mountAccountSettings(Account.PREMIUM)
    expect(router.currentRoute.name).toBe('developer-access')

    useOrgStore().setCurrentOrganization({ id: 2, orgType: Account.BASIC } as any)
    await flushPromises()
    expect(router.currentRoute.name).toBe('account-info')
  })
})
