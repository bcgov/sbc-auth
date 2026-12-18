<template>
  <div id="agm-extension-review">
    <!-- error dialog -->
    <ModalDialog
      ref="errorDialogComponent"
      :isPersistent="true"
      :title="dialogTitle"
      :text="dialogText"
      dialog-class="notify-dialog"
      max-width="640"
    >
      <template #icon>
        <v-icon
          large
          color="error"
        >
          mdi-alert-circle-outline
        </v-icon>
      </template>
      <template #actions>
        <v-btn
          large
          color="error"
          data-test="dialog-ok-button"
          @click="onDialogClose()"
        >
          OK
        </v-btn>
      </template>
    </ModalDialog>

    <!-- loading spinner -->
    <v-fade-transition>
      <div
        v-if="isLoading"
        class="loading-container"
      >
        <v-progress-circular
          size="50"
          width="5"
          color="primary"
          :indeterminate="isLoading"
        />
      </div>
    </v-fade-transition>

    <v-container
      v-if="!!review && !!filing && !!business"
      class="view-container"
    >
      <div class="view-header mb-0">
        <h1 class="view-header__title">
          Annual General Meeting (AGM) Extension Request
        </h1>
      </div>

      <!-- Business Detail -->
      <v-card
        id="business-detail-vcard"
        flat
        class="mt-8"
      >
        <CardHeader
          icon="mdi-domain"
          label="Business Detail"
        />
        <AgmExtensionBusinessDetail
          :review="review"
          :business="business"
        />
      </v-card>

      <!-- Extension Detail -->
      <v-card
        id="extension-detail-vcard"
        flat
        class="mt-8"
      >
        <CardHeader
          icon="mdi-calendar-range"
          label="Extension Detail"
        />
        <AgmExtensionDetail :filing="filing" />
      </v-card>

      <!-- Extension Request Review -->
      <v-card
        id="agm-extension-review-result-vcard"
        flat
        class="mt-6"
      >
        <CardHeader
          icon="mdi-stamper"
          label="Extension Request Review"
        />

        <AgmExtensionReviewResult
          v-if="isActionable"
          ref="reviewResultComponent"
          class="pt-8 px-6"
          :class="{ 'pb-8': !showCorrespondence }"
          :review="review"
          :filing="filing"
          :business="business"
          @review-result="onReviewResult($event)"
        />

        <template v-if="showCorrespondence">
          <v-divider
            v-if="isActionable"
            class="mt-8 mx-6"
          />

          <AgmExtensionPreviousCorrespondence
            class="py-8 px-6"
            :review="review"
            :filing="filing"
          />
        </template>

        <!-- actions -->
        <div
          v-if="isActionable"
          id="actions-wrapper"
          class="d-flex justify-end px-6 py-8"
        >
          <v-btn
            class="cancel-btn px-6 font-size-15"
            large
            outlined
            color="primary"
            :disabled="isSubmitting"
            @click="onClickCancel()"
          >
            <span>Cancel</span>
          </v-btn>

          <v-btn
            class="submit-btn px-6 font-size-15 ml-3"
            large
            color="primary"
            :disabled="isSubmitting"
            :loading="isSubmitting"
            @click="onClickSubmit()"
          >
            <span>Submit</span>
            <v-icon>mdi-chevron-right</v-icon>
          </v-btn>
        </div>
      </v-card>
    </v-container>
  </div>
</template>

<script lang="ts">
import { AgmExtensionDecisionIF, AgmExtensionFilingIF, AgmExtensionReviewIF } from '@/models/agm-extension-review'
import { computed, defineComponent, onMounted, reactive, ref, toRefs } from '@vue/composition-api'
import AgmExtensionBusinessDetail from '@/components/auth/staff/agm-extension/AgmExtensionBusinessDetail.vue'
import AgmExtensionDetail from '@/components/auth/staff/agm-extension/AgmExtensionDetail.vue'
import AgmExtensionPreviousCorrespondence
  from '@/components/auth/staff/agm-extension/AgmExtensionPreviousCorrespondence.vue'
import AgmExtensionReviewResult from '@/components/auth/staff/agm-extension/AgmExtensionReviewResult.vue'
import BusinessService from '@/services/business.services'
import CardHeader from '@/components/CardHeader.vue'
import { EventBus } from '@/event-bus'
import ModalDialog from '@/components/auth/common/ModalDialog.vue'
import { Pages } from '@/util/constants'
import { ReviewStatus } from '@/models/continuation-review'
import { isAgmExtensionReviewOpen } from '@/util/agm-extension-review'

export default defineComponent({
  name: 'AgmExtensionReview',

  components: {
    AgmExtensionBusinessDetail,
    AgmExtensionDetail,
    AgmExtensionPreviousCorrespondence,
    AgmExtensionReviewResult,
    CardHeader,
    ModalDialog
  },

  /** Intercepts route change (but not page unloads). */
  async beforeRouteLeave (to, from, next) {
    if (this.haveUnsavedChanges) {
      alert('You have unsaved changes. Please cancel or submit this review instead.')
    } else {
      next()
    }
  },

  props: {
    /** Review id that comes from route. */
    reviewId: { type: String, required: true }
  },

  setup (props, { root }) {
    // refs
    const errorDialogComponent: InstanceType<typeof ModalDialog> = ref(null)
    const reviewResultComponent: InstanceType<typeof AgmExtensionReviewResult> = ref(null)

    const state = reactive({
      // local properties
      isLoading: false,
      isSubmitting: false,
      haveUnsavedChanges: false,
      dialogTitle: '',
      dialogText: '',
      review: null as AgmExtensionReviewIF,
      filing: null as AgmExtensionFilingIF,
      business: null as any, // the business as it is now
      reviewResult: null as AgmExtensionDecisionIF,

      /** Whether a decision can be recorded: a declined request can still be approved. */
      isActionable: computed<boolean>(() => {
        return isAgmExtensionReviewOpen(state.review?.status)
      }),

      /** A request nobody has decided on yet has no correspondence to show. */
      showCorrespondence: computed<boolean>(() => {
        return (!state.isActionable || state.review?.results?.length > 0)
      })
    })

    /** Called when dialog is closed. */
    function onDialogClose (): void {
      const value = errorDialogComponent.value as any; value.close()

      // stay on this page if there are unsaved changes
      if (!state.haveUnsavedChanges) {
        // route back to staff dashboard
        root.$router.push(Pages.STAFF_DASHBOARD)
      }
    }

    /** Called when user clicks Cancel button. */
    function onClickCancel (): void {
      state.haveUnsavedChanges = false
      // route back to staff dashboard
      root.$router.push(Pages.STAFF_DASHBOARD)
    }

    /** Called when the decision, the decline reason or the extension date changes. */
    function onReviewResult (reviewResult: AgmExtensionDecisionIF): void {
      // the first result is what the page starts on, not a change
      if (state.reviewResult) state.haveUnsavedChanges = true
      state.reviewResult = reviewResult
    }

    /** Called when user clicks Submit button. */
    async function onClickSubmit (): Promise<void> {
      // check component validity
      if (!(reviewResultComponent as any).value.validate()) return

      try {
        state.isSubmitting = true
        const { status, comment, extensionDate } = state.reviewResult
        await BusinessService.submitAgmExtensionReviewResult(
          state.review.id, status as ReviewStatus, comment, extensionDate
        )
        state.haveUnsavedChanges = false

        // route back to staff dashboard
        root.$router.push(Pages.STAFF_DASHBOARD)

        // indicate success via toast (snackbar) on main page
        EventBus.$emit('show-toast', {
          message: 'Review submitted successfully',
          type: 'primary',
          timeout: 3000
        })
      } catch (error) {
        console.log(`Error submitting review = ${error}`) // eslint-disable-line no-console

        // show error dialog, with the reason from the API when it gives one
        state.dialogTitle = 'Unable to submit review'
        state.dialogText = error?.response?.data?.message ||
          'An error occurred while submitting the review. Please try again.'
        const v = errorDialogComponent.value as any; v.open()
      } finally {
        state.isSubmitting = false
      }
    }

    onMounted(async () => {
      let review: AgmExtensionReviewIF
      let filing: AgmExtensionFilingIF
      let business: any

      state.isLoading = true
      review = await BusinessService.fetchContinuationReview(+props.reviewId).catch(() => null)
      if (!review) {
        console.log(`Failed to fetch review # ${props.reviewId}`) // eslint-disable-line no-console
      } else if (review.filingLink && review.businessIdentifier) {
        [filing, business] = await Promise.all([
          BusinessService.fetchFiling(review.filingLink).catch(() => null),
          BusinessService.searchBusiness(review.businessIdentifier)
            .then(response => response?.data?.business)
            .catch(() => null)
        ])

        if (!filing?.agmExtension) {
          console.log(`Failed to fetch filing for review # ${props.reviewId}`) // eslint-disable-line no-console
        }
        if (!business) {
          console.log(`Failed to fetch business for review # ${props.reviewId}`) // eslint-disable-line no-console
        }
      }
      state.isLoading = false

      // check for expected data
      if (review && filing?.agmExtension && business) {
        // assign local properties to unblock rendering
        state.review = review
        state.filing = filing
        state.business = business
      } else {
        // show error dialog
        state.dialogTitle = 'Unable to load review'
        state.dialogText = 'An error occurred while loading the review. Please try again.'
        const v = errorDialogComponent.value as any; v.open()
      }
    })

    return {
      errorDialogComponent,
      reviewResultComponent,
      onDialogClose,
      onClickCancel,
      onClickSubmit,
      onReviewResult,
      ...toRefs(state)
    }
  }
})
</script>

<style lang="scss" scoped>
// add whitespace to the right of the container
@media (min-width: 960px) {
  .view-container {
    padding-right: 5rem;
  }
}

@media (min-width: 1264px) {
  .view-container {
    padding-right: 10rem;
  }
}

@media (min-width: 1360px) {
  .view-container {
    padding-right: 20rem;
  }
}

#actions-wrapper {
  background-color: $BCgovInputBG;
}

.font-size-15 {
  font-size: $px-15 !important;
}
</style>
