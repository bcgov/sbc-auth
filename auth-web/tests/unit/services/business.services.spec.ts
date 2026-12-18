import BusinessService from '@/services/business.services'
import ConfigHelper from '@/util/config-helper'
import { ReviewStatus } from '@/models/continuation-review'
import { axios } from '@/util/http-util'
import sinon from 'sinon'

describe('Business Services - downloadDocument', () => {
  beforeEach(() => {
    window.URL.createObjectURL = vi.fn()
    window.URL.revokeObjectURL = vi.fn()
  })

  afterEach(() => {
    sinon.restore()
    vi.restoreAllMocks()
  })

  it('downloads a DRS document via the client endpoint', async () => {
    const documentKey = 'CORP-DS0100001003'
    const url = `${ConfigHelper.getLegalAPIV2Url()}/documents/client/${documentKey}`

    const get = sinon.stub(axios, 'get').withArgs(url).returns(
      Promise.resolve({ data: new Blob(), status: 200 })
    )

    const response = await BusinessService.downloadDocument(documentKey, 'Director Affidavit.pdf')

    expect(get.calledWith(url)).toBe(true)
    expect(response.status).toBe(200)
  })

  it('downloads a legacy Minio document via the legacy endpoint', async () => {
    const documentKey = '0071dbd6-6095-46f6-b5e4-cc859b0ebf27.pdf'
    const url = `${ConfigHelper.getLegalAPIV2Url()}/documents/${documentKey}`

    const get = sinon.stub(axios, 'get').withArgs(url).returns(
      Promise.resolve({ data: new Blob(), status: 200 })
    )

    const response = await BusinessService.downloadDocument(documentKey, 'Authorization File.pdf')

    expect(get.calledWith(url)).toBe(true)
    expect(response.status).toBe(200)
  })

  it('throws on missing parameters', async () => {
    await expect(BusinessService.downloadDocument('', 'file.pdf')).rejects.toThrow('Invalid parameters')
    await expect(BusinessService.downloadDocument('some-key', '')).rejects.toThrow('Invalid parameters')
  })
})

describe('Business Services - submitAgmExtensionReviewResult', () => {
  const url = `${ConfigHelper.getLegalAPIV2Url()}/admin/reviews/123`

  afterEach(() => {
    sinon.restore()
    vi.restoreAllMocks()
  })

  it('posts an approval with nothing else when the rules gave the date', async () => {
    const post = sinon.stub(axios, 'post').returns(Promise.resolve({ status: 201 }))

    const response = await BusinessService.submitAgmExtensionReviewResult(123, ReviewStatus.APPROVED, '', '')

    expect(post.calledOnceWithExactly(url, { status: 'APPROVED' })).toBe(true)
    expect(response.status).toBe(201)
  })

  it('posts an approval with the date staff picked', async () => {
    const post = sinon.stub(axios, 'post').returns(Promise.resolve({ status: 201 }))

    await BusinessService.submitAgmExtensionReviewResult(123, ReviewStatus.APPROVED, '', '2027-03-15')

    expect(post.calledOnceWithExactly(url, { status: 'APPROVED', agmExtensionDate: '2027-03-15' })).toBe(true)
  })

  it('posts a decline with its reason', async () => {
    const post = sinon.stub(axios, 'post').returns(Promise.resolve({ status: 201 }))

    await BusinessService.submitAgmExtensionReviewResult(123, ReviewStatus.REJECTED, 'Not in good standing.')

    expect(post.calledOnceWithExactly(url, { status: 'REJECTED', comment: 'Not in good standing.' })).toBe(true)
  })

  it('throws on missing parameters', async () => {
    const post = sinon.stub(axios, 'post')

    await expect(BusinessService.submitAgmExtensionReviewResult(0, ReviewStatus.APPROVED))
      .rejects.toThrow('Invalid parameters')
    await expect(BusinessService.submitAgmExtensionReviewResult(123, null))
      .rejects.toThrow('Invalid parameters')
    expect(post.called).toBe(false)
  })
})
