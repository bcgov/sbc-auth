import { LDFlags, SessionStorageKeys } from '@/util/constants'
import ConfigHelper from '@/util/config-helper'

/**
 * Read a LaunchDarkly flag in a way that supports `false` values.
 *
 * sbc-common-components' LaunchDarklyService.getFlag() uses `||` chaining, so a
 * flag whose value is `false` always falls through to the default value. This
 * helper reads the flag set the LD service stores in session storage on init
 * and checks key existence instead, so `false` is returned correctly.
 */
export function getLdFlag (flagName: string, defaultValue: any = null): any {
  const ldFlags = JSON.parse(ConfigHelper.getFromSession(SessionStorageKeys.LaunchDarklyFlags) || '{}')
  if (flagName in ldFlags) {
    return ldFlags[flagName]
  }
  return defaultValue
}

/**
 * Whether the enable-new-feature flag lists the feature.
 *
 * The flag holds the feature names as a comma-separated string or as an array,
 * and a name is compared whole.
 */
export function isNewFeatureEnabled (feature: string): boolean {
  const flag = getLdFlag(LDFlags.EnableNewFeature)
  const features = typeof flag === 'string' ? flag.split(',') : flag
  return Array.isArray(features) &&
    features.some(value => typeof value === 'string' && value.trim() === feature)
}
