import {
  AgmExtensionApproveScenario,
  AgmExtensionDeclineReason,
  AgmExtensionFilingIF,
  AgmExtensionRecommendationIF,
  AgmExtensionReviewMetaIF
} from '@/models/agm-extension-review'
import { ReviewStatus } from '@/models/continuation-review'
import moment from 'moment-timezone'

const PACIFIC_TIMEZONE = 'America/Vancouver'
const ISO_DATE = 'YYYY-MM-DD'

// the order the reasons the extension rules give are listed in
const RULE_DECLINE_REASONS = [
  AgmExtensionDeclineReason.REQUEST_PERIOD_EXPIRED,
  AgmExtensionDeclineReason.MAXIMUM_EXTENSION_REACHED
]

export const AGM_EXTENSION_NOT_ELIGIBLE_TITLE = 'Extension cannot be granted:'
export const AGM_EXTENSION_NOT_ELIGIBLE_TITLE_SEVERAL = 'The extension cannot be granted for the following reasons:'

/** How each reason reads in a list of reasons. */
export const AGM_EXTENSION_REASON_TEXT: Record<AgmExtensionDeclineReason, string> = {
  [AgmExtensionDeclineReason.NOT_IN_GOOD_STANDING]: 'The business is not in good standing.',
  [AgmExtensionDeclineReason.REQUEST_PERIOD_EXPIRED]: 'The request period for this AGM has expired.',
  [AgmExtensionDeclineReason.MAXIMUM_EXTENSION_REACHED]:
    'The business has reached the maximum extension period allowed for this AGM.'
}

/** How each reason reads as the only reason the request is declined. */
export const AGM_EXTENSION_DECLINE_TEXT: Record<AgmExtensionDeclineReason, string> = {
  [AgmExtensionDeclineReason.NOT_IN_GOOD_STANDING]:
    'The extension cannot be granted because the business is not in good standing.',
  [AgmExtensionDeclineReason.REQUEST_PERIOD_EXPIRED]:
    'The extension cannot be granted because the request period for this AGM has expired.',
  [AgmExtensionDeclineReason.MAXIMUM_EXTENSION_REACHED]:
    'The extension cannot be granted because the business has reached the maximum extension period allowed for ' +
    'this AGM.'
}

/** What staff are told about each extension the rules grant. */
export const AGM_EXTENSION_ELIGIBLE_TEXT: Record<AgmExtensionApproveScenario, { title: string, text: string }> = {
  [AgmExtensionApproveScenario.FIRST]: {
    title: 'Eligible for first extension:',
    text: 'The business is eligible for an AGM extension until {date}.'
  },
  [AgmExtensionApproveScenario.ADDITIONAL]: {
    title: 'Eligible for an additional six-month extension:',
    text: 'The business is eligible for an additional AGM extension until {date}.'
  },
  [AgmExtensionApproveScenario.ADDITIONAL_PARTIAL]: {
    title: 'Eligible for an additional extension of less than six months:',
    text: 'The business is eligible for an additional AGM extension until {date}, based on the remaining ' +
      'extension entitlement.'
  }
}

/**
 * What the review page suggests for an AGM extension request: the result the extension rules gave when the
 * request was submitted, plus the standing of the business as it is now.
 * @param meta the review meta, undefined when the review has none
 * @param goodStanding the current standing of the business (the standing saved on the review when unknown)
 * @param isPrevExtension whether an extension was already granted for this AGM
 * @returns the recommendation, or undefined when the review has no rule result
 */
export function getAgmExtensionRecommendation (
  meta: AgmExtensionReviewMetaIF | undefined,
  goodStanding: boolean | undefined,
  isPrevExtension: boolean
): AgmExtensionRecommendationIF | undefined {
  const eligibility = meta?.eligibility
  if (!eligibility) return undefined

  const inGoodStanding = goodStanding ?? meta.goodStanding
  const declineReasons = [
    ...(inGoodStanding === false ? [AgmExtensionDeclineReason.NOT_IN_GOOD_STANDING] : []),
    ...RULE_DECLINE_REASONS.filter(reason => eligibility.reasons?.includes(reason))
  ]
  const approve = (eligibility.eligible === true && inGoodStanding !== false)

  let scenario: AgmExtensionApproveScenario
  if (approve && !isPrevExtension) {
    scenario = AgmExtensionApproveScenario.FIRST
  } else if (approve) {
    scenario = ((eligibility.extensionDuration ?? 6) < 6)
      ? AgmExtensionApproveScenario.ADDITIONAL_PARTIAL
      : AgmExtensionApproveScenario.ADDITIONAL
  }

  return {
    approve,
    scenario,
    extensionDate: eligibility.eligible ? eligibility.expireDateApprovedExt : undefined,
    declineReasons
  }
}

/** The decline reason suggested to staff: one sentence for one reason, a numbered list for several. */
export function getAgmExtensionDeclineText (reasons: Array<AgmExtensionDeclineReason>): string {
  if (reasons.length < 2) {
    return reasons[0] ? AGM_EXTENSION_DECLINE_TEXT[reasons[0]] : ''
  }

  return [
    AGM_EXTENSION_NOT_ELIGIBLE_TITLE_SEVERAL,
    ...reasons.map((reason, index) => `${index + 1}. ${AGM_EXTENSION_REASON_TEXT[reason]}`)
  ].join('\n')
}

/** A decision can be recorded until the request is approved: a declined request can still be approved. */
export function isAgmExtensionReviewOpen (status: string): boolean {
  return (
    status === ReviewStatus.AWAITING_REVIEW ||
    status === ReviewStatus.RESUBMITTED ||
    status === ReviewStatus.REJECTED
  )
}

/**
 * Staff pick the extension date themselves when they approve a request the rules would decline,
 * or when they change a recorded decline to an approval.
 */
export function isAgmExtensionDateRequired (recommendation: AgmExtensionRecommendationIF, status: string): boolean {
  return (status === ReviewStatus.REJECTED || !recommendation?.approve)
}

/**
 * The date the AGM is due before any extension: 18 months after incorporation for a first AGM, otherwise
 * the earlier of 15 months after the previous AGM and December 31 of the AGM year.
 * @param agmExtension the AGM extension the business asked for
 * @param foundingDate when the business was incorporated (a UTC date time)
 * @returns the date as YYYY-MM-DD, or undefined when it cannot be worked out
 */
export function getAgmExtensionOriginalDeadline (
  agmExtension: AgmExtensionFilingIF['agmExtension'],
  foundingDate: string
): string | undefined {
  if (agmExtension?.isFirstAgm) {
    const founded = moment.utc(foundingDate || null, moment.ISO_8601).tz(PACIFIC_TIMEZONE)
    return founded.isValid() ? founded.add(18, 'months').format(ISO_DATE) : undefined
  }

  const previousAgm = moment(agmExtension?.prevAgmRefDate?.slice(0, 10) || null, ISO_DATE, true)
  if (!previousAgm.isValid()) return undefined

  const fromPreviousAgm = previousAgm.add(15, 'months').format(ISO_DATE)
  const yearEnd = `${agmExtension.year}-12-31`
  return (/^\d{4}$/.test(agmExtension.year) && yearEnd < fromPreviousAgm) ? yearEnd : fromPreviousAgm
}

/** The date the AGM is due before this request: the end of the extension already granted when there is one. */
export function getAgmExtensionCurrentDeadline (
  agmExtension: AgmExtensionFilingIF['agmExtension'],
  foundingDate: string
): string | undefined {
  if (agmExtension?.extReqForAgmYear) {
    return agmExtension.expireDateCurrExt?.slice(0, 10) || undefined
  }
  return getAgmExtensionOriginalDeadline(agmExtension, foundingDate)
}

/** The day after a YYYY-MM-DD date, or undefined without a valid date. */
export function getDayAfter (date: string): string | undefined {
  const day = moment(date || null, ISO_DATE, true)
  return day.isValid() ? day.add(1, 'day').format(ISO_DATE) : undefined
}

/**
 * A YYYY-MM-DD date as it reads on the page, eg, March 31, 2027. The date has no time,
 * so it is the same day everywhere and takes no time zone.
 */
export function formatAgmExtensionDate (date: string): string {
  const day = moment(date?.slice(0, 10) || null, ISO_DATE, true)
  return day.isValid() ? day.format('MMMM D, YYYY') : ''
}
