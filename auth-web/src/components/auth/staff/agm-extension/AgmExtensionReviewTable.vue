<template>
  <div id="agm-extension-review-table">
    <!-- Date submitted date range picker -->
    <DatePicker
      v-show="showDatePicker"
      ref="datePicker"
      :reset="dateRangeReset"
      class="mt-n4"
      @submit="updateDateRange($event)"
    />

    <v-form class="datatable-search agm-extension-review-search">
      <v-row
        dense
        class="row-margin"
      >
        <v-col
          sm="12"
          cols="6"
        >
          <transition name="slide-fade">
            <v-data-table
              :headers="headers"
              :items="reviews"
              :server-items-length="totalItemsCount"
              :options.sync="tableDataOptions"
              :disable-sort="true"
              :footer-props="{
                itemsPerPageOptions: paginationOptions
              }"
              hide-default-header
              fixed-header
              :loading="isTableLoading"
              :mobile-breakpoint="0"
              @update:options="updateItemsPerPage"
            >
              <!-- Displaying Status -->
              <template #[`item.status`]="{ item }">
                <div>
                  <span :class="['status-dot', item.status]" />
                  {{ displayStatus(item.status) }}
                </div>
              </template>

              <!-- Displaying Formatted Submission Date -->
              <template #[`item.submissionDate`]="{ item }">
                <div>{{ formatDate(item.submissionDate) }}</div>
              </template>

              <!-- Loading -->
              <template #loading>
                <div
                  class="py-8 loading-datatable"
                >
                  Loading items...
                </div>
              </template>

              <!-- No data -->
              <template #no-data>
                <div
                  v-sanitize="noDataMessage"
                  class="py-8 no-data"
                />
              </template>

              <!-- Headers (two rows) -->
              <template #header="{}">
                <thead class="v-data-table-header">
                  <!-- First row has titles. -->
                  <tr class="header-row-1">
                    <th
                      v-for="(header, i) in headers"
                      :key="getIndexedTag('find-header-row', i)"
                      :scope="getIndexedTag('find-header-col', i)"
                      :class="{
                        'font-weight-bold': true,
                        'submission-date-column': header.value === 'submissionDate',
                        'identifier-column': header.value === 'businessIdentifier'
                      }"
                      :style="reviewParams.sortBy === header.value ? 'color: black' : ''"
                      :tabindex="isSortable(header.value) ? 0 : null"
                      @click="isSortable(header.value) ? changeSort(header.value) : null"
                      @keyup.enter="isSortable(header.value) ? changeSort(header.value) : null"
                    >
                      {{ header.text }}
                      <v-icon
                        v-if="isSortable(header.value) && reviewParams.sortBy === header.value"
                        small
                        style="color: black"
                      >
                        {{ reviewParams.sortDesc ? 'mdi-arrow-down' : 'mdi-arrow-up' }}
                      </v-icon>
                    </th>
                  </tr>

                  <!-- Second row has search boxes. -->
                  <tr class="header-row-2 mt-2 px-2">
                    <th
                      v-for="(header, i) in headers"
                      :key="getIndexedTag('find-header-row2', i)"
                      :scope="getIndexedTag('find-header-col2', i)"
                      :class="{
                        'submission-date-column': header.value === 'submissionDate',
                        'identifier-column': header.value === 'businessIdentifier'
                      }"
                    >
                      <v-text-field
                        v-if="!['action','status','submissionDate'].includes(header.value)"
                        :id="`agm-extension-review-${header.value}`"
                        v-model.trim="reviewParams[header.value]"
                        input
                        type="search"
                        autocomplete="off"
                        class="text-input-style"
                        filled
                        :placeholder="header.text"
                        dense
                        hide-details="auto"
                      >
                        <!-- Clear icon -->
                        <template #append>
                          <v-icon
                            v-if="reviewParams[header.value]"
                            color="primary"
                            :style="{ marginTop: '-2px' }"
                            @click="clearOneParam(header.value)"
                          >
                            mdi-close
                          </v-icon>
                        </template>
                      </v-text-field>

                      <!-- Date Picker to select date submitted range -->
                      <div v-else-if="['submissionDate'].includes(header.value)">
                        <v-tooltip
                          bottom
                        >
                          <template #activator="{ on, attrs }">
                            <v-text-field
                              v-bind="attrs"
                              :value="truncatedDateRange(reviewParams.startDate, reviewParams.endDate)"
                              filled
                              :placeholder="'Date Submitted'"
                              readonly
                              dense
                              hide-details="auto"
                              v-on="on"
                              @click="showDatePicker = true"
                            >
                              <template #append>
                                <v-icon
                                  v-if="reviewParams.startDate"
                                  color="primary"
                                  :style="{ marginTop: '-2px' }"
                                  @click="updateDateRange({ startDate: '', endDate: '' })"
                                >
                                  mdi-close
                                </v-icon>
                                <v-icon
                                  color="primary"
                                  :style="{ marginTop: '-2px' }"
                                  @click="showDatePicker = true"
                                >
                                  mdi-calendar
                                </v-icon>
                              </template>
                            </v-text-field>
                          </template>
                          {{ fullDateRange(reviewParams.startDate, reviewParams.endDate) }}
                        </v-tooltip>
                      </div>

                      <!-- Drop down menu to select statuses -->
                      <div
                        v-else-if="['status'].includes(header.value)"
                        class="mt-0"
                      >
                        <v-select
                          v-model="reviewParams[header.value]"
                          :placeholder="reviewParams[header.value].length > 0 ? '' : 'Status'"
                          :items="statusTypes"
                          filled
                          item-text="text"
                          item-value="value"
                          multiple
                          attach
                          data-test="select-status"
                          hide-details="auto"
                          clearable
                        >
                          <template #selection="{ item, index }">
                            <!-- Display "Multiple Selected" if multiple statuses are selected -->
                            <v-tooltip
                              v-if="reviewParams[header.value].length > 1 && index === 0"
                              bottom
                            >
                              <template #activator="{ on, attrs }">
                                <span
                                  v-bind="attrs"
                                  v-on="on"
                                >
                                  Multiple Selected
                                </span>
                              </template>
                              <span>
                                <!-- when hover over 'Multiple Selected' showing what are selected. -->
                                {{ formattedStatuses() }}
                              </span>
                            </v-tooltip>
                            <!-- Display the item text if only one is selected -->
                            <span v-else-if="reviewParams[header.value].length === 1">
                              {{ item.text }}
                            </span>
                          </template>
                        </v-select>
                      </div>

                      <v-btn
                        v-else-if="searchParamsExist && header.value === 'action'"
                        outlined
                        color="primary"
                        class="action-btn clear-filter-button"
                        @click="clearSearchParams()"
                      >
                        <span class="clear-filter cursor-pointer">
                          Clear Filters
                          <v-icon
                            small
                            color="primary"
                          >mdi-close</v-icon>
                        </span>
                      </v-btn>
                    </th>
                  </tr>
                </thead>
              </template>

              <!-- Item Actions -->
              <template #[`item.action`]="{ item }">
                <div class="actions text-right">
                  <v-tooltip
                    bottom
                    :disabled="!!item.reviewLink"
                  >
                    <template #activator="{ on, attrs }">
                      <!-- a disabled button has no hover, so the tooltip sits on the wrapper -->
                      <span
                        v-bind="attrs"
                        class="open-action d-inline-block"
                        v-on="on"
                      >
                        <v-btn
                          color="primary"
                          class="open-action-btn"
                          :data-test="getIndexedTag('view-agm-extension-button', item.id)"
                          :disabled="!item.reviewLink"
                          @click="view(item)"
                        >
                          {{ getButtonLabel(item.status) }}
                        </v-btn>
                      </span>
                    </template>
                    <span>Review page not available yet</span>
                  </v-tooltip>
                </div>
              </template>
            </v-data-table>
          </transition>
        </v-col>
      </v-row>
    </v-form>
  </div>
</template>

<script lang="ts">
import { ContinuationReviewIF, ReviewFilterParams, ReviewStatus } from '@/models/continuation-review'
import {
  DEFAULT_DATA_OPTIONS,
  cachePageInfo,
  getAndPruneCachedPageInfo,
  getPaginationOptions,
  hasCachedPageInfo
} from '@/components/datatable/resources'
import { computed, defineComponent, reactive, ref, toRefs, watch } from '@vue/composition-api'
import BusinessService from '@/services/business.services'
import ConfigHelper from '@/util/config-helper'
import { DataOptions } from 'vuetify'
import { DatePicker } from '@/components'
import { FilingTypes } from '@bcrs-shared-components/enums'
import { SessionStorageKeys } from '@/util/constants'
import debounce from '@/util/debounce'
import moment from 'moment'
import { useI18n } from 'vue-i18n-composable'

function getIndexedTag (tag: string, index: number): string {
  return `${tag}-${index}`
}

export default defineComponent({
  name: 'AgmExtensionReviewTable',
  components: { DatePicker },
  setup () {
    const { t } = useI18n()

    // columns the reviews API can sort by
    const sortableColumns = new Set(['submissionDate', 'contactEmail', 'status'])

    const state = reactive({
      reviews: [] as Array<ContinuationReviewIF>,
      headers: [
        { text: 'Date Submitted', value: 'submissionDate' },
        { text: 'Business Name', value: 'legalName' },
        { text: 'Incorporation Number', value: 'businessIdentifier' },
        { text: 'Contact Email', value: 'contactEmail' },
        { text: 'Status', value: 'status' },
        { text: 'Actions', value: 'action' }
      ],
      statusTypes: [
        { text: 'Awaiting Review', value: ReviewStatus.AWAITING_REVIEW },
        { text: 'Approved', value: ReviewStatus.APPROVED },
        { text: 'Declined', value: ReviewStatus.REJECTED }
      ],
      totalItemsCount: 0,
      tableDataOptions: {} as Partial<DataOptions>,
      isTableLoading: false,
      searchParamsExist: false,
      showDatePicker: false,
      reviewParams: {
        startDate: '',
        endDate: '',
        legalName: '',
        businessIdentifier: '',
        contactEmail: '',
        status: [ReviewStatus.AWAITING_REVIEW],
        sortBy: 'submissionDate',
        sortDesc: false
      } as ReviewFilterParams
    })

    const paginationOptions = computed(() => getPaginationOptions())

    const debouncedReviewSearch = debounce(async function (page = 1, pageLimit = state.tableDataOptions.itemsPerPage) {
      try {
        state.isTableLoading = true
        // the reviews API takes the incorporation number in its identifier param
        const { businessIdentifier, ...searchParams } = state.reviewParams
        const completeSearchParams: ReviewFilterParams = {
          ...searchParams,
          identifier: businessIdentifier,
          filingType: FilingTypes.AGM_EXTENSION,
          page: page,
          limit: pageLimit
        }
        const searchReviewResp = await BusinessService.searchReviews(completeSearchParams)
        state.reviews = searchReviewResp?.reviews || []
        state.totalItemsCount = searchReviewResp?.total || 0
      } catch (error) {
        console.error(error)
      } finally {
        state.isTableLoading = false
      }
    })

    // date picker stuff
    const dateRangeReset = ref(0)
    const updateDateRange = (val: { endDate?: string, startDate?: string }) => {
      state.showDatePicker = false
      if (!(val.endDate && val.startDate)) {
        val = { startDate: '', endDate: '' }
      }
      state.reviewParams.startDate = val.startDate
      state.reviewParams.endDate = val.endDate
    }

    const formatDateRange = (startDate: string, endDate: string, dateFormat: string): string => {
      if (startDate && endDate) {
        return `${moment(startDate).format(dateFormat)} - ${moment(endDate).format(dateFormat)}`
      }
      return ''
    }
    const fullDateRange = (startDate: string, endDate: string) => formatDateRange(startDate, endDate, 'MMMM D, YYYY')
    const truncatedDateRange = (startDate: string, endDate: string) => formatDateRange(startDate, endDate, 'MMM D')

    function restoreCachedSearch () {
      state.tableDataOptions = { ...DEFAULT_DATA_OPTIONS }
      const reviewSearchFilter = ConfigHelper.getFromSession(SessionStorageKeys.AgmExtensionReviewSearchFilter) || ''
      try {
        state.reviewParams = { ...state.reviewParams, ...JSON.parse(reviewSearchFilter) }
      } catch {
        // Do nothing, we have defaults for review searchParams.
      }
      if (hasCachedPageInfo(SessionStorageKeys.AgmExtensionReviewPaginationOptions)) {
        state.tableDataOptions = getAndPruneCachedPageInfo(SessionStorageKeys.AgmExtensionReviewPaginationOptions)
      }
    }

    watch(() => state.reviewParams, function (value) {
      state.searchParamsExist = doSearchParametersExist(value)
      state.tableDataOptions = {
        ...getAndPruneCachedPageInfo(SessionStorageKeys.AgmExtensionReviewPaginationOptions),
        page: 1
      }
      ConfigHelper.addToSession(SessionStorageKeys.AgmExtensionReviewSearchFilter, JSON.stringify(value))
      void debouncedReviewSearch()
    }, { deep: true })

    watch(() => state.tableDataOptions, function (val) {
      void debouncedReviewSearch(val?.page, val?.itemsPerPage)
    }, { deep: true })

    function getButtonLabel (status: string) {
      return status === ReviewStatus.AWAITING_REVIEW ? 'Review' : 'Open'
    }

    function view (review: ContinuationReviewIF) {
      window.location.assign(review.reviewLink)
    }

    function clearSearchParams () {
      dateRangeReset.value++
      state.reviewParams = {
        ...state.reviewParams,
        startDate: '',
        endDate: '',
        legalName: '',
        businessIdentifier: '',
        contactEmail: '',
        status: []
      }
    }

    function clearOneParam (param: string) {
      state.reviewParams = {
        ...state.reviewParams,
        [param]: ''
      }
    }

    function updateItemsPerPage (options: DataOptions): void {
      cachePageInfo(options, SessionStorageKeys.AgmExtensionReviewPaginationOptions)
    }

    const noDataMessage = computed(() => {
      return t(
        state.searchParamsExist
          ? 'searchReviewsNoResult'
          : 'searchReviewStartMessage'
      )
    })

    function doSearchParametersExist (params: ReviewFilterParams): boolean {
      return params.startDate.length > 0 ||
                params.legalName.length > 0 ||
                params.businessIdentifier.length > 0 ||
                params.contactEmail.length > 0 ||
                params.status.length > 0
    }

    function displayStatus (status: string): string {
      return state.statusTypes.find(statusType => statusType.value === status)?.text
    }

    const formatDate = (dateString) => {
      if (!dateString) {
        return '' // when no date, return empty string
      }
      return moment(dateString).format('MMMM D, YYYY') // Format like "May 5, 2024"
    }

    function formattedStatuses () : string {
      return state.reviewParams.status.map(displayStatus).join(', ')
    }

    function isSortable (column: string): boolean {
      return sortableColumns.has(column)
    }

    function changeSort (column: string) {
      state.reviewParams = {
        ...state.reviewParams,
        sortBy: column,
        sortDesc: state.reviewParams.sortBy === column ? !state.reviewParams.sortDesc : false
      }
    }

    restoreCachedSearch()

    return {
      ...toRefs(state),
      dateRangeReset,
      view,
      clearSearchParams,
      changeSort,
      displayStatus,
      formatDate,
      fullDateRange,
      getIndexedTag,
      getButtonLabel,
      isSortable,
      noDataMessage,
      truncatedDateRange,
      paginationOptions,
      updateItemsPerPage,
      updateDateRange,
      formattedStatuses,
      clearOneParam
    }
  }
})
</script>

<style lang="scss" scoped>
// Note this uses .datatable-search
@import '@/assets/scss/search.scss';

::v-deep .theme--light.v-data-table .v-data-table__empty-wrapper {
  color: $gray7;
  &:hover {
    background-color: transparent;
  }
}

::v-deep .v-input__icon--clear .v-icon {
  margin-top: -2px;
  color: var(--v-primary-base);
}

.agm-extension-review-search {
  table > thead > tr > th {
    width: 210px !important;
    min-width: 210px !important;
  }

  .submission-date-column {
    width: 180px !important;
    min-width: 180px !important;
  }

  .identifier-column {
    width: 180px !important;
    min-width: 180px !important;
  }

  .open-action-btn {
    box-shadow: 0 1px 1px 0px rgb(0 0 0 / 20%), 0 2px 2px 0 rgb(0 0 0 / 14%), 0 1px 5px 0 rgb(0 0 0 / 12%);
    -webkit-box-shadow: 0 1px 1px 0px rgb(0 0 0 / 20%), 0 2px 2px 0 rgb(0 0 0 / 14%), 0 1px 5px 0 rgb(0 0 0 / 12%);
    min-width: 7rem !important;
  }

  // Inline for Clear Filters
  .clear-filter-button {
    margin-top: 2px;
    padding: 7px !important;
  }

  .clear-filter {
    line-height: 1.5;
  }

  ::v-deep input, ::v-deep .v-select__selection {
    color:#212529 !important;
  }

  ::v-deep ::placeholder{
    color:#495057 !important;
  }

  .v-data-table th {
    font-size: 0.75rem;
  }

  ::v-deep .v-data-footer {
    min-width: 100%;
  }

  .no-data, .loading-datatable {
    border: 0px;
    position: sticky;
    width: 1230px;
    left: 0;
    flex-grow: 0;
    flex-shrink: 0;
  }

  ::v-deep .v-data-table__wrapper::-webkit-scrollbar {
    width: .625rem;
    height: 0.50rem;
    overflow-x: hidden;
  }

  ::v-deep .v-data-table__wrapper::-webkit-scrollbar-track {
    overflow: auto;
  }

  ::v-deep .v-data-table__wrapper::-webkit-scrollbar-thumb {
    border-radius: 5px;
    background-color: lightgray;
  }

  table > thead > tr > th:last-child {
    width: 130px !important;
    min-width: 130px !important;
  }

  // The TD cells don't seem to be scoped properly.
  // Thus the usage of v-deep.
  ::v-deep tr:hover td:last-child {
    background-color: inherit !important;
  }

  table > thead > tr > th:last-child,
  ::v-deep table > tbody > tr > td:last-child:not([colspan]) {
    position: sticky !important;
    position: -webkit-sticky !important;
    right: 0;
    z-index: 1;
    background: white;
    text-align: right !important;
  }

  ::v-deep table > tbody > tr > td {
    border: 0px;
    padding-top: 0.5rem;
    padding-bottom: 0.5rem;
  }

  ::v-deep table > tbody > tr > td:last-child:not([colspan]) {
    padding-left: 3px !important;
    padding-right: 3px !important;
  }
}

.status-dot {
  height: 8px;
  width: 8px;
  border-radius: 50%;
  display: inline-block;
  margin-right: 8px;

  &.AWAITING_REVIEW { background-color: $app-alert-orange; }
  &.APPROVED,
  &.REJECTED { background-color: $gray3; }
}
</style>
