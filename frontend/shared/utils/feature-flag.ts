import { DEPLOY_ENVS, type DeployEnv } from "#shared/constants/deploy-env"
import {
  DISABLED,
  ENABLED,
  type FeatureState,
  FLAG_STATUSES,
  type FlagStatus,
  OFF,
  ON,
  SWITCHABLE,
} from "#shared/constants/feature-flag"
import type { FeatureFlag, FeatureFlagRecord } from "#shared/types/feature-flag"

/**
 * Get the status of the flag. If the flag status is environment dependent, this
 * function will use the flag status for the current environment based on the
 * value from the runtime config.
 *
 * @param flag - the flag for which to get the status
 * @param deploymentEnv - the current deployment environment
 * @param onWarn - optional logger callback for invalid flag status warnings
 */
export const getFlagStatus = (
  flag: FeatureFlagRecord,
  deploymentEnv: DeployEnv,
  onWarn: (message: string) => void = console.warn
): FlagStatus => {
  if (typeof flag.status === "string") {
    if (!FLAG_STATUSES.includes(flag.status as FlagStatus)) {
      onWarn(`Invalid ${flag.description} flag status: ${flag.status}`)
      return DISABLED
    }
    return flag.status as FlagStatus
  } else {
    const envIndex = DEPLOY_ENVS.indexOf(deploymentEnv)
    if (envIndex === -1) {
      onWarn(`Unknown deployment environment: ${deploymentEnv}`)
      return DISABLED
    }
    for (let i = envIndex; i < DEPLOY_ENVS.length; i += 1) {
      if (DEPLOY_ENVS[i] in flag.status) {
        if (
          !FLAG_STATUSES.includes(flag.status[DEPLOY_ENVS[i]] as FlagStatus)
        ) {
          onWarn(
            `Invalid ${flag.description} flag status: ${flag.status[DEPLOY_ENVS[i]]}`
          )
          return DISABLED
        }
        return flag.status[DEPLOY_ENVS[i]] as FlagStatus
      }
    }
  }
  return DISABLED
}

/**
 * Get the state of the feature based on the status of the feature flag and the
 * preferences of the user.
 *
 * @param flag - the flag for which to get the state
 * @param deploymentEnv - the current deployment environment
 * @param onWarn - optional logger callback for invalid flag status warnings
 */
export const getFeatureState = (
  flag: FeatureFlag | FeatureFlagRecord,
  deploymentEnv: DeployEnv,
  onWarn: (message: string) => void = console.warn
): FeatureState => {
  const status = getFlagStatus(flag, deploymentEnv, onWarn)
  if (status === SWITCHABLE) {
    if ("preferredState" in flag) {
      return (flag.preferredState as FeatureState) ?? flag.defaultState ?? OFF
    }
    return flag.defaultState ?? OFF
  }
  if (status === ENABLED) {
    return ON
  }
  return OFF
}

/**
 * Derive default feature states for all flags in the given environment.
 *
 * @param features - mapping of flag names to flag configuration records
 * @param deploymentEnv - the deployment environment to resolve states for
 * @param onWarn - optional logger callback for invalid flag status warnings
 */
export const getDefaultFeatureStates = <T extends string>(
  features: Record<T, FeatureFlagRecord>,
  deploymentEnv: DeployEnv,
  onWarn: (message: string) => void = console.warn
): Record<T, FeatureState> => {
  return (Object.entries(features) as [T, FeatureFlagRecord][]).reduce(
    (acc, [name, flag]) => {
      acc[name] = getFeatureState(flag, deploymentEnv, onWarn)
      return acc
    },
    {} as Record<T, FeatureState>
  )
}
