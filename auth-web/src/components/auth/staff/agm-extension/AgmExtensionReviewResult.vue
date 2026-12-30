<template>
  <section
    v-if="!!review && !!filing"
    id="agm-extension-review-result"
    class="section-container"
  >
    <!-- what the extension rules say about the request -->
    <v-alert
      v-if="!!recommendation"
      id="recommendation"
      v-model="isRecommendationShown"
      class="mb-8"
      color="primary"
      outlined
      :dismissible="!recommendation.approve"
    >
      <template #prepend>
        <v-icon
          class="mr-4"
          :color="recommendation.approve ? 'primary' : 'error'"
        >
          {{ recommendation.approve ? 'mdi-check' : 'mdi-alert' }}
        </v-icon>
      </template>

      <div class="recommendation-text">
        <template v-if="!!eligibleText">
          <strong>{{ eligibleText.title }}</strong> {{ eligibleText.text }}
        </template>
        <template v-else-if="recommendation.declineReasons.length > 1">
          <strong>{{ notEligibleTitleSeveral }}</strong>
          <ol>
            <li
              v-for="reason in recommendation.declineReasons"
              :key="reason"
            >
              {{ reasonText[reason] }}
            </li>
          </ol>
        </template>
        <template v-else>
          <strong>{{ notEligibleTitle }}</strong> {{ reasonText[recommendation.declineReasons[0]] }}
        </template>
      </div>
    </v-alert>

    <v-row no-gutters>
      <v-col
        cols="12"
        sm="3"
        class="pr-4"
      >
        <span class="row-label font-weight-bold">Decision</span>
      </v-col>

      <v-col
        cols="12"
        sm="9"
        class="pt-4 pt-sm-0"
      >
        <v-form
          ref="form"
          lazy-validation
          @submit.prevent
        >
          <v-radio-group
            v-model="decision"
            class="mt-0 pt-0 mb-n2"
            :rules="decisionRules"
          >
            <v-radio
              id="approve-radio"
              label="Approve"
              :value="ReviewStatus.APPROVED"
            />

            <div
              v-if="showExtensionDate"
              id="extension-date-wrapper"
              class="pl-8 pb-2"
            >
              <label
                class="d-block mb-2"
                for="extension-date"
              >Select an AGM extension date</label>

              <v-menu
                v-model="isDatePickerOpen"
                :close-on-content-click="false"
                transition="scale-transition"
                offset-y
                max-width="290px"
                min-width="290px"
              >
                <template #activator="{ on, attrs }">
                  <v-text-field
                    id="extension-date"
                    :value="extensionDateText"
                    label="AGM extension date"
                    append-icon="mdi-calendar"
                    filled
                    readonly
                    :rules="extensionDateRules"
                    v-bind="attrs"
                    v-on="on"
                  />
                </template>
                <v-date-picker
                  v-model="extensionDate"
                  no-title
                  :min="extensionDateMin"
                  :picker-date.sync="pickerDate"
                  @input="isDatePickerOpen = false"
                />
              </v-menu>
            </div>

            <v-radio
              id="decline-radio"
              label="Decline"
              :value="ReviewStatus.REJECTED"
            />

            <div
              v-if="showDeclineReason"
              id="decline-reason-wrapper"
              class="pl-8 pt-2"
            >
              <v-textarea
                id="decline-reason"
                v-model="comment"
                filled
                auto-grow
                rows="3"
                maxlength="2000"
                counter="2000"
                label="Enter decline reason"
                :disabled="isApproveOnly"
                :rules="commentRules"
              />
            </div>
          </v-radio-group>
        </v-form>
      </v-col>
    </v-row>
  </section>
</template>

<script lang="ts">
import {
  AGM_EXTENSION_ELIGIBLE_TEXT,
  AGM_EXTENSION_NOT_ELIGIBLE_TITLE,
  AGM_EXTENSION_NOT_ELIGIBLE_TITLE_SEVERAL,
  AGM_EXTENSION_REASON_TEXT,
  formatAgmExtensionDate,
  getAgmExtensionCurrentDeadline,
  getAgmExtensionDeclineText,
  getAgmExtensionRecommendation,
  getDayAfter,
  isAgmExtensionDateRequired
} from '@/util/agm-extension-review'
import {
  AgmExtensionDecisionIF,
  AgmExtensionFilingIF,
  AgmExtensionRecommendationIF,
  AgmExtensionReviewIF
} from '@/models/agm-extension-review'
import { computed, defineComponent, reactive, ref, toRefs, watch } from '@vue/composition-api'
import { ReviewStatus } from '@/models/continuation-review'

type VuetifyRuleFunction = (v: any) => boolean | string

export default defineComponent({
  name: 'AgmExtensionReviewResult',

  props: {
    review: { type: Object as () => AgmExtensionReviewIF, required: true },
    filing: { type: Object as () => AgmExtensionFilingIF, required: true },
    /** The business as it is now. */
    business: { type: Object as () => any, required: true }
  },

  setup (props, { emit }) {
    // refs
    const form: InstanceType<typeof HTMLFormElement> = ref(null)

    const agmExtension = props.filing?.agmExtension
    const recommendation = getAgmExtensionRecommendation(
      props.review?.meta,
      props.business?.goodStanding,
      !!agmExtension?.extReqForAgmYear
    )
    const currentDeadline = getAgmExtensionCurrentDeadline(agmExtension, props.business?.foundingDate)
    const extensionDateMin = getDayAfter(currentDeadline)

    // a decline is already recorded, so only an approval can be submitted
    const isApproveOnly = (props.review?.status === ReviewStatus.REJECTED)

    /** The decline reason staff recorded last. */
    function getRecordedDeclineReason (): string {
      const declined = [...(props.review?.results || [])]
        .filter(result => result.status === ReviewStatus.REJECTED)
        .sort((a, b) => (b.creationDate || '').localeCompare(a.creationDate || ''))
      return declined[0]?.comments || ''
    }

    /** The page starts on the recorded decline, or on what the extension rules say. */
    function getDefaultDecision (): string {
      if (isApproveOnly) return ReviewStatus.REJECTED
      if (!recommendation) return ''
      return recommendation.approve ? ReviewStatus.APPROVED : ReviewStatus.REJECTED
    }

    const extensionDate = recommendation?.extensionDate || ''

    const state = reactive({
      // local properties
      recommendation: recommendation as AgmExtensionRecommendationIF,
      isRecommendationShown: true,
      isApproveOnly,
      isDatePickerOpen: false,
      extensionDateMin,
      decision: getDefaultDecision(),
      comment: isApproveOnly
        ? getRecordedDeclineReason()
        : getAgmExtensionDeclineText(recommendation?.declineReasons || []),
      extensionDate,
      // the month the date picker opens on
      pickerDate: (extensionDate || extensionDateMin || '').slice(0, 7),

      /** What staff are told when the rules grant the extension. */
      eligibleText: computed<{ title: string, text: string }>(() => {
        if (!recommendation?.approve || !recommendation.scenario) return null
        const { title, text } = AGM_EXTENSION_ELIGIBLE_TEXT[recommendation.scenario]
        return { title, text: text.replace('{date}', formatAgmExtensionDate(recommendation.extensionDate)) }
      }),

      /** Staff pick the date when the rules don't give one, or when they change a recorded decline. */
      showExtensionDate: computed<boolean>(() => {
        return (
          state.decision === ReviewStatus.APPROVED &&
          isAgmExtensionDateRequired(recommendation, props.review?.status)
        )
      }),

      showDeclineReason: computed<boolean>(() => {
        return (state.decision === ReviewStatus.REJECTED)
      }),

      extensionDateText: computed<string>(() => {
        return formatAgmExtensionDate(state.extensionDate)
      }),

      decisionRules: computed<Array<VuetifyRuleFunction>>(() => {
        return [
          (v: string) => !!v || 'A decision is required',
          (v: string) => !(isApproveOnly && v === ReviewStatus.REJECTED) || 'Select Approve to change the decision.'
        ]
      }),

      /** The field shows the date in words, so the rules read the date itself. */
      extensionDateRules: computed<Array<VuetifyRuleFunction>>(() => {
        const date = state.extensionDate
        return [
          () => !!date || 'An AGM extension date is required',
          () => (!currentDeadline || date > currentDeadline) ||
            'The AGM extension date must be after the current AGM deadline.'
        ]
      }),

      commentRules: computed<Array<VuetifyRuleFunction>>(() => {
        // the recorded reason is read only
        if (isApproveOnly) return []
        return [
          (v: string) => !!v?.trim() || 'A decline reason is required'
        ]
      }),

      /** What is sent on Submit: only the values that go with the decision. */
      result: computed<AgmExtensionDecisionIF>(() => {
        return {
          status: state.decision,
          comment: state.showDeclineReason ? state.comment.trim() : '',
          extensionDate: state.showExtensionDate ? state.extensionDate : ''
        }
      })
    })

    /** Validates the form and returns whether it is valid. */
    function validate (): boolean {
      return form.value.validate()
    }

    watch(() => state.decision, () => {
      // the other option's field is gone, and so are its errors
      form.value?.resetValidation()
    })

    watch(() => state.result, (result) => {
      emit('review-result', result)
    }, { immediate: true })

    return {
      form,
      validate,
      ReviewStatus,
      notEligibleTitle: AGM_EXTENSION_NOT_ELIGIBLE_TITLE,
      notEligibleTitleSeveral: AGM_EXTENSION_NOT_ELIGIBLE_TITLE_SEVERAL,
      reasonText: AGM_EXTENSION_REASON_TEXT,
      ...toRefs(state)
    }
  }
})
</script>

<style lang="scss" scoped>
.section-container {
  font-size: $px-16;
  color: $gray7;

  label,
  .row-label {
    color: $gray9;
  }
}

.col-sm-9 {
  font-size: $px-15;
}

.recommendation-text {
  font-size: $px-16;
  color: $gray7;

  strong {
    color: $gray9;
  }

  ol {
    margin-top: 0.25rem;
  }
}
</style>
