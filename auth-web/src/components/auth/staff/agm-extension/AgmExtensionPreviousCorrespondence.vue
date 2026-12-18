<template>
  <section
    v-if="!!review && !!filing"
    id="agm-extension-previous-correspondence"
    class="section-container"
  >
    <v-row no-gutters>
      <v-col
        cols="12"
        sm="3"
        class="pr-4"
      >
        <label class="font-weight-bold">Previous Correspondence</label>
      </v-col>

      <v-col
        id="correspondences"
        cols="12"
        sm="9"
        class="pt-4 pt-sm-0"
      >
        <div
          v-for="(item, index) in correspondences"
          :key="index"
          class="correspondence"
          :class="{ 'mt-2': index > 0 }"
        >
          {{ item }}
        </div>
      </v-col>
    </v-row>
  </section>
</template>

<script lang="ts">
import { AgmExtensionFilingIF, AgmExtensionReviewIF } from '@/models/agm-extension-review'
import { computed, defineComponent, reactive, toRefs } from '@vue/composition-api'
import CommonUtils from '@/util/common-util'
import { ReviewStatus } from '@/models/continuation-review'

export default defineComponent({
  name: 'AgmExtensionPreviousCorrespondence',

  props: {
    review: { type: Object as () => AgmExtensionReviewIF, required: true },
    filing: { type: Object as () => AgmExtensionFilingIF, required: true }
  },

  setup (props) {
    const state = reactive({
      /** The decisions staff made, newest first, then the request itself. */
      correspondences: computed<Array<string>>(() => {
        if (!props.review) return [] // safety check

        const decisions = {
          [ReviewStatus.APPROVED]: 'Request Approved',
          [ReviewStatus.REJECTED]: 'Request Declined'
        }

        const list = [...(props.review.results || [])]
          .filter(result => !!decisions[result.status])
          .sort((a, b) => (b.creationDate || '').localeCompare(a.creationDate || ''))
          .map(result => toCorrespondence(result.creationDate, decisions[result.status], result.reviewer))

        // the name comes from the review, older API responses have it on the filing only
        const submitter = props.review.submitter || props.filing?.header?.submitter
        list.push(toCorrespondence(props.review.submissionDate, 'Request Submitted', submitter))

        return list
      })
    })

    /** Sample output: "Jun 3, 2024 at 9:20 am Pacific time, Request Approved, Staffanie Stafford". */
    function toCorrespondence (date: string, action: string, name: string): string {
      const dateTime = CommonUtils.formatUtcToPacificDate(date, 'MMM D, YYYY [at] h:mm a [Pacific time]')
      return [dateTime, action, name].filter(Boolean).join(', ')
    }

    return {
      ...toRefs(state)
    }
  }
})
</script>

<style lang="scss" scoped>
.section-container {
  font-size: $px-16;
  color: $gray7;

  label {
    color: $gray9;
  }
}

.col-sm-9 {
  font-size: $px-15;
}

#correspondences {
  max-height: 32rem !important;
  overflow: hidden auto;
}
</style>
