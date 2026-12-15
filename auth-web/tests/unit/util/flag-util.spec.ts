import { getLdFlag, isNewFeatureEnabled } from '@/util/flag-util'
import { SessionStorageKeys } from '@/util/constants'

describe('getLdFlag', () => {
  afterEach(() => {
    sessionStorage.removeItem(SessionStorageKeys.LaunchDarklyFlags)
  })

  it('returns a false flag value instead of the default', () => {
    sessionStorage.setItem(SessionStorageKeys.LaunchDarklyFlags, JSON.stringify({ 'disable-account-linking': false }))
    expect(getLdFlag('disable-account-linking', true)).toBe(false)
  })

  it('returns the default when the flag is missing', () => {
    expect(getLdFlag('disable-account-linking', true)).toBe(true)
  })
})

describe('isNewFeatureEnabled', () => {
  const setNewFeatures = (newFeatures: unknown) => sessionStorage.setItem(
    SessionStorageKeys.LaunchDarklyFlags,
    JSON.stringify({ 'enable-new-feature': newFeatures })
  )

  afterEach(() => {
    sessionStorage.removeItem(SessionStorageKeys.LaunchDarklyFlags)
  })

  it.each([
    ['a comma-separated string', 'featureA, featureB'],
    ['a string with one name', 'featureB'],
    ['an array', ['featureA', 'featureB']]
  ])('finds a feature listed in %s', (_, newFeatures) => {
    setNewFeatures(newFeatures)
    expect(isNewFeatureEnabled('featureB')).toBe(true)
  })

  it.each([
    ['an empty string', ''],
    ['an empty array', []],
    ['other features', 'featureA,featureC'],
    ['a longer name that contains it', 'featureBExtra'],
    ['a value that is not a list', true]
  ])('does not find a feature in %s', (_, newFeatures) => {
    setNewFeatures(newFeatures)
    expect(isNewFeatureEnabled('featureB')).toBe(false)
  })

  it('does not find a feature when the flag is missing', () => {
    expect(isNewFeatureEnabled('featureB')).toBe(false)
  })
})
