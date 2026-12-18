import { AgmExtensionApproveScenario, AgmExtensionDeclineReason } from '@/models/agm-extension-review'
import {
  formatAgmExtensionDate,
  getAgmExtensionCurrentDeadline,
  getAgmExtensionDeclineText,
  getAgmExtensionOriginalDeadline,
  getAgmExtensionRecommendation,
  getDayAfter,
  isAgmExtensionDateRequired,
  isAgmExtensionReviewOpen
} from '@/util/agm-extension-review'

const { NOT_IN_GOOD_STANDING, REQUEST_PERIOD_EXPIRED, MAXIMUM_EXTENSION_REACHED } = AgmExtensionDeclineReason

const eligibleMeta = (extensionDuration = 6) => ({
  eligibility: {
    eligible: true,
    reasons: [],
    extensionDuration,
    totalApprovedExt: extensionDuration,
    expireDateApprovedExt: '2027-03-31'
  },
  goodStanding: true,
  warnings: []
})

const notEligibleMeta = (reasons: Array<string>) => ({
  eligibility: { eligible: false, reasons },
  goodStanding: true,
  warnings: []
})

describe('AGM extension review util', () => {
  describe('getAgmExtensionRecommendation', () => {
    it('has no recommendation when the review has no rule result', () => {
      expect(getAgmExtensionRecommendation(undefined, true, false)).toBeUndefined()
      expect(getAgmExtensionRecommendation({} as any, true, false)).toBeUndefined()
    })

    it('recommends a first extension', () => {
      expect(getAgmExtensionRecommendation(eligibleMeta(), true, false)).toEqual({
        approve: true,
        scenario: AgmExtensionApproveScenario.FIRST,
        extensionDate: '2027-03-31',
        declineReasons: []
      })
    })

    it('recommends an additional six-month extension', () => {
      const recommendation = getAgmExtensionRecommendation(eligibleMeta(), true, true)
      expect(recommendation.approve).toBe(true)
      expect(recommendation.scenario).toBe(AgmExtensionApproveScenario.ADDITIONAL)
    })

    it('recommends an additional extension of less than six months', () => {
      const recommendation = getAgmExtensionRecommendation(eligibleMeta(3), true, true)
      expect(recommendation.approve).toBe(true)
      expect(recommendation.scenario).toBe(AgmExtensionApproveScenario.ADDITIONAL_PARTIAL)
    })

    it('recommends a decline when the business is no longer in good standing', () => {
      expect(getAgmExtensionRecommendation(eligibleMeta(), false, false)).toEqual({
        approve: false,
        scenario: undefined,
        extensionDate: '2027-03-31',
        declineReasons: [NOT_IN_GOOD_STANDING]
      })
    })

    it('uses the standing saved on the review when the current standing is unknown', () => {
      const meta = { ...eligibleMeta(), goodStanding: false }
      expect(getAgmExtensionRecommendation(meta, undefined, false).declineReasons).toEqual([NOT_IN_GOOD_STANDING])
      // the current standing wins over the saved one
      expect(getAgmExtensionRecommendation(meta, true, false).approve).toBe(true)
    })

    it('lists the decline reasons in a fixed order', () => {
      const meta = notEligibleMeta([MAXIMUM_EXTENSION_REACHED, REQUEST_PERIOD_EXPIRED])
      expect(getAgmExtensionRecommendation(meta, false, true)).toEqual({
        approve: false,
        scenario: undefined,
        extensionDate: undefined,
        declineReasons: [NOT_IN_GOOD_STANDING, REQUEST_PERIOD_EXPIRED, MAXIMUM_EXTENSION_REACHED]
      })
    })
  })

  describe('getAgmExtensionDeclineText', () => {
    it('is empty without a reason', () => {
      expect(getAgmExtensionDeclineText([])).toBe('')
    })

    it('is one sentence for one reason', () => {
      expect(getAgmExtensionDeclineText([REQUEST_PERIOD_EXPIRED]))
        .toBe('The extension cannot be granted because the request period for this AGM has expired.')
    })

    it('is a numbered list for several reasons', () => {
      expect(getAgmExtensionDeclineText([NOT_IN_GOOD_STANDING, MAXIMUM_EXTENSION_REACHED])).toBe(
        'The extension cannot be granted for the following reasons:\n' +
        '1. The business is not in good standing.\n' +
        '2. The business has reached the maximum extension period allowed for this AGM.'
      )
    })
  })

  it.each([
    ['AWAITING_REVIEW', true],
    ['RESUBMITTED', true],
    ['REJECTED', true],
    ['APPROVED', false],
    ['CHANGE_REQUESTED', false],
    ['ABANDONED', false],
    ['CANCELLED', false],
    [undefined, false]
  ])('isAgmExtensionReviewOpen(%s) is %s', (status, expected) => {
    expect(isAgmExtensionReviewOpen(status)).toBe(expected)
  })

  it('asks staff for the date when the rules give none or a decline is changed', () => {
    const approve = getAgmExtensionRecommendation(eligibleMeta(), true, false)
    const decline = getAgmExtensionRecommendation(notEligibleMeta([REQUEST_PERIOD_EXPIRED]), true, false)

    expect(isAgmExtensionDateRequired(approve, 'AWAITING_REVIEW')).toBe(false)
    expect(isAgmExtensionDateRequired(approve, 'REJECTED')).toBe(true)
    expect(isAgmExtensionDateRequired(decline, 'AWAITING_REVIEW')).toBe(true)
    expect(isAgmExtensionDateRequired(undefined, 'AWAITING_REVIEW')).toBe(true)
  })

  describe('getAgmExtensionOriginalDeadline', () => {
    const firstAgm = { year: '2026', isFirstAgm: true, extReqForAgmYear: false }

    it('is 18 months after incorporation for a first AGM', () => {
      expect(getAgmExtensionOriginalDeadline(firstAgm, '2025-03-15T19:00:00.000000+00:00')).toBe('2026-09-15')
    })

    it('counts from the incorporation day in Pacific time', () => {
      // 02:00 UTC on March 1 is still February 29 in Vancouver
      expect(getAgmExtensionOriginalDeadline(firstAgm, '2024-03-01T02:00:00.000000+00:00')).toBe('2025-08-29')
    })

    it('ends on the last day of a shorter month', () => {
      expect(getAgmExtensionOriginalDeadline(firstAgm, '2024-08-31T19:00:00.000000+00:00')).toBe('2026-02-28')
    })

    it('is unknown without a valid incorporation date', () => {
      expect(getAgmExtensionOriginalDeadline(firstAgm, undefined)).toBeUndefined()
      expect(getAgmExtensionOriginalDeadline(firstAgm, '')).toBeUndefined()
      expect(getAgmExtensionOriginalDeadline(firstAgm, 'not a date')).toBeUndefined()
    })

    it('is 15 months after the previous AGM when that is before the end of the AGM year', () => {
      const agmExtension = { year: '2026', isFirstAgm: false, extReqForAgmYear: false, prevAgmRefDate: '2025-06-15' }
      expect(getAgmExtensionOriginalDeadline(agmExtension, undefined)).toBe('2026-09-15')
    })

    it('is the end of the AGM year when 15 months after the previous AGM is later', () => {
      const agmExtension = { year: '2026', isFirstAgm: false, extReqForAgmYear: false, prevAgmRefDate: '2025-11-30' }
      expect(getAgmExtensionOriginalDeadline(agmExtension, undefined)).toBe('2026-12-31')
    })

    it('is unknown without a valid previous AGM date', () => {
      const agmExtension = { year: '2026', isFirstAgm: false, extReqForAgmYear: false }
      expect(getAgmExtensionOriginalDeadline(agmExtension, undefined)).toBeUndefined()
      expect(getAgmExtensionOriginalDeadline({ ...agmExtension, prevAgmRefDate: '2025-02-30' }, undefined))
        .toBeUndefined()
      expect(getAgmExtensionOriginalDeadline(undefined, undefined)).toBeUndefined()
    })
  })

  describe('getAgmExtensionCurrentDeadline', () => {
    it('is the end of the extension already granted', () => {
      const agmExtension = {
        year: '2026',
        isFirstAgm: true,
        extReqForAgmYear: true,
        expireDateCurrExt: '2027-03-15'
      }
      expect(getAgmExtensionCurrentDeadline(agmExtension, '2025-03-15T19:00:00.000000+00:00')).toBe('2027-03-15')
    })

    it('is unknown when the extension already granted has no end date', () => {
      const agmExtension = { year: '2026', isFirstAgm: true, extReqForAgmYear: true }
      expect(getAgmExtensionCurrentDeadline(agmExtension, '2025-03-15T19:00:00.000000+00:00')).toBeUndefined()
    })

    it('is the original deadline when no extension was granted', () => {
      const agmExtension = { year: '2026', isFirstAgm: true, extReqForAgmYear: false }
      expect(getAgmExtensionCurrentDeadline(agmExtension, '2025-03-15T19:00:00.000000+00:00')).toBe('2026-09-15')
    })
  })

  it('gets the day after a date', () => {
    expect(getDayAfter('2026-09-15')).toBe('2026-09-16')
    expect(getDayAfter('2026-12-31')).toBe('2027-01-01')
    expect(getDayAfter('')).toBeUndefined()
    expect(getDayAfter(undefined)).toBeUndefined()
    expect(getDayAfter('not a date')).toBeUndefined()
  })

  it('formats a date as it reads on the page', () => {
    expect(formatAgmExtensionDate('2027-03-31')).toBe('March 31, 2027')
    expect(formatAgmExtensionDate('2027-03-31T00:00:00.000000+00:00')).toBe('March 31, 2027')
    expect(formatAgmExtensionDate('')).toBe('')
    expect(formatAgmExtensionDate(undefined)).toBe('')
    expect(formatAgmExtensionDate('not a date')).toBe('')
  })
})
