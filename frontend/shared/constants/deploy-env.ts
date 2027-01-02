export const LOCAL = "local"
export const TESTING = "testing"
export const STAGING = "staging"
export const PRODUCTION = "production"

// The order of the environments is important. They should be arranged in
// increasing order of code-readiness, from local to production.
export const DEPLOY_ENVS = [LOCAL, TESTING, STAGING, PRODUCTION] as const

export type DeployEnv = (typeof DEPLOY_ENVS)[number]
