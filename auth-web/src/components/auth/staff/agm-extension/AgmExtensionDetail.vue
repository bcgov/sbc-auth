<template>
  <div
    v-if="!!agmExtension"
    id="agm-extension-detail"
  >
    <section
      v-for="row in rows"
      :key="row.id"
      class="section-container"
    >
      <v-row no-gutters>
        <v-col
          cols="12"
          sm="3"
          class="pr-4"
        >
          <span class="row-label">{{ row.label }}</span>
        </v-col>
        <v-col
          cols="12"
          sm="9"
          class="pt-4 pt-sm-0"
        >
          <div :id="row.id">
            {{ row.value || '[Unknown]' }}
          </div>
        </v-col>
      </v-row>
    </section>
  </div>
</template>

<script lang="ts">
import { computed, defineComponent, reactive, toRefs } from '@vue/composition-api'
import { AgmExtensionFilingIF } from '@/models/agm-extension-review'
import { formatAgmExtensionDate } from '@/util/agm-extension-review'

interface RowIF {
  id: string
  label: string
  value: string
}

export default defineComponent({
  name: 'AgmExtensionDetail',

  props: {
    filing: { type: Object as () => AgmExtensionFilingIF, required: true }
  },

  setup (props) {
    const state = reactive({
      agmExtension: computed<AgmExtensionFilingIF['agmExtension']>(() => {
        return props.filing?.agmExtension
      }),

      /** What the business entered. The AGM year and dates are asked for only when they apply. */
      rows: computed<Array<RowIF>>(() => {
        const agmExtension = state.agmExtension
        if (!agmExtension) return [] // safety check

        const rows: Array<RowIF> = [
          { id: 'is-first-agm', label: 'Is this the first AGM?', value: agmExtension.isFirstAgm ? 'Yes' : 'No' }
        ]

        if (!agmExtension.isFirstAgm) {
          rows.push(
            { id: 'agm-year', label: 'AGM Year', value: agmExtension.year },
            {
              id: 'previous-agm-date',
              label: 'Most recent annual reference date or AGM date',
              value: formatAgmExtensionDate(agmExtension.prevAgmRefDate)
            }
          )
        }

        rows.push({
          id: 'is-previous-extension',
          label: 'Has an extension been requested for this AGM year already?',
          value: agmExtension.extReqForAgmYear ? 'Yes' : 'No'
        })

        if (agmExtension.extReqForAgmYear) {
          rows.push({
            id: 'previous-extension-expiry',
            label: 'Date of extension expiry',
            value: formatAgmExtensionDate(agmExtension.expireDateCurrExt)
          })
        }

        return rows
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
