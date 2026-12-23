import { createLdContext, useLaunchDarklyStore } from '@/stores/launchdarkly'
import ConfigHelper from '@/util/config-helper'
import KeyCloakService from 'sbc-common-components/src/services/keycloak.services'
import LaunchDarklyService from 'sbc-common-components/src/services/launchdarkly.services'

const user = {
  keycloakGuid: '9d6b4361-9a2c-451a-b5fb-e4ad18216e12',
  firstName: 'BRTEST',
  lastName: '4',
  email: 'brtest4@gov.bc.ca',
  roles: ['public_user', 'admin'],
  loginSource: 'IDIR',
  userName: 'brtest4',
  fullName: 'BRTEST 4'
}

const account = {
  id: '1111',
  label: 'Test Account',
  type: 'ACCOUNT',
  accountType: 'PREMIUM',
  accountStatus: 'ACTIVE',
  urlpath: '/account/1111/settings',
  urlorigin: ''
}

describe('createLdContext', () => {
  it('returns null without a keycloak user id', () => {
    expect(createLdContext(undefined, undefined)).toBeNull()
    expect(createLdContext({ ...user, keycloakGuid: '' } as any, undefined)).toBeNull()
  })

  it('builds a multi-context matching BR dashboard targeting keys', () => {
    expect(createLdContext(user as any, account as any)).toEqual({
      kind: 'multi',
      org: {
        key: '1111',
        accountType: 'PREMIUM',
        accountStatus: 'ACTIVE',
        type: 'ACCOUNT',
        label: 'Test Account',
        appSource: 'Auth Web'
      },
      user: {
        key: user.keycloakGuid,
        firstName: 'BRTEST',
        lastName: '4',
        email: 'brtest4@gov.bc.ca',
        roles: ['public_user', 'admin'],
        loginSource: 'IDIR',
        appSource: 'Auth Web'
      }
    })
  })

  it('falls back to the user key for org when no account is selected', () => {
    const context = createLdContext(user as any, undefined)
    expect(context.org).toEqual({ key: user.keycloakGuid, appSource: 'Auth Web' })
  })
})

// Runs the real SDK and fakes only the network, so an SDK that rejects our context fails here.
describe('useLaunchDarklyStore', () => {
  const originalXhr = window.XMLHttpRequest
  let requestUrls: string[] = []
  let flagValue = true

  class FakeXhr {
    status = 200
    get responseText () { return JSON.stringify({ 'enable-create-api-key': { value: flagValue, version: 1 } }) }
    withCredentials = false
    private onLoad: () => void
    open (method: string, url: string) { requestUrls.push(url) }
    setRequestHeader () {}
    getResponseHeader () { return 'application/json' }
    addEventListener (event: string, listener: () => void) {
      if (event === 'load') this.onLoad = listener
    }

    send () { setTimeout(() => this.onLoad?.()) }
    abort () {}
  }

  const requestedContexts = () => requestUrls
    .map(url => url.match(/\/sdk\/evalx\/[^/]+\/contexts\/([^?]+)/)?.[1])
    .filter(Boolean)
    .map(encoded => JSON.parse(atob(encoded.replace(/-/g, '+').replace(/_/g, '/'))))

  beforeEach(() => {
    requestUrls = []
    flagValue = true
    window.XMLHttpRequest = FakeXhr as any
    vi.spyOn(ConfigHelper, 'getLdClientId').mockReturnValue('test-client-id')
  })

  afterEach(() => {
    useLaunchDarklyStore().$reset()
    window.XMLHttpRequest = originalXhr
    sessionStorage.clear()
    vi.restoreAllMocks()
  })

  it('requests flags for the logged-in user and account', async () => {
    vi.spyOn(KeyCloakService, 'getUserInfo').mockReturnValue(user as any)
    sessionStorage.setItem('CURRENT_ACCOUNT', JSON.stringify(account))

    await useLaunchDarklyStore().init()

    expect(requestedContexts()[0]).toMatchObject({
      kind: 'multi',
      org: { key: '1111', accountType: 'PREMIUM' },
      user: { key: user.keycloakGuid, email: user.email }
    })
    expect(LaunchDarklyService.getFlag('enable-create-api-key')).toBe(true)
  })

  it('reports whether switching accounts changed any flag', async () => {
    vi.spyOn(KeyCloakService, 'getUserInfo').mockReturnValue(user as any)
    sessionStorage.setItem('CURRENT_ACCOUNT', JSON.stringify(account))
    await useLaunchDarklyStore().init()

    sessionStorage.setItem('CURRENT_ACCOUNT', JSON.stringify({ ...account, id: '2222' }))
    flagValue = false
    expect(await useLaunchDarklyStore().refreshFlags()).toBe(true)
    expect(requestedContexts()[1].org.key).toBe('2222')
    expect(await useLaunchDarklyStore().refreshFlags()).toBe(false)
  })

  it('requests anonymous flags when logged out, then identifies the user', async () => {
    const getUserInfo = vi.spyOn(KeyCloakService, 'getUserInfo').mockReturnValue({} as any)
    await useLaunchDarklyStore().init()

    getUserInfo.mockReturnValue(user as any)
    await useLaunchDarklyStore().init()

    expect(requestedContexts().map(context => context.user.key)).toEqual(['anonymous', user.keycloakGuid])
  })
})
