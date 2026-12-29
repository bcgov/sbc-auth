# Copyright © 2026 Province of British Columbia
#
# Licensed under the Apache License, Version 2.0 (the 'License');
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an 'AS IS' BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tests for the cloud run id token sent on namex api calls."""

from unittest.mock import MagicMock

from auth_api.services.affiliation import Affiliation
from auth_api.services.rest_service import METADATA_IDENTITY_URL, RestService

NAMEX_URL = "https://namex-api-dev.example.run.app/api/v1/requests/search"


def test_get_id_token_header(app, requests_mock):
    """Assert the cloud run token is fetched for the url's origin."""
    requests_mock.get(METADATA_IDENTITY_URL, text="gcp-token")
    with app.app_context():
        header = RestService.get_id_token_header(NAMEX_URL)
    assert header == {"X-Serverless-Authorization": "Bearer gcp-token"}
    assert requests_mock.last_request.qs == {"audience": ["https://namex-api-dev.example.run.app"]}
    assert requests_mock.last_request.headers["Metadata-Flavor"] == "Google"


def test_get_id_token_header_skips_non_https(app, requests_mock):
    """Assert no token is fetched for local or http urls."""
    with app.app_context():
        assert RestService.get_id_token_header("http://localhost:5000/api/v1") == {}
        assert RestService.get_id_token_header(None) == {}
    assert not requests_mock.called


def test_get_id_token_header_failure_is_ignored(app, requests_mock):
    """Assert a metadata server failure returns no header instead of raising."""
    requests_mock.get(METADATA_IDENTITY_URL, status_code=404)
    with app.app_context():
        assert RestService.get_id_token_header(NAMEX_URL) == {}


async def test_call_posts_in_parallel_adds_call_headers(app, mocker):
    """Assert per call headers are sent next to the keycloak token."""
    sent = []

    async def post(url, json=None, headers=None):
        sent.append((url, headers))
        resp = MagicMock(status=200)

        async def _json():
            return {}

        resp.json = _json
        return resp

    session = MagicMock()
    session.post = post
    session.__aenter__ = mocker.AsyncMock(return_value=session)
    session.__aexit__ = mocker.AsyncMock(return_value=False)
    mocker.patch("auth_api.services.rest_service.aiohttp.ClientSession", return_value=session)
    call_info = [
        {"url": NAMEX_URL, "payload": {}, "headers": {"X-Serverless-Authorization": "Bearer gcp-token"}},
        {"url": "https://legal-api/api/v2/businesses/search", "payload": {}},
    ]
    with app.app_context():
        await RestService.call_posts_in_parallel(call_info, "kc-token", 1)
    headers = dict(sent)
    assert headers[NAMEX_URL]["Authorization"] == "Bearer kc-token"
    assert headers[NAMEX_URL]["X-Serverless-Authorization"] == "Bearer gcp-token"
    assert "X-Serverless-Authorization" not in headers["https://legal-api/api/v2/businesses/search"]


def test_get_nr_details_sends_id_token(app, mocker):
    """Assert the NR lookup adds the cloud run token."""
    sa_token = mocker.patch.object(RestService, "get_service_account_token", return_value="kc-token")
    mocker.patch.object(RestService, "get_id_token_header", return_value={"X-Serverless-Authorization": "Bearer t"})
    get = mocker.patch.object(RestService, "get", return_value=MagicMock(json=lambda: {"nrNum": "NR 1234567"}))
    with app.app_context():
        Affiliation._get_nr_details("NR 1234567")  # pylint: disable=protected-access
    assert get.call_args.kwargs["additional_headers"] == {"X-Serverless-Authorization": "Bearer t"}
    assert get.call_args.kwargs["token"] == sa_token.return_value
