import { createLocalVue, mount } from '@vue/test-utils'
import BusinessService from '@/services/business.services'
import ContinuationApplicationTable from '@/components/auth/staff/continuation-application/ContinuationApplicationTable.vue'
import Vue from 'vue'
import VueRouter from 'vue-router'
import Vuetify from 'vuetify'
import initialize from '@/plugins/i18n'

const vuetify = new Vuetify({})
const router = new VueRouter()
const i18n = initialize(Vue)

describe('StaffContinuationApplicationTable.vue', () => {
  let wrapper: any
  let store: any
  let searchReviews: any
  const localVue = createLocalVue()

  beforeEach(() => {
    vi.useFakeTimers()
    searchReviews = vi.spyOn(BusinessService, 'searchReviews')
      .mockResolvedValue({ reviews: [], total: 0, page: 1, limit: 5 } as any)
    wrapper = mount(ContinuationApplicationTable, {
      store,
      vuetify,
      localVue,
      router,
      i18n,

      mocks: {
        $t: (mock) => mock
      }
    })
  })

  afterEach(() => {
    wrapper.destroy()
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('Should have data table', () => {
    expect(wrapper.find('.v-data-table')).toBeTruthy()
  })

  it('Should ask for continuation in reviews only', async () => {
    await Vue.nextTick()
    await vi.advanceTimersByTimeAsync(300)

    expect(searchReviews).toHaveBeenCalledTimes(1)
    expect(searchReviews.mock.calls[0][0]).toMatchObject({
      filingType: 'continuationIn',
      status: ['AWAITING_REVIEW', 'CHANGE_REQUESTED', 'RESUBMITTED'],
      page: 1,
      limit: 5
    })
  })
})
