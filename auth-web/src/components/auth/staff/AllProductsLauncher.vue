<template>
  <v-card
    class="product-container"
    :href="businessURL"
  >
    <v-row
      align="center"
      no-gutters
    >
      <v-col
        class="product-icon"
        cols="auto"
        align-self="start"
      >
        <v-icon
          class="product-icon__list-border"
          color="primary"
          size="22"
        >
          mdi-format-list-bulleted
        </v-icon>
      </v-col>
      <v-col class="product-info">
        <h2>{{ title }}</h2>
        <p class="mt-3 mb-6">
          {{ text }}
        </p>
        <v-btn class="primary product-info__btn px-5">
          {{ btnText }}
          <v-icon>mdi-chevron-right</v-icon>
        </v-btn>
      </v-col>
    </v-row>
  </v-card>
</template>

<script lang="ts">
import { computed, defineComponent, reactive, toRefs } from '@vue/composition-api'
import ConfigHelper from '@/util/config-helper'
import { useI18n } from 'vue-i18n-composable'

export default defineComponent({
  setup () {
    const { t } = useI18n()

    const state = reactive({
      title: t('viewAllProductsLauncherTitle').toString(),
      text: t('viewAllProductsLauncherText').toString(),
      btnText: t('viewAllProductsLauncherBtn').toString()
    })

    const businessURL = computed(() => `${ConfigHelper.getBcrosDashboardURL()}?useAccountView=true`)

    return {
      ...toRefs(state),
      businessURL
    }
  }
})
</script>

<style lang="scss" scoped>
h2 {
  line-height: 1.5rem;
}

.product-container {
  border-left: 3px solid transparent;
  box-shadow: none;
  cursor: pointer;
  height: 100%;
  max-width: none;
  padding: 30px;

  &:hover {
    border-left: 3px solid $app-blue !important;
  }

  > .row {
    height: 100%;
  }
}
.product-icon {
  padding-right: 30px !important;

  &__list-border {
    border: 3px solid var(--v-primary-base);
    border-radius: 3px;
    padding: 2px;
    -webkit-text-stroke: 0.75px var(--v-primary-base);
  }
}
.product-info {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  height: 100%;

  p {
    color: $gray7;
    font-size: 1rem;
  }

  &__btn {
    font-weight: 600;
    height: 40px !important;
    text-transform: none;
    pointer-events: none;
    margin-top: auto;
  }
}
</style>
