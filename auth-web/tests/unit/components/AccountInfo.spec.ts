import { AccountStatus, LDFlags, Role } from '@/util/constants'
import { RouterLinkStub, createLocalVue, mount, shallowMount } from '@vue/test-utils'

import AccountInfo from '@/components/auth/account-settings/account-info/AccountInfo.vue'
import LaunchDarklyService from 'sbc-common-components/src/services/launchdarkly.services'
import OrgService from '@/services/org.services'
import Steppable from '@/components/auth/common/stepper/Steppable.vue'
import Vue from 'vue'
import VueRouter from 'vue-router'
import Vuetify from 'vuetify'
import can from '@/directives/can'
import flushPromises from 'flush-promises'
import { useOrgStore } from '@/stores/org'
import { useUserStore } from '@/stores/user'

document.body.setAttribute('data-app', 'true')

Vue.use(VueRouter)
const router = new VueRouter()

describe('AccountInfo.vue', () => {
  let wrapper: any
  const localVue = createLocalVue()
  localVue.directive('can', can)
  const vuetify = new Vuetify({})

  const config = {
    'AUTH_API_URL': 'https://localhost:8080/api/v1/11',
    'PAY_API_URL': 'https://pay-api-dev.apps.silver.devops.gov.bc.ca/api/v1'
  }
  sessionStorage['AUTH_API_CONFIG'] = JSON.stringify(config)

  beforeEach(() => {
    const orgStore = useOrgStore()
    const userStore = useUserStore()
    orgStore.currentOrganization = {
      name: 'testOrg',
      statusCode: AccountStatus.ACTIVE,
      orgStatus: AccountStatus.ACTIVE,
      id: 1234
    } as any
    orgStore.currentMembership = {} as any
    orgStore.permissions = ['CHANGE_ADDRESS', 'CHANGE_ORG_NAME', 'VIEW_ADDRESS', 'VIEW_ADMIN_CONTACT']

    OrgService.getContactForOrg = vi.fn().mockResolvedValue({
      data: {
        contacts: []
      }
    })

    userStore.currentUser = {
      roles: [Role.Staff, Role.StaffSuspendAccounts]
    } as any
    vi.resetModules()
    vi.clearAllMocks()
  })

  afterAll(() => {
    wrapper.destroy()
  })

  it('is a Vue instance', () => {
    wrapper = shallowMount(AccountInfo, {
      localVue,
      vuetify,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => {
          return {
            id: 1
          }
        })
      },
      stubs: {
        'v-btn': {
          template: '<button v-on="$listeners"></button>'
        },
        ModalDialog: true
      }
    })
    expect(wrapper.vm).toBeTruthy()
  })

  it('suspend button click invokes showSuspendAccountDialog method', () => {
    wrapper = shallowMount(AccountInfo, {
      localVue,
      vuetify,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => {
          return {
            id: 1
          }
        })
      },
      stubs: {
        'v-btn': {
          template: '<button v-on="$listeners"></button>'
        },
        ModalDialog: true
      }
    })
    const stub = vi.fn()
    wrapper.setMethods({ showSuspendAccountDialog: stub })
    wrapper.find('.suspend-account-btn').trigger('click')
    expect(wrapper.vm.showSuspendAccountDialog).toBeCalled()
  })

  it('Account status and number displayed properly', async () => {
    wrapper = shallowMount(AccountInfo, {
      localVue,
      vuetify,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => {
          return {
            id: 1
          }
        })
      }
    })
    const orgStore = useOrgStore()
    expect(orgStore.currentOrganization.name).toBe('testOrg')
    expect(wrapper.find("[data-test='btn-suspend-account']").text()).toBe('Suspend Account')
    orgStore.setCurrentOrganization({
      name: 'testOrg_suspended',
      statusCode: AccountStatus.SUSPENDED,
      orgStatus: AccountStatus.SUSPENDED,
      id: 1234
    })
    useUserStore().currentUser = {
      roles: [Role.Staff, Role.StaffManageAccounts]
    } as any
    await flushPromises()

    wrapper = shallowMount(AccountInfo, {
      localVue,
      vuetify,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => {
          return {
            id: 1
          }
        })
      }
    })
    expect(orgStore.currentOrganization.name).toBe('testOrg_suspended')
    expect(wrapper.find("[data-test='btn-suspend-account']").text()).toBe('Unsuspend Account')
    expect(wrapper.find("[data-test='div-account-number']").text()).toBe('1234')
  })

  it('Unsuspend button hidden for suspend_accounts without manage_accounts', async () => {
    const orgStore = useOrgStore()
    orgStore.setCurrentOrganization({
      name: 'testOrg_suspended',
      statusCode: AccountStatus.SUSPENDED,
      orgStatus: AccountStatus.SUSPENDED,
      id: 1234
    })
    await flushPromises()

    wrapper = shallowMount(AccountInfo, {
      localVue,
      vuetify,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => {
          return {
            id: 1
          }
        })
      }
    })
    expect(wrapper.find("[data-test='btn-suspend-account']").exists()).toBe(false)
  })

  it('Account Info color code', () => {
    wrapper = shallowMount(AccountInfo, {
      localVue,
      vuetify,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => {
          return {
            id: 1
          }
        })
      }
    })
    const orgStore = useOrgStore()
    let statusColor = wrapper.vm.getStatusColor(orgStore.currentOrganization.orgStatus)
    expect(statusColor).toBe('green')
    let getDialogStatusButtonColor = wrapper.vm.getDialogStatusButtonColor(
      orgStore.currentOrganization.orgStatus)
    expect(getDialogStatusButtonColor).toBe('error')
    orgStore.setCurrentOrganization({
      name: 'testOrg_suspended',
      statusCode: AccountStatus.SUSPENDED,
      orgStatus: AccountStatus.SUSPENDED,
      id: 1234
    })
    statusColor = wrapper.vm.getStatusColor(orgStore.currentOrganization.orgStatus)
    expect(statusColor).toBe('error')
    getDialogStatusButtonColor = wrapper.vm.getDialogStatusButtonColor(orgStore.currentOrganization.orgStatus)
    expect(getDialogStatusButtonColor).toBe('green')
  })

  it('Suspension reason code enables suspend button', () => {
    const MyStub = {
      template: '<div />'
    }
    const $t = () => `test`

    wrapper = mount(AccountInfo, {
      localVue,
      vuetify,
      router,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => {
          return {
            id: 1
          }
        })
      },
      stubs: {
        'BaseAddressForm': MyStub,
        'OrgAdminContact': MyStub,
        'LinkedBCOLBanner': MyStub,
        'v-btn': {
          template: '<button v-on="$listeners"></button>'
        }
      },
      mocks: { $t }
    })
    expect(wrapper.find("[data-test='modal-suspend-account']").exists()).toBe(true)
    expect(wrapper.vm.isSuspensionReasonFormValid).toBeFalsy()

    wrapper.vm.selectedSuspensionReasonCode = 'Fraudulent'
    const stub = vi.fn().mockImplementation(() => { wrapper.vm.isSuspensionReasonFormValid = true })

    wrapper.setMethods({ showSuspendAccountDialog: stub })
    wrapper.find('.suspend-account-btn').trigger('click')
    expect(wrapper.vm.isSuspensionReasonFormValid).toBeTruthy()
  })

  it('creates correct requestBody with businessSize and businessType', async () => {
    const orgStore = useOrgStore()
    const mockUpdateOrg = vi.fn()
    orgStore.updateOrg = mockUpdateOrg

    wrapper = shallowMount(AccountInfo, {
      localVue,
      vuetify,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => ({ id: 1 }))
      }
    })

    wrapper.setData({
      accountDetails: {
        name: 'New Name',
        branchName: 'New Branch',
        isBusinessAccount: true,
        businessSize: '1',
        businessType: 'CORPORATION'
      },
      currentOrganization: {
        name: 'Old Name',
        isBusinessAccount: false
      }
    })

    await wrapper.vm.updateDetails()

    expect(mockUpdateOrg).toHaveBeenCalledWith({
      name: 'New Name',
      branchName: 'New Branch',
      isBusinessAccount: true,
      businessSize: '1',
      businessType: 'CORPORATION'
    })

    wrapper.setData({
      accountDetails: {
        name: 'New Name 2',
        isBusinessAccount: false
      },
      currentOrganization: {
        name: 'New Name',
        branchName: 'New Branch',
        isBusinessAccount: true,
        businessSize: '1',
        businessType: 'CORPORATION'
      }
    })

    await wrapper.vm.updateDetails()

    expect(mockUpdateOrg).toHaveBeenCalledWith({
      name: 'New Name 2',
      isBusinessAccount: false
    })
  })

  describe('Terms of Use section', () => {
    afterEach(() => {
      wrapper?.destroy()
    })

    const mountAccountInfo = () => shallowMount(AccountInfo, {
      localVue,
      vuetify,
      mixins: [Steppable],
      methods: {
        getAccountFromSession: vi.fn(() => ({ id: 1 }))
      },
      stubs: { RouterLink: RouterLinkStub }
    })

    beforeEach(() => {
      LaunchDarklyService.getFlag = vi.fn((flag: string) => flag === LDFlags.EnableCreateApiKey)
    })

    it('does not load API terms when the create API key flag is off', async () => {
      LaunchDarklyService.getFlag = vi.fn().mockReturnValue(false)
      const getApiTermsStatus = vi.fn().mockResolvedValue({ isAccepted: true })
      useOrgStore().getApiTermsStatus = getApiTermsStatus as any
      wrapper = mountAccountInfo()
      await flushPromises()

      expect(getApiTermsStatus).not.toHaveBeenCalled()
      expect(wrapper.find('[data-test="link-api-terms-of-use"]').exists()).toBe(false)
    })

    it('always links to the account terms of use', async () => {
      useOrgStore().getApiTermsStatus = vi.fn().mockResolvedValue({ isAccepted: false }) as any
      wrapper = mountAccountInfo()
      await flushPromises()

      const link = wrapper.find('[data-test="link-terms-of-use"]')
      expect(link.props('to')).toEqual({ name: 'terms-of-use', params: { termsType: 'account' } })
      expect(wrapper.find('[data-test="terms-of-use-accepted-date"]').text()).toBe('N/A')
    })

    it('hides API terms link when the API terms are not accepted', async () => {
      const getApiTermsStatus = vi.fn().mockResolvedValue({ isAccepted: false })
      useOrgStore().getApiTermsStatus = getApiTermsStatus as any
      wrapper = mountAccountInfo()
      await flushPromises()

      expect(getApiTermsStatus).toHaveBeenCalledWith(1234)
      expect(wrapper.find('[data-test="link-api-terms-of-use"]').exists()).toBe(false)
    })

    it('shows the API terms link and accepted date when the API terms are accepted', async () => {
      useOrgStore().getApiTermsStatus = vi.fn().mockResolvedValue({
        isAccepted: true,
        acceptedOn: '2026-03-15T10:00:00'
      }) as any
      wrapper = mountAccountInfo()
      await flushPromises()

      const link = wrapper.find('[data-test="link-api-terms-of-use"]')
      expect(link.exists()).toBe(true)
      expect(link.props('to')).toEqual({ name: 'terms-of-use', params: { termsType: 'api' }, query: {} })
      expect(wrapper.find('[data-test="api-terms-accepted-date"]').text()).toBe('March 15, 2026')
    })

    it('links to the accepted version of the API terms', async () => {
      useOrgStore().getApiTermsStatus = vi.fn().mockResolvedValue({
        isAccepted: false,
        acceptedVersionId: '1',
        acceptedOn: '2026-03-15T10:00:00'
      }) as any
      wrapper = mountAccountInfo()
      await flushPromises()

      expect(wrapper.find('[data-test="link-api-terms-of-use"]').props('to')).toEqual({
        name: 'terms-of-use',
        params: { termsType: 'api' },
        query: { versionId: '1' }
      })
    })

    it('shows the API terms link with N/A when no accepted date is returned', async () => {
      useOrgStore().getApiTermsStatus = vi.fn().mockResolvedValue({ isAccepted: true, acceptedOn: null }) as any
      wrapper = mountAccountInfo()
      await flushPromises()

      expect(wrapper.find('[data-test="link-api-terms-of-use"]').exists()).toBe(true)
      expect(wrapper.find('[data-test="api-terms-accepted-date"]').text()).toBe('N/A')
    })

    it('hides API terms link when loading the terms fails', async () => {
      useOrgStore().getApiTermsStatus = vi.fn().mockRejectedValue(new Error('403')) as any
      wrapper = mountAccountInfo()
      await flushPromises()

      expect(wrapper.find('[data-test="link-terms-of-use"]').exists()).toBe(true)
      expect(wrapper.find('[data-test="link-api-terms-of-use"]').exists()).toBe(false)
    })
  })
})
