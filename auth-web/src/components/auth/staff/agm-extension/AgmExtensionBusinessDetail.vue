<template>
  <div
    v-if="!!review && !!business"
    id="agm-extension-business-detail"
  >
    <!-- Business Name -->
    <section class="section-container">
      <v-row no-gutters>
        <v-col
          cols="12"
          sm="3"
          class="pr-4"
        >
          <span class="row-label">Business Name</span>
        </v-col>
        <v-col
          cols="12"
          sm="9"
          class="pt-4 pt-sm-0"
        >
          <div id="business-name">
            {{ businessName || '[Unknown]' }}
          </div>
        </v-col>
      </v-row>
    </section>

    <!-- Incorporation Number -->
    <section class="section-container">
      <v-row no-gutters>
        <v-col
          cols="12"
          sm="3"
          class="pr-4"
        >
          <span class="row-label">Incorporation Number</span>
        </v-col>
        <v-col
          cols="12"
          sm="9"
          class="pt-4 pt-sm-0"
        >
          <div id="incorporation-number">
            {{ incorporationNumber || '[Unknown]' }}
          </div>
        </v-col>
      </v-row>
    </section>

    <!-- Business in Good Standing -->
    <section class="section-container">
      <v-row no-gutters>
        <v-col
          cols="12"
          sm="3"
          class="pr-4"
        >
          <span class="row-label">Business in Good Standing</span>
        </v-col>
        <v-col
          cols="12"
          sm="9"
          class="pt-4 pt-sm-0"
        >
          <div id="good-standing">
            {{ goodStanding }}
          </div>
        </v-col>
      </v-row>
    </section>

    <!-- Incorporation Date -->
    <section class="section-container">
      <v-row no-gutters>
        <v-col
          cols="12"
          sm="3"
          class="pr-4"
        >
          <span class="row-label">Incorporation Date</span>
        </v-col>
        <v-col
          cols="12"
          sm="9"
          class="pt-4 pt-sm-0"
        >
          <div id="incorporation-date">
            {{ incorporationDate || '[Unknown]' }}
          </div>
        </v-col>
      </v-row>
    </section>
  </div>
</template>

<script lang="ts">
import { computed, defineComponent, reactive, toRefs } from '@vue/composition-api'
import { AgmExtensionReviewIF } from '@/models/agm-extension-review'
import CommonUtils from '@/util/common-util'

export default defineComponent({
  name: 'AgmExtensionBusinessDetail',

  props: {
    review: { type: Object as () => AgmExtensionReviewIF, required: true },
    /** The business as it is now. */
    business: { type: Object as () => any, required: true }
  },

  setup (props) {
    const state = reactive({
      businessName: computed<string>(() => {
        return props.business?.legalName || props.review?.legalName
      }),

      incorporationNumber: computed<string>(() => {
        return props.business?.identifier || props.review?.businessIdentifier
      }),

      /** The standing now, which can differ from the standing when the request was submitted. */
      goodStanding: computed<string>(() => {
        const goodStanding = props.business?.goodStanding ?? props.review?.meta?.goodStanding
        if (goodStanding === true) return 'Yes'
        if (goodStanding === false) return 'No'
        return '[Unknown]'
      }),

      incorporationDate: computed<string>(() => {
        return CommonUtils.formatUtcToPacificDate(props.business?.foundingDate, 'MMMM D, YYYY')
      })
    })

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
  padding: 2rem 1.5rem;

  .row-label {
    color: $gray9;
    font-weight: bold;
  }
}

// reduce top whitespace for all sections except first one
section:not(:first-child) {
  padding-top: 1.5rem;
}

// clear bottom whitespace for all sections except last one
section:not(:last-child) {
  padding-bottom: 0;
}
</style>
