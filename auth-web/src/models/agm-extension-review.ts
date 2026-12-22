import { ContinuationReviewIF } from '@/models/continuation-review'

/** Why an AGM extension request cannot be granted. */
export enum AgmExtensionDeclineReason {
  NOT_IN_GOOD_STANDING = 'NOT_IN_GOOD_STANDING',
  REQUEST_PERIOD_EXPIRED = 'REQUEST_PERIOD_EXPIRED',
  MAXIMUM_EXTENSION_REACHED = 'MAXIMUM_EXTENSION_REACHED'
}

/** Which extension the rules grant. */
export enum AgmExtensionApproveScenario {
  FIRST = 'first',
  ADDITIONAL = 'additional',
  ADDITIONAL_PARTIAL = 'additionalPartial'
}

/** What the extension rules gave for the request when it was submitted. */
export interface AgmExtensionEligibilityIF {
  eligible: boolean
  reasons: Array<string>
  extensionDuration?: number // months
  totalApprovedExt?: number // months
  expireDateApprovedExt?: string // YYYY-MM-DD
}

/** The Meta object inside the AGM Extension Review API response. */
export interface AgmExtensionReviewMetaIF {
  eligibility: AgmExtensionEligibilityIF
  goodStanding: boolean
  warnings: Array<{ error: string, path?: string }>
}

/** The AGM Extension Review API response. */
export interface AgmExtensionReviewIF extends ContinuationReviewIF {
  meta?: AgmExtensionReviewMetaIF
  submitter?: string // display name
}

/** The AGM Extension object in the filing API response. */
export interface AgmExtensionFilingIF {
  header: any // only the submitter is read, as a fallback
  business: any // we don't care about this
  agmExtension: {
    year: string // YYYY
    isFirstAgm: boolean
    extReqForAgmYear: boolean
    prevAgmRefDate?: string // YYYY-MM-DD
    expireDateCurrExt?: string // YYYY-MM-DD
  }
}

/** What the review page suggests staff do with the request. */
export interface AgmExtensionRecommendationIF {
  approve: boolean
  scenario?: AgmExtensionApproveScenario
  extensionDate?: string // YYYY-MM-DD, the date the rules extend the AGM to
  declineReasons: Array<AgmExtensionDeclineReason>
}

/** What staff decided on the review page. */
export interface AgmExtensionDecisionIF {
  status: string // APPROVED or REJECTED, empty until one is chosen
  comment: string // the decline reason
  extensionDate: string // YYYY-MM-DD
}
