<template>
  <v-container
    id="agm-extension-reviews"
    class="pa-0"
  >
    <header class="view-header align-center justify-space-between mt-n1 mb-4">
      <h2 class="view-header__title">
        Annual General Meeting (AGM) Extension Reviews
      </h2>
    </header>

    <!-- Table Contents -->
    <AgmExtensionReviewTable />
  </v-container>
</template>

<script lang="ts">
import AgmExtensionReviewTable from './AgmExtensionReviewTable.vue'
import { defineComponent } from '@vue/composition-api'

export default defineComponent({
  name: 'AgmExtensionReviews',
  components: {
    AgmExtensionReviewTable
  }
})
</script>
