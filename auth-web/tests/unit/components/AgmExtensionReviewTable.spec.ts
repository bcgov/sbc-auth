import { createLocalVue, mount } from '@vue/test-utils'
import AgmExtensionReviewTable from '@/components/auth/staff/agm-extension/AgmExtensionReviewTable.vue'
import BusinessService from '@/services/business.services'
import { SessionStorageKeys } from '@/util/constants'
import Vue from 'vue'
import Vuetify from 'vuetify'
import initialize from '@/plugins/i18n'

const vuetify = new Vuetify({})
const i18n = initialize(Vue)

const reviews = [
  {
    id: 1,
    filingId: 101,
    filingType: 'agmExtension',
    legalName: 'CEDAR GROVE LTD.',
    businessIdentifier: 'BC0987322',
    contactEmail: 'james_smith@example.com',
    status: 'AWAITING_REVIEW',
    submissionDate: '2024-07-29T19:00:00.000000+00:00',
    reviewLink: 'https://corps.example.com/agm-extension/BC0987322/101'
  },
  {
    id: 2,
    filingId: 102,
    filingType: 'agmExtension',
    legalName: 'MAPLE LEAF CAFE LTD.',
    businessIdentifier: 'BC0987326',
    contactEmail: 'taylor_fitz@example.com',
    status: 'APPROVED',
    submissionDate: '2024-07-28T19:00:00.000000+00:00',
    reviewLink: null
  },
  {
    id: 3,
    filingId: 103,
    filingType: 'agmExtension',
    legalName: 'NORTHSTAR TECH INC.',
    businessIdentifier: 'BC0987327',
    contactEmail: 'matt_healy@example.com',
    status: 'REJECTED',
    submissionDate: '2024-07-27T19:00:00.000000+00:00'
  }
]

describe('AgmExtensionReviewTable.vue', () => {
  const { location } = window
  let wrapper: any
  let searchReviews: any

  const mountTable = () => mount(AgmExtensionReviewTable, {
    vuetify,
    localVue: createLocalVue(),
    i18n,
    mocks: {
      $t: (mock) => mock
    }
  })

  // lets the debounced search run and the table render its result
  const settle = async () => {
    await Vue.nextTick()
    await vi.advanceTimersByTimeAsync(300)
    await Vue.nextTick()
  }

  const lastSearchParams = () => searchReviews.mock.calls[searchReviews.mock.calls.length - 1][0]

  // hovers the element that wraps an action button, where the tooltip listens
  const hover = async (button: any) => {
    button.element.parentElement.dispatchEvent(new MouseEvent('mouseenter'))
    await vi.advanceTimersByTimeAsync(10)
    await Vue.nextTick()
  }

  // the tooltips are attached to the app element and not to the table
  const tooltips = () => Array.from(document.querySelectorAll('.v-tooltip__content'))
    .map(tooltip => tooltip.textContent.trim())

  beforeEach(() => {
    vi.useFakeTimers()
    sessionStorage.removeItem(SessionStorageKeys.AgmExtensionReviewSearchFilter)
    sessionStorage.removeItem(SessionStorageKeys.AgmExtensionReviewPaginationOptions)
    searchReviews = vi.spyOn(BusinessService, 'searchReviews')
      .mockResolvedValue({ reviews, total: 3, page: 1, limit: 5 } as any)

    // jsdom's window.location.assign is non-configurable, so it can't be spied on directly.
    delete (window as any).location
    window.location = { assign: vi.fn() } as any
  })

  afterEach(() => {
    wrapper.destroy()
    window.location = location as any
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('renders the column titles', async () => {
    wrapper = mountTable()
    await settle()

    const titles = wrapper.findAll('.header-row-1 th').wrappers.map(th => th.text())
    expect(titles).toEqual([
      'Date Submitted', 'Business Name', 'Incorporation Number', 'Contact Email', 'Status', 'Actions'
    ])
  })

  it('asks for the AGM extension reviews that are awaiting review by default', async () => {
    wrapper = mountTable()
    await settle()

    expect(searchReviews).toHaveBeenCalledTimes(1)
    expect(lastSearchParams()).toEqual({
      startDate: '',
      endDate: '',
      legalName: '',
      identifier: '',
      contactEmail: '',
      status: ['AWAITING_REVIEW'],
      sortBy: 'submissionDate',
      sortDesc: false,
      filingType: 'agmExtension',
      page: 1,
      limit: 5
    })
  })

  it('shows the business, the status and the action for each review', async () => {
    wrapper = mountTable()
    await settle()

    const rows = wrapper.findAll('.v-data-table__wrapper tbody tr')
    expect(rows.length).toBe(3)

    expect(rows.at(0).text()).toContain('July 29, 2024')
    expect(rows.at(0).text()).toContain('CEDAR GROVE LTD.')
    expect(rows.at(0).text()).toContain('BC0987322')
    expect(rows.at(0).text()).toContain('james_smith@example.com')
    expect(rows.at(0).text()).toContain('Awaiting Review')
    expect(rows.at(0).find('.status-dot').classes()).toContain('AWAITING_REVIEW')
    expect(rows.at(0).find('[data-test="view-agm-extension-button-1"]').text()).toBe('Review')

    expect(rows.at(1).text()).toContain('Approved')
    expect(rows.at(1).find('[data-test="view-agm-extension-button-2"]').text()).toBe('Open')

    expect(rows.at(2).text()).toContain('Declined')
    expect(rows.at(2).find('[data-test="view-agm-extension-button-3"]').text()).toBe('Open')
  })

  it('opens the review page of a review that has a link', async () => {
    wrapper = mountTable()
    await settle()

    const button = wrapper.find('[data-test="view-agm-extension-button-1"]')
    expect(button.attributes('disabled')).toBeUndefined()
    await hover(button)
    expect(tooltips()).toEqual([])

    await button.trigger('click')
    expect(window.location.assign).toHaveBeenCalledTimes(1)
    expect(window.location.assign).toHaveBeenCalledWith('https://corps.example.com/agm-extension/BC0987322/101')
  })

  it('disables the action, with a tooltip, of a review that has no link', async () => {
    wrapper = mountTable()
    await settle()

    // the second review has a null link and the third one comes without the property
    for (const id of [2, 3]) {
      const button = wrapper.find(`[data-test="view-agm-extension-button-${id}"]`)
      expect(button.attributes('disabled')).toBe('disabled')
      await button.trigger('click')
    }
    expect(window.location.assign).not.toHaveBeenCalled()

    await hover(wrapper.find('[data-test="view-agm-extension-button-2"]'))
    expect(tooltips()).toEqual(['Review page not available yet'])
  })

  it('sorts only by the columns the reviews API supports', async () => {
    wrapper = mountTable()
    await settle()
    const headers = wrapper.findAll('.header-row-1 th')

    // Business Name and Incorporation Number
    await headers.at(1).trigger('click')
    await headers.at(2).trigger('click')
    await settle()
    expect(searchReviews).toHaveBeenCalledTimes(1)

    // Contact Email
    await headers.at(3).trigger('click')
    await settle()
    expect(lastSearchParams()).toMatchObject({ sortBy: 'contactEmail', sortDesc: false })

    await headers.at(3).trigger('click')
    await settle()
    expect(lastSearchParams()).toMatchObject({ sortBy: 'contactEmail', sortDesc: true })
  })

  it('sorts from the keyboard on the sortable columns only', async () => {
    wrapper = mountTable()
    await settle()
    const headers = wrapper.findAll('.header-row-1 th')

    // Date Submitted, Contact Email and Status can take focus; the others cannot
    const focusable = headers.wrappers.map(th => th.attributes('tabindex'))
    expect(focusable).toEqual(['0', undefined, undefined, '0', '0', undefined])

    // Business Name
    await headers.at(1).trigger('keyup.enter')
    await settle()
    expect(searchReviews).toHaveBeenCalledTimes(1)

    // Status
    await headers.at(4).trigger('keyup.enter')
    await settle()
    expect(lastSearchParams()).toMatchObject({ sortBy: 'status', sortDesc: false })

    await headers.at(4).trigger('keyup.enter')
    await settle()
    expect(lastSearchParams()).toMatchObject({ sortBy: 'status', sortDesc: true })
  })

  it('sends the filter values typed in the search boxes', async () => {
    wrapper = mountTable()
    await settle()

    await wrapper.find('#agm-extension-review-legalName').setValue('cedar')
    await wrapper.find('#agm-extension-review-businessIdentifier').setValue('BC0987322')
    await settle()

    // the incorporation number goes out in the identifier param the reviews API reads
    expect(lastSearchParams()).toMatchObject({
      legalName: 'cedar',
      identifier: 'BC0987322',
      filingType: 'agmExtension',
      page: 1
    })
    expect(lastSearchParams()).not.toHaveProperty('businessIdentifier')
    expect(wrapper.find('.clear-filter-button').exists()).toBe(true)
  })

  it('restores a saved filter and still asks for AGM extension reviews only', async () => {
    sessionStorage.setItem(
      SessionStorageKeys.AgmExtensionReviewSearchFilter,
      JSON.stringify({ status: ['APPROVED', 'REJECTED'], legalName: 'maple' })
    )
    wrapper = mountTable()
    await settle()

    expect(lastSearchParams()).toMatchObject({
      status: ['APPROVED', 'REJECTED'],
      legalName: 'maple',
      identifier: '',
      sortBy: 'submissionDate',
      filingType: 'agmExtension'
    })
  })
})
