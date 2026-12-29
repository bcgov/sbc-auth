import type { LDClient, LDFlagSet, LDMultiKindContext, LDOptions } from 'launchdarkly-js-client-sdk'
import { reactive, toRefs } from '@vue/composition-api'
import ConfigHelper from '@/util/config-helper'
import { KCUserProfile } from 'sbc-common-components/src/models/KCUserProfile'
import KeyCloakService from 'sbc-common-components/src/services/keycloak.services'
import { SessionStorageKeys } from '@/util/constants'
import { UserSettings } from 'sbc-common-components/src/models/userSettings'
import { defineStore } from 'pinia'
import { initialize } from 'launchdarkly-js-client-sdk'
import { useAccountStore } from 'sbc-common-components/src/stores'

// Same context shape as business-registry-dashboard (connect-launchdarkly.ts).
const APP_SOURCE = 'Auth Web'
const INIT_TIMEOUT_SECONDS = 5

const anonymousContext: LDMultiKindContext = {
  kind: 'multi',
  org: { key: 'anonymous' },
  user: { key: 'anonymous' }
}

export function createLdContext (
  user?: KCUserProfile,
  account?: UserSettings | null
): LDMultiKindContext | null {
  if (!user?.keycloakGuid) {
    return null
  }

  const userContext = {
    key: user.keycloakGuid,
    firstName: user.firstName,
    lastName: user.lastName,
    email: user.email,
    roles: user.roles,
    loginSource: user.loginSource,
    appSource: APP_SOURCE
  }

  const org = account?.id
    ? {
      key: String(account.id),
      accountType: account.accountType,
      accountStatus: account.accountStatus,
      type: account.type,
      label: account.label,
      appSource: APP_SOURCE
    }
    : { key: user.keycloakGuid, appSource: APP_SOURCE }

  return { kind: 'multi', org, user: userContext }
}

function currentAccount (): UserSettings | null {
  const accountStore = useAccountStore()
  if (accountStore.currentAccount) {
    return accountStore.currentAccount
  }
  return JSON.parse(ConfigHelper.getFromSession(SessionStorageKeys.CurrentAccount) || 'null')
}

function currentContext (): LDMultiKindContext | null {
  return createLdContext(KeyCloakService.getUserInfo(), currentAccount())
}

export const useLaunchDarklyStore = defineStore('launchdarkly', () => {
  // Do not put the SDK client in reactive() — Vue 2 will wrap it and break identify().
  let ldClient: LDClient | null = null
  const state = reactive({
    ldFlagSet: {} as LDFlagSet,
    ldInitialized: false
  })

  function persistFlags () {
    state.ldFlagSet = ldClient?.allFlags() || {}
    state.ldInitialized = true
    // Keep sbc-common-components LaunchDarklyService.getFlag() working.
    ConfigHelper.addToSession(SessionStorageKeys.LaunchDarklyFlags, JSON.stringify(state.ldFlagSet))
  }

  async function updateUserContext (): Promise<void> {
    const context = currentContext()
    if (!ldClient || !context) {
      return
    }
    try {
      await ldClient.identify(context)
      persistFlags()
    } catch (error) {
      // eslint-disable-next-line no-console
      console.error('LaunchDarkly context update error:', error)
    }
  }

  // First call creates the client (anonymous if logged out), later calls reidentify.
  async function init (): Promise<void> {
    if (ldClient) {
      return updateUserContext()
    }
    const ldClientId = ConfigHelper.getLdClientId()
    if (!ldClientId) {
      return
    }
    const options: LDOptions = {
      streaming: false,
      useReport: false,
      diagnosticOptOut: true
    }
    try {
      ldClient = initialize(ldClientId, currentContext() || anonymousContext, options)
      // covers flags that arrive after the timeout below
      ldClient.on('initialized', persistFlags)
      await ldClient.waitForInitialization(INIT_TIMEOUT_SECONDS)
      persistFlags()
    } catch (error) {
      // eslint-disable-next-line no-console
      console.error('LaunchDarkly failed to initialize:', error)
    }
  }

  // Returns true when re-identifying changed any flag value.
  async function refreshFlags (): Promise<boolean> {
    const previousFlags = JSON.stringify(state.ldFlagSet)
    await init()
    return JSON.stringify(state.ldFlagSet) !== previousFlags
  }

  function $reset () {
    ldClient = null
    state.ldInitialized = false
    state.ldFlagSet = {}
  }

  return {
    ...toRefs(state),
    init,
    refreshFlags,
    updateUserContext,
    $reset
  }
})
