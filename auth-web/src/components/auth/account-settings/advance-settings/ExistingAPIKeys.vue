<template>
  <div>
    <header class="view-header align-center mt-n1 mb-7">
      <div>
        <h2
          class="view-header__title"
          data-test="api-keys-title"
        >
          {{ apiKeysTitle }}
        </h2>
        <p
          v-if="isCreateApiKeyEnabled"
          class="mb-0 mt-1"
          data-test="api-key-counts"
        >
          <strong>{{ namedKeyCount }}/{{ maxNamedKeys }}</strong> Named Keys |
          <strong>{{ unnamedKeyCount }}</strong> Unnamed Keys
        </p>
      </div>
      <v-btn
        v-if="isCreateKeyAllowed"
        large
        depressed
        class="px-6"
        color="primary"
        aria-label="Create Key"
        data-test="create-api-key-button"
        :disabled="isCreateFormOpen || isNamedKeyLimitNoticeShown"
        @click="startCreateKey()"
      >
        <v-icon
          class="mr-2"
          size="18"
        >
          mdi-key-outline
        </v-icon>
        Create Key
      </v-btn>
    </header>

    <!-- Not eligible for API access alert -->
    <v-alert
      v-if="isApiEligibilityWarningDisplayed"
      class="api-eligibility-alert mb-7"
      icon="mdi-alert"
      data-test="api-eligibility-warning"
    >
      <div>
        To create API keys, please set up a payment method in
        <router-link :to="{ name: Pages.PRODUCT_SETTINGS }">
          Products and Payment.
        </router-link>
      </div>
      <div>
        <strong>Note</strong>: Paid services accessed with API keys require pre-authorized debit (PAD) as the
        payment method.
      </div>
    </v-alert>

    <!-- Eligibility check failed alert -->
    <v-alert
      v-if="isEligibilityCheckErrorDisplayed"
      class="api-eligibility-error-alert mb-7"
      icon="mdi-alert"
      data-test="api-eligibility-error"
    >
      <strong>Error</strong>: We were not able to check your eligibility to create API keys. Please refresh the
      page and try again later.
    </v-alert>

    <p
      v-if="isApiKeyListDisplayed && isCreateApiKeyEnabled"
      class="mb-6 mt-1"
      data-test="api-key-counts"
    >
      <strong>{{ namedKeyCount }}/{{ maxNamedKeys }}</strong> Named Keys |
      <strong>{{ unnamedKeyCount }}</strong> Unnamed Keys
    </p>
    <!-- Create key -->
    <div
      v-if="isCreateFormOpen"
      class="d-flex align-start mb-7"
      data-test="create-api-key-form"
    >
      <v-text-field
        v-model="newKeyName"
        filled
        dense
        class="key-name-input"
        hide-details="auto"
        placeholder="Enter an API Key Name (Optional)"
        aria-label="Enter an API Key Name (Optional)"
        maxlength="100"
        hint="This will help you identify the key in the list later"
        persistent-hint
        data-test="key-name-input"
        @keyup.enter="createKey()"
      />
      <v-btn
        outlined
        large
        depressed
        color="primary"
        class="ml-6 px-7"
        aria-label="Cancel"
        data-test="cancel-create-key-button"
        :disabled="isCreating"
        @click="closeCreateForm()"
      >
        Cancel
      </v-btn>
      <v-btn
        large
        depressed
        color="primary"
        class="ml-3 px-8 font-weight-bold"
        aria-label="Create"
        data-test="confirm-create-key-button"
        :loading="isCreating"
        :disabled="isCreating"
        @click="createKey()"
      >
        Create
      </v-btn>
    </div>

    <!-- Named key limit reached -->
    <div
      v-if="isNamedKeyLimitNoticeShown"
      class="mb-7"
      data-test="named-key-limit-notice"
    >
      <p class="mb-5">
        You have reached the maximum of {{ maxNamedKeys }} named API keys. To create another named key,
        delete one you no longer use. You can still create unnamed keys.
      </p>
      <div class="d-flex justify-end">
        <v-btn
          outlined
          large
          depressed
          color="primary"
          class="px-7"
          aria-label="Cancel"
          data-test="cancel-unnamed-key-button"
          :disabled="isCreating"
          @click="isNamedKeyLimitNoticeOpen = false"
        >
          Cancel
        </v-btn>
        <v-btn
          large
          depressed
          color="primary"
          class="ml-3 px-8 font-weight-bold"
          aria-label="Create"
          data-test="create-unnamed-key-button"
          :loading="isCreating"
          :disabled="isCreating"
          @click="createUnnamedKey()"
        >
          Create
        </v-btn>
      </div>
    </div>

    <div>
      <!-- current (legacy) table when EnableCreateApiKey feature flag is disabled -->
      <v-data-table
        v-if="!isCreateApiKeyEnabled"
        class="apikey-list"
        data-test="api-key-table"
        :headers="legacyActivityHeader"
        :items="apiKeyList"
        no-data-text="No API Keys"
        :loading="isLoading"
        loading-text="loading text"
        disable-pagination
        hide-default-footer
      >
        <template #loading>
          Loading...
        </template>
        <template #[`item.apiKeyName`]="{ item }">
          <div class=" font-weight-bold">
            {{ item.apiKeyName }}
          </div>
        </template>
        <template #[`item.environment`]="{ item }">
          <div class="text-capitalize">
            {{ item.environment }}
          </div>
        </template>
        <template #[`item.action`]="{ item }">
          <!-- Revoke -->
          <v-btn
            outlined
            aria-label="Revoke"
            title="Revoke"
            color="primary"
            :data-test="getIndexedTag('confirm-button', item.apiKeyName)"
            @click="confirmationModal(item)"
          >
            Revoke
          </v-btn>
        </template>
      </v-data-table>

      <!-- new table when EnableCreateApiKey feature flag is enabled -->
      <v-data-table
        v-else-if="isApiKeyListDisplayed"
        class="apikey-list mb-10"
        data-test="api-key-table"
        :headers="activityHeader"
        :items="apiKeyList"
        item-key="apiKey"
        no-data-text="No API Keys"
        :loading="isLoading"
        loading-text="Loading..."
        sort-by="keyCreatedDate"
        :sort-desc="true"
        :items-per-page="PAGE_LIMIT"
        :hide-default-footer="apiKeyList.length <= PAGE_LIMIT"
      >
        <template #loading>
          Loading...
        </template>
        <template #[`item.apiKeyName`]="{ item }">
          <div class=" font-weight-bold">
            {{ getKeyName(item) }}
          </div>
          <v-chip
            v-if="item.isNewlyAdded"
            x-small
            label
            color="primary"
            text-color="white"
            class="font-weight-bold mt-1"
            data-test="new-api-key-chip"
          >
            ADDED
          </v-chip>
        </template>
        <template #[`item.apiKey`]="{ item }">
          <div class="d-flex align-center masked-key">
            <span>{{ maskApiKey(item.apiKey) }}</span>
            <!-- only active keys can be copied -->
            <v-btn
              v-if="item.apiKey && isKeyActive(item)"
              icon
              color="primary"
              class="copy-key-btn"
              aria-label="copy api key"
              title="Copy API Key"
              data-test="copy-key-button"
              @click="copyApiKey(item)"
            >
              <v-icon size="20">
                mdi-content-copy
              </v-icon>
            </v-btn>
          </div>
        </template>
        <template #[`item.keyStatus`]="{ item }">
          <span data-test="key-status-chip">{{ getKeyStatusLabel(item) }}</span>
        </template>
        <template #[`item.keyCreatedDate`]="{ item }">
          {{ item.keyCreatedDate ? formatDate(item.keyCreatedDate, 'MMMM DD, YYYY') : '-' }}
        </template>
        <template #[`item.action`]="{ item }">
          <!-- Revoke -->
          <v-btn
            v-if="isKeyActive(item)"
            depressed
            aria-label="Revoke"
            color="primary"
            data-test="confirm-button"
            @click="confirmationModal(item)"
          >
            Revoke
          </v-btn>
          <!-- Delete, only revoked keys can be deleted -->
          <v-btn
            v-else-if="isKeyRevoked(item)"
            depressed
            aria-label="Delete"
            color="primary"
            data-test="delete-button"
            @click="confirmDelete(item)"
          >
            Delete
          </v-btn>
        </template>
      </v-data-table>
    </div>

    <!-- Confirm Revoke Dialog -->
    <ModalDialog
      ref="confirmActionDialog"
      title="Revoke API Key?"
      dialog-class="info-dialog"
      max-width="650"
      :show-icon="false"
      show-close-icon
      data-test="confirmation-modal"
    >
      <template #text>
        <p class="mb-0">
          Revoking will immediately disable this API key. Are you sure you wish to revoke API Key:
          <strong>{{ getKeyName(selectedApi) }}</strong> ?
        </p>
      </template>
      <template #actions>
        <v-btn
          outlined
          large
          depressed
          color="primary"
          class="px-7"
          aria-label="Cancel"
          data-test="cancel-revoke-key-button"
          :disabled="isLoading"
          @click="close($refs.confirmActionDialog)"
        >
          Cancel
        </v-btn>
        <v-btn
          large
          depressed
          color="primary"
          class="ml-3 px-8 font-weight-bold"
          aria-label="Revoke"
          data-test="confirm-revoke-key-button"
          :loading="isLoading"
          :disabled="isLoading"
          @click="revokeApi()"
        >
          Revoke
        </v-btn>
      </template>
    </ModalDialog>

    <!-- Confirm Delete Dialog -->
    <ModalDialog
      ref="confirmDeleteDialog"
      title="Delete API Key?"
      dialog-class="info-dialog"
      max-width="650"
      :show-icon="false"
      show-close-icon
      data-test="confirm-delete-modal"
    >
      <template #text>
        <p class="mb-2">
          Deleting this API key will permanently remove it. This action cannot be undone.
        </p>
        <p class="mb-0">
          Are you sure you want to delete API Key: <strong>{{ getKeyName(selectedApi) }}</strong> ?
        </p>
      </template>
      <template #actions>
        <v-btn
          outlined
          large
          depressed
          color="primary"
          class="px-7"
          aria-label="Cancel"
          data-test="cancel-delete-key-button"
          :disabled="isLoading"
          @click="close($refs.confirmDeleteDialog)"
        >
          Cancel
        </v-btn>
        <v-btn
          large
          depressed
          color="error"
          class="ml-3 px-8 font-weight-bold"
          aria-label="Delete"
          data-test="confirm-delete-key-button"
          :loading="isLoading"
          :disabled="isLoading"
          @click="deleteApi()"
        >
          Delete
        </v-btn>
      </template>
    </ModalDialog>

    <!-- Revoke Success Dialog -->
    <ModalDialog
      ref="revokeSuccessDialog"
      dialog-class="info-dialog"
      max-width="650"
      :show-icon="false"
      show-close-icon
      data-test="revoke-success-modal"
    >
      <template #title>
        <v-icon
          color="success"
          class="mr-2"
        >
          mdi-check
        </v-icon>
        API Key Has Been Revoked
      </template>
      <template #text>
        <p class="mb-0">
          <strong>{{ revokedKeyName }}</strong> has been revoked.
        </p>
      </template>
      <template #actions>
        <v-btn
          large
          depressed
          color="primary"
          class="px-8 font-weight-bold"
          aria-label="Close"
          data-test="close-revoke-success-button"
          @click="close($refs.revokeSuccessDialog)"
        >
          Close
        </v-btn>
      </template>
    </ModalDialog>

    <!-- Alert Dialog (Success / Error) -->
    <ModalDialog
      ref="successDialog"
      dialog-class="info-dialog"
      max-width="650"
      :show-icon="false"
      show-close-icon
      data-test="alert-modal"
    >
      <template #title>
        <v-icon
          :color="notificationColor"
          class="mr-2"
        >
          {{ alertIcon }}
        </v-icon>
        {{ alertTitle }}
      </template>
      <template #text>
        <p class="mb-0">
          <template v-if="alertTextPrefix">
            {{ alertTextPrefix }}
          </template><strong v-if="alertKeyName">{{ alertKeyName }}</strong> {{ alertText }}
        </p>
      </template>
      <template #actions>
        <v-btn
          large
          depressed
          color="primary"
          class="px-8 font-weight-bold"
          @click="close($refs.successDialog)"
        >
          Close
        </v-btn>
      </template>
    </ModalDialog>

    <CreateApiKeySuccessModal
      ref="createKeySuccessModal"
      :api-key="generatedApiKey"
      :api-key-name="generatedApiKeyName"
      :environment-label="apiKeysEnvironmentLabel"
    />
  </div>
</template>

<script lang="ts">
import { Action, State } from 'pinia-class'
import { ApiKey, OrgApiKeysResponse, Organization } from '@/models/Organization'
import { Component, Mixins } from 'vue-property-decorator'
import { LDFlags, Pages } from '@/util/constants'
import AccountChangeMixin from '@/components/auth/mixins/AccountChangeMixin.vue'
import { ApiEligibility } from '@/models/ApiEligibility'
import { ApiTermsStatus } from '@/models/ApiTermsStatus'
import CommonUtils from '@/util/common-util'
import CreateApiKeySuccessModal from '@/components/auth/account-settings/advance-settings/CreateApiKeySuccessModal.vue'
import LaunchDarklyService from 'sbc-common-components/src/services/launchdarkly.services'
import ModalDialog from '@/components/auth/common/ModalDialog.vue'
import { copyApiKeyToClipboard } from '@/util/api-key-util'
import { useOrgStore } from '@/stores/org'

@Component({
  components: {
    ModalDialog,
    CreateApiKeySuccessModal
  }
})
export default class ExistingAPIKeys extends Mixins(AccountChangeMixin) {
  @State(useOrgStore) readonly currentOrganization!: Organization
  @State(useOrgStore) readonly apiKeysEnvironmentLabel!: string
  @Action(useOrgStore) readonly getOrgApiKeys!: (orgId: any, all?: boolean) => Promise<Partial<OrgApiKeysResponse>>
  @Action(useOrgStore) readonly createOrgApiKey!: (orgId: any, payload: any) => Promise<any>
  @Action(useOrgStore) readonly revokeOrgApiKeys!: (orgId: any) => Promise<any>
  @Action(useOrgStore) readonly deleteOrgApiKey!: (apiDetails: any) => Promise<any>
  @Action(useOrgStore) readonly getApiTermsStatus!: (orgId: number) => Promise<ApiTermsStatus>
  @Action(useOrgStore) readonly getApiEligibility!: (orgId: number) => Promise<ApiEligibility>

  public readonly PAGE_LIMIT = 5
  public readonly Pages = Pages
  public isApiEligible = false
  public isEligibilityLoading = true
  public isEligibilityCheckFailed = false
  // the limit comes from the API with the key list, it's null until the keys are loaded
  public maxNamedKeys: number = null
  public isLoading = true
  public isCreating = false
  public isCreateFormOpen = false
  public newKeyName = ''
  public isNamedKeyLimitNoticeOpen = false
  public alertText = ''
  public alertKeyName = ''
  public alertTextPrefix = ''
  public alertTitle = ''
  public alertIcon = 'mdi-check'
  public notificationColor = 'success'
  public selectedApi: any = {}
  public revokedKeyName = ''
  public generatedApiKey = ''
  public generatedApiKeyName = ''

  get isCreateApiKeyEnabled (): boolean {
    return LaunchDarklyService.getFlag(LDFlags.EnableCreateApiKey)
  }

  // eligibility is only checked when creating keys feature flag is enabled
  get isEligibilityPending (): boolean {
    return this.isCreateApiKeyEnabled && this.isEligibilityLoading
  }

  // warning is only shown when the check confirmed the account isn't eligible
  get isApiEligibilityWarningDisplayed (): boolean {
    return this.isCreateApiKeyEnabled && !this.isEligibilityPending && !this.isEligibilityCheckFailed &&
      !this.isApiEligible
  }

  get isEligibilityCheckErrorDisplayed (): boolean {
    return this.isCreateApiKeyEnabled && !this.isEligibilityPending && this.isEligibilityCheckFailed
  }

  get isCreateKeyAllowed (): boolean {
    return this.isCreateApiKeyEnabled && !this.isEligibilityPending && this.isApiEligible
  }

  // api key info is hidden until eligibility is checked
  get isApiKeyListDisplayed (): boolean {
    return !this.isEligibilityPending && !this.isApiEligibilityWarningDisplayed
  }

  // counts include revoked keys, as they are listed until deleted
  get namedKeyCount (): number {
    return this.apiKeyList.filter(key => this.isKeyNamed(key)).length
  }

  // empty when the flag is off or the environment is not yet known, so a wrong environment is never shown
  get environmentTitle (): string {
    return this.isCreateApiKeyEnabled ? this.apiKeysEnvironmentLabel : ''
  }

  get apiKeysTitle (): string {
    return this.environmentTitle ? `${this.environmentTitle} API Keys` : 'API Keys'
  }

  get unnamedKeyCount (): number {
    return this.apiKeyList.length - this.namedKeyCount
  }

  get isNamedKeyLimitReached (): boolean {
    return this.maxNamedKeys !== null && this.namedKeyCount >= this.maxNamedKeys
  }

  // the notice goes away once a named key is deleted
  get isNamedKeyLimitNoticeShown (): boolean {
    return this.isNamedKeyLimitNoticeOpen && this.isNamedKeyLimitReached
  }

  private formatDate = CommonUtils.formatDisplayDate

  $refs: {
    successDialog: InstanceType<typeof ModalDialog>
    confirmActionDialog: InstanceType<typeof ModalDialog>
    confirmDeleteDialog: InstanceType<typeof ModalDialog>
    revokeSuccessDialog: InstanceType<typeof ModalDialog>
    createKeySuccessModal: InstanceType<typeof CreateApiKeySuccessModal>
  }

  public apiKeyList: ApiKey[] = []

  // headers of the old table, shown when EnableCreateApiKey feature flag is disabled
  public readonly legacyActivityHeader = [
    {
      text: 'Name',
      align: 'left',
      sortable: false,
      value: 'apiKeyName',
      class: 'bold-header'
    },
    {
      text: 'Environment',
      align: 'left',
      sortable: false,
      value: 'environment',
      class: 'bold-header'
    },
    {
      text: 'API Key',
      align: 'left',
      sortable: false,
      value: 'apiKey',
      class: 'bold-header'
    },
    {
      text: 'Actions',
      align: 'right',
      sortable: false,
      value: 'action',
      class: 'bold-header'
    }
  ]

  public readonly activityHeader = [
    {
      text: 'Name',
      align: 'left',
      sortable: false,
      value: 'apiKeyName',
      class: 'bold-header',
      width: '20%'
    },
    {
      text: 'Key',
      align: 'left',
      sortable: false,
      value: 'apiKey',
      class: 'bold-header',
      width: '20%'
    },
    {
      text: 'Status',
      align: 'left',
      sortable: false,
      value: 'keyStatus',
      class: 'bold-header',
      width: '20%'
    },
    {
      text: 'Created Date',
      align: 'left',
      sortable: false,
      value: 'keyCreatedDate',
      class: 'bold-header',
      // keep the date on one line
      cellClass: 'text-no-wrap'
    },
    {
      text: 'Actions',
      align: 'right',
      sortable: false,
      value: 'action',
      class: 'bold-header',
      width: '200px'
    }
  ]

  public async mounted () {
    this.setAccountChangedHandler(this.initialize)
    // keys are loaded first so we know the named key limit
    await this.initialize()
    // user is routed back with openCreateKey param after accepting the API terms of use
    if (this.$route?.params?.openCreateKey === 'true' && this.isCreateKeyAllowed) {
      await this.$nextTick()
      this.openCreateKeyForm()
    }
  }

  public async initialize () {
    await Promise.all([this.loadApiKeys(), this.checkApiEligibility()])
  }

  public async checkApiEligibility () {
    if (!this.isCreateApiKeyEnabled) {
      return
    }
    this.isEligibilityLoading = true
    this.isEligibilityCheckFailed = false
    try {
      const eligibility = await this.getApiEligibility(this.currentOrganization.id)
      this.isApiEligible = eligibility?.isApiEligible === true
    } catch (e) {
      this.isApiEligible = false
      this.isEligibilityCheckFailed = true
      // eslint-disable-next-line no-console
      console.error(e)
    } finally {
      this.isEligibilityLoading = false
    }
  }

  public async loadApiKeys () {
    this.isLoading = true
    this.apiKeyList = []
    try {
      // legacy table (when feature flag off) should load only active keys
      // new table (feature flag on) will load all api keys, active and revoked
      const shouldShowAllKeys = this.isCreateApiKeyEnabled
      const resp: any = await this.getOrgApiKeys(this.currentOrganization.id, shouldShowAllKeys)
      this.apiKeyList = resp?.consumer?.consumerKey || []
      this.maxNamedKeys = resp?.maxNamedKeys ?? null
      this.isLoading = false
    } catch (e) {
      this.isLoading = false
    }
  }

  // skip the terms page when the latest API terms already accepted
  public async startCreateKey () {
    try {
      const status = await this.getApiTermsStatus(this.currentOrganization.id)
      if (status?.isAccepted) {
        this.openCreateKeyForm()
        return
      }
    } catch (e) {
      // the API enforces acceptance when creating a key
      // eslint-disable-next-line no-console
      console.error(e)
    }
    this.goToApiTerms()
  }

  public goToApiTerms () {
    this.$router.push({ name: 'api-terms-of-use', params: { orgId: String(this.currentOrganization.id) } })
  }

  public openCreateKeyForm () {
    // only unnamed keys can be created once the named key limit is reached
    if (this.isNamedKeyLimitReached) {
      this.isNamedKeyLimitNoticeOpen = true
      return
    }
    this.newKeyName = ''
    this.isCreateFormOpen = true
  }

  public closeCreateForm () {
    this.isCreateFormOpen = false
    this.newKeyName = ''
  }

  // the name is optional - a key created without it is an unnamed key
  public async createKey () {
    if (this.isCreating) return
    await this.onCreateKey({ apiKeyName: this.newKeyName.trim() || undefined })
  }

  public async createUnnamedKey () {
    await this.onCreateKey({})
    this.isNamedKeyLimitNoticeOpen = false
  }

  public async onCreateKey ({ apiKeyName }: { apiKeyName?: string }) {
    this.isCreating = true
    const existingKeys = this.apiKeyList
    try {
      // the env is not sent - the API gets it from the env the user logged into
      const resp: any = await this.createOrgApiKey(this.currentOrganization.id, { apiKeyName })
      const [newKey] = resp?.consumer?.consumerKey ?? []
      if (!newKey) {
        this.closeCreateForm()
        await this.loadApiKeys()
        this.openAlert(
          'warning',
          'mdi-alert-outline',
          'API key has been created',
          '',
          'The key value could not be displayed. If you need it, revoke this key and create a new one.'
        )
        return
      }

      newKey.isNewlyAdded = true
      // the create response may not have the date, it's needed to sort the new key to the top
      newKey.keyCreatedDate ??= new Date().toISOString()
      this.apiKeyList = [newKey, ...existingKeys]
      this.generatedApiKey = newKey.apiKey
      this.generatedApiKeyName = this.getKeyName(newKey)

      this.closeCreateForm()
      await this.$nextTick()
      this.$refs.createKeySuccessModal.open()
    } catch (e) {
      // eslint-disable-next-line no-console
      console.error(e)
      const errorCode = e?.response?.data?.code
      if (errorCode === 'API_TERMS_NOT_ACCEPTED') {
        // e.g. a new terms version was published since the terms page was shown
        this.closeCreateForm()
        this.goToApiTerms()
        return
      }
      this.closeCreateForm()
      if (errorCode === 'API_ACCESS_NOT_ELIGIBLE') {
        this.isApiEligible = false
      }
      if (errorCode === 'API_KEY_NAMED_LIMIT_REACHED') {
        // eg: if a named key was created in another tab
        await this.loadApiKeys()
        if (this.isNamedKeyLimitReached) {
          this.isNamedKeyLimitNoticeOpen = true
          return
        }
      }
      const message = this.getErrorMessage(e, [
        'API_TERMS_NOT_FOUND', 'API_KEY_NAMED_LIMIT_REACHED', 'API_ACCESS_NOT_ELIGIBLE', 'SERVICE_UNAVAILABLE'
      ]) || 'The API key could not be created at this time. Please try again.'
      this.openAlert('error', 'mdi-alert', 'Unable to Create API Key', '', message)
    } finally {
      this.isCreating = false
    }
  }

  private openAlert (color: string, icon: string, title: string, keyName: string, text: string, textPrefix = '') {
    this.notificationColor = color
    this.alertIcon = icon
    this.alertTitle = title
    this.alertKeyName = keyName
    this.alertTextPrefix = textPrefix
    this.alertText = text
    this.$refs.successDialog.open()
  }

  public getErrorMessage (e: any, codes: string[]): string {
    const data = e?.response?.data
    return codes.includes(data?.code) ? data.message : ''
  }

  public isKeyActive (item: any): boolean {
    return item.keyStatus === 'approved'
  }

  public isKeyRevoked (item: any): boolean {
    return item.keyStatus === 'revoked'
  }

  public getKeyStatusLabel (item: any): string {
    if (this.isKeyActive(item)) return 'Active'
    if (this.isKeyRevoked(item)) return 'Revoked'
    const status = item.keyStatus || ''
    return status.charAt(0).toUpperCase() + status.slice(1)
  }

  public isKeyNamed (item: any): boolean {
    return !!item?.apiKeyName?.trim()
  }

  public getKeyName (item: any): string {
    return this.isKeyNamed(item) ? item.apiKeyName.trim() : 'Unnamed Key'
  }

  // mask the key for ui only, full key can be copied with the copy button
  public maskApiKey (key: string): string {
    return !key ? '' : `${'*'.repeat(4)}${key.slice(-4)}`
  }

  public async copyApiKey (item: any): Promise<void> {
    await copyApiKeyToClipboard(item.apiKey, this.getKeyName(item))
  }

  public confirmationModal (apiKey) {
    this.selectedApi = apiKey
    this.$refs.confirmActionDialog.open()
  }

  public confirmDelete (apiKey) {
    this.selectedApi = apiKey
    this.$refs.confirmDeleteDialog.open()
  }

  public async revokeApi () {
    await this.runKeyAction(this.revokeOrgApiKeys, 'Revoked', this.$refs.confirmActionDialog)
  }

  public async deleteApi () {
    await this.runKeyAction(this.deleteOrgApiKey, 'Deleted', this.$refs.confirmDeleteDialog)
  }

  private async runKeyAction (
    keyAction: (apiDetails: any) => Promise<any>, result: 'Revoked' | 'Deleted', confirmDialog: any
  ) {
    const orgId = this.currentOrganization.id
    const { apiKey } = this.selectedApi
    const apiKeyName = this.getKeyName(this.selectedApi)
    const apiKeys = { orgId, apiKey }
    this.isLoading = true
    let isSuccess = false
    let errorMessage = ''
    try {
      isSuccess = !!(await keyAction(apiKeys))
    } catch (e) {
      // eslint-disable-next-line no-console
      console.error(e)
      errorMessage = this.getErrorMessage(e, ['API_KEY_NOT_REVOKED', 'DATA_NOT_FOUND'])
    }
    this.selectedApi = {}
    confirmDialog.close()
    // always reload, as a failed request may still have changed the key (e.g. changed in another tab)
    await this.loadApiKeys()
    if (!isSuccess) {
      const title = `Unable to ${result === 'Revoked' ? 'Revoke' : 'Delete'} API Key`
      const keyName = errorMessage ? '' : apiKeyName
      const text = errorMessage || `could not be ${result.toLowerCase()} at this time. Please try again.`
      const textPrefix = errorMessage ? '' : 'The API Key:'
      this.openAlert('error', 'mdi-alert', title, keyName, text, textPrefix)
      return
    }
    // a revoked key has its own success dialog
    if (result === 'Revoked') {
      this.revokedKeyName = apiKeyName
      this.$refs.revokeSuccessDialog.open()
      return
    }
    this.openAlert('success', 'mdi-check', 'API Key Has Been Deleted', apiKeyName, 'has been deleted.')
  }

  public close (dialog) {
    dialog.close()
  }

  public getIndexedTag (tag, idx) {
    return `${tag}-${idx}`
  }
}
</script>

<style lang="scss" scoped>
.v-alert.api-eligibility-alert {
  border-radius: 4px;
  border: 1px solid $BCgovGold5;
  background: $BCgovGold0;
  color: $gray7;
  font-size: 14px;

  ::v-deep .v-icon {
    color: $app-alert-orange;
  }
}

.v-alert.api-eligibility-error-alert {
  border-radius: 4px;
  border: 1px solid $app-red;
  background: rgba($app-red, 0.1);
  color: $gray7;
  font-size: 14px;

  ::v-deep .v-icon {
    color: $app-red;
  }
}

.view-header {
  display: flex;
  flex-direction: row;
  justify-content: space-between;
}

::v-deep {
  .v-data-table th {
    white-space: nowrap;
  }

  .v-data-table td {
    padding-top: 1rem !important;
    padding-bottom: 1rem !important;
    height: auto;
    vertical-align: top;
  }

  .v-badge--inline .v-badge__wrapper {
    margin-left: 0;

    .v-badge__badge {
      margin-right: -0.25rem;
      margin-left: 0.25rem;
    }
  }
}
.masked-key {
  margin: -10px 0;
  min-height: 44px;
}

.copy-key-btn.v-btn--icon {
  width: 44px;
  height: 44px;
}
// match the height of the large buttons (44px) next to the input
.key-name-input ::v-deep .v-input__slot {
  min-height: 44px;
}
.notify-checkbox {
  justify-content: center;

  ::v-deep {
    .v-input__slot {
      margin-bottom: 0 !important;
    }
  }
}
</style>
