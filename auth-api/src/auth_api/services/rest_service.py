# Copyright © 2019 Province of British Columbia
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
"""Service to invoke Rest services."""

import asyncio
import json
from collections.abc import Iterable
from http import HTTPStatus
from urllib.parse import urlparse

import aiohttp
import requests
from aiohttp.client_exceptions import ClientConnectorError  # pylint:disable=ungrouped-imports
from flask import current_app, request
from requests.adapters import HTTPAdapter  # pylint:disable=ungrouped-imports

# pylint:disable=ungrouped-imports
from requests.exceptions import ConnectionError as ReqConnectionError
from requests.exceptions import ConnectTimeout, HTTPError
from urllib3.util.retry import Retry

from auth_api.exceptions import ServiceUnavailableException
from auth_api.utils.cache import cache
from auth_api.utils.enums import AuthHeaderType, ContentType

METADATA_IDENTITY_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity"
RETRY_ADAPTER = HTTPAdapter(max_retries=Retry(total=5, backoff_factor=1, status_forcelist=[404]))


class RestService:
    """Service to invoke Rest services which uses OAuth 2.0 implementation."""

    @staticmethod
    def _invoke(  # pylint: disable=too-many-positional-arguments,too-many-arguments
        rest_method,
        endpoint,
        token=None,
        auth_header_type: AuthHeaderType = AuthHeaderType.BEARER,
        content_type: ContentType = ContentType.JSON,
        data=None,
        raise_for_status: bool = True,
        additional_headers: dict = None,
        generate_token: bool = True,
    ):
        """Invoke different method depending on the input."""
        # just to avoid the duplicate code for PUT and POSt
        current_app.logger.debug(f"<_invoke-{rest_method}")

        if not token and generate_token:
            token = _get_token()

        headers = RestService._generate_headers(content_type, additional_headers, token, auth_header_type)
        if content_type == ContentType.JSON:
            data = json.dumps(data)

        safe_headers = headers.copy()
        safe_headers.pop("Authorization", None)
        safe_headers.pop("X-Serverless-Authorization", None)
        current_app.logger.debug(f"Endpoint : {endpoint}")
        current_app.logger.debug(f"headers : {safe_headers}")
        response = None
        try:
            invoke_rest_method = getattr(requests, rest_method)
            response = invoke_rest_method(
                endpoint, data=data, headers=headers, timeout=current_app.config.get("CONNECT_TIMEOUT", 60)
            )
            if raise_for_status:
                response.raise_for_status()
        except (ReqConnectionError, ConnectTimeout) as exc:
            current_app.logger.error("---Error on POST---")
            current_app.logger.error(exc)
            raise ServiceUnavailableException(exc) from exc
        except HTTPError as exc:
            current_app.logger.error(
                f"HTTPError on POST {endpoint} with status code {exc.response.status_code if exc.response else ''}"
            )
            if response and response.status_code >= 500:
                raise ServiceUnavailableException(exc) from exc
            raise exc
        finally:
            RestService.__log_response(response)

        current_app.logger.debug(">post")
        return response

    @staticmethod
    def __log_response(response):
        if response is not None:
            current_app.logger.info(f"Response Headers {response.headers}")
            if (
                response.headers
                and isinstance(response.headers, Iterable)
                and "Content-Type" in response.headers
                and response.headers["Content-Type"] == ContentType.JSON.value
            ):
                current_app.logger.info(f"response : {response.text if response else ''}")

    @staticmethod
    def post(  # pylint: disable=too-many-positional-arguments,too-many-arguments
        endpoint,
        token=None,
        auth_header_type: AuthHeaderType = AuthHeaderType.BEARER,
        content_type: ContentType = ContentType.JSON,
        data=None,
        raise_for_status: bool = True,
        additional_headers: dict = None,
        generate_token: bool = True,
    ):
        """POST service."""
        current_app.logger.debug("<post")
        return RestService._invoke(
            "post",
            endpoint,
            token,
            auth_header_type,
            content_type,
            data,
            raise_for_status,
            additional_headers,
            generate_token,
        )

    @staticmethod
    def put(  # pylint: disable=too-many-positional-arguments,too-many-arguments
        endpoint,
        token=None,
        auth_header_type: AuthHeaderType = AuthHeaderType.BEARER,
        content_type: ContentType = ContentType.JSON,
        data=None,
        raise_for_status: bool = True,
        additional_headers: dict = None,
        generate_token: bool = True,
    ):
        """PUT service."""
        current_app.logger.debug("<put")
        return RestService._invoke(
            "put",
            endpoint,
            token,
            auth_header_type,
            content_type,
            data,
            raise_for_status,
            additional_headers,
            generate_token,
        )

    @staticmethod
    def patch(  # pylint: disable=too-many-positional-arguments,too-many-arguments
        endpoint,
        token=None,
        auth_header_type: AuthHeaderType = AuthHeaderType.BEARER,
        content_type: ContentType = ContentType.JSON,
        data=None,
        raise_for_status: bool = True,
        additional_headers: dict = None,
        generate_token=True,
    ):
        """Patch service."""
        current_app.logger.debug("<patch")
        return RestService._invoke(
            "patch",
            endpoint,
            token,
            auth_header_type,
            content_type,
            data,
            raise_for_status,
            additional_headers,
            generate_token,
        )

    @staticmethod
    def delete(  # pylint: disable=too-many-positional-arguments,too-many-arguments
        endpoint,
        token=None,
        auth_header_type: AuthHeaderType = AuthHeaderType.BEARER,
        content_type: ContentType = ContentType.JSON,
        data=None,
        raise_for_status: bool = True,
        additional_headers: dict = None,
        generate_token=True,
    ):
        """Patch service."""
        current_app.logger.debug("<delete")
        current_app.logger.debug("<delete")
        return RestService._invoke(
            "delete",
            endpoint,
            token,
            auth_header_type,
            content_type,
            data,
            raise_for_status,
            additional_headers,
            generate_token,
        )

    @staticmethod
    def get(  # pylint: disable=too-many-positional-arguments,too-many-arguments
        endpoint,
        token=None,
        auth_header_type: AuthHeaderType = AuthHeaderType.BEARER,
        content_type: ContentType = ContentType.JSON,
        retry_on_failure: bool = False,
        additional_headers: dict = None,
        skip_404_logging: bool = False,
        skip_response_logging: bool = False,
    ):
        """GET service.

        Set skip_response_logging when the response carries sensitive data (ex. a passcode)
        that must never be written to the logs.
        """
        current_app.logger.debug("<GET")

        headers = RestService._generate_headers(content_type, additional_headers, token, auth_header_type)

        safe_headers = headers.copy()
        safe_headers.pop("Authorization", None)
        safe_headers.pop("X-Serverless-Authorization", None)
        current_app.logger.debug(f"Endpoint : {endpoint}")
        current_app.logger.debug(f"headers : {safe_headers}")
        session = requests.Session()
        if retry_on_failure:
            session.mount(endpoint, RETRY_ADAPTER)
        response = None
        try:
            response = session.get(endpoint, headers=headers, timeout=current_app.config.get("CONNECT_TIMEOUT", 60))
            response.raise_for_status()
        except (ReqConnectionError, ConnectTimeout) as exc:
            current_app.logger.error("---Error on GET---")
            current_app.logger.error(exc)
            raise ServiceUnavailableException(exc) from exc
        except HTTPError as exc:
            if exc.response and exc.response.status_code == 404 and skip_404_logging is False:
                current_app.logger.error(
                    f"HTTPError on GET {endpoint} with status code {exc.response.status_code if exc.response else ''}"
                )
            if response and response.status_code >= 500:
                raise ServiceUnavailableException(exc) from exc
            raise exc
        finally:
            current_app.logger.debug(response.headers if response else "Empty Response Headers")
            if skip_response_logging:
                current_app.logger.info(f"response status : {response.status_code if response else ''}")
            else:
                current_app.logger.info(f"response : {response.text if response else ''}")

        current_app.logger.debug(">GET")
        return response

    @staticmethod
    @cache.cached(query_string=True)
    def get_service_account_token(
        config_id="KEYCLOAK_SERVICE_ACCOUNT_ID",
        config_secret="KEYCLOAK_SERVICE_ACCOUNT_SECRET",  # noqa: S107
    ) -> str:
        """Generate a service account token."""
        kc_service_id = current_app.config.get(config_id)
        kc_secret = current_app.config.get(config_secret)

        issuer_url = current_app.config.get("JWT_OIDC_ISSUER")
        token_url = issuer_url + "/protocol/openid-connect/token"
        auth_response = requests.post(
            token_url,
            auth=(kc_service_id, kc_secret),
            headers={"Content-Type": ContentType.FORM_URL_ENCODED.value},
            data="grant_type=client_credentials",
            timeout=current_app.config.get("CONNECT_TIMEOUT", 60),
        )
        auth_response.raise_for_status()
        return auth_response.json().get("access_token")

    @staticmethod
    def get_id_token_header(url: str) -> dict:
        """Return a cloud run id token header for calling url, empty if it can't be fetched."""
        parsed = urlparse(url or "")
        if parsed.scheme != "https":
            return {}
        try:
            # cloud run IAM token from the metadata server, sent next to the keycloak token in Authorization
            resp = requests.get(
                METADATA_IDENTITY_URL,
                params={"audience": f"{parsed.scheme}://{parsed.netloc}"},
                headers={"Metadata-Flavor": "Google"},
                timeout=5,
            )
            resp.raise_for_status()
            return {"X-Serverless-Authorization": f"Bearer {resp.text}"}
        except Exception as err:  # noqa: BLE001 # pylint: disable=broad-except
            current_app.logger.warning(f"Cloud run id token fetch failed: {err}")
            return {}

    @staticmethod
    def _generate_headers(content_type, additional_headers, token, auth_header_type):
        """Generate headers."""
        return {
            "Content-Type": content_type.value,
            **(additional_headers if additional_headers else {}),
            **({"Authorization": auth_header_type.value.format(token)} if token else {}),
        }

    @staticmethod
    async def call_posts_in_parallel(call_info: dict, token: str, org_id):
        """Call the services in parallel and return the responses."""
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
        responses = []
        # call all urls in parallel
        async with aiohttp.ClientSession() as session:
            fetch_tasks = [
                asyncio.create_task(
                    session.post(data["url"], json=data["payload"], headers={**headers, **data.get("headers", {})})
                )
                for data in call_info
            ]
            tasks = await asyncio.gather(*fetch_tasks, return_exceptions=True)

            for task in tasks:
                if isinstance(task, ClientConnectorError):
                    # if no response from task we will go in here (i.e. namex-api is down)
                    error_msg = f"Error for ({str(org_id)}) in _call_urls_in_parallel: no response from {task.os_error}"
                    current_app.logger.error(error_msg)
                    raise ServiceUnavailableException(f"No response from {task.os_error}")
                if task.status != HTTPStatus.OK:
                    error_msg = f"Error for ({str(org_id)}) in _call_urls_in_parallel: error response from {task.url}"
                    current_app.logger.error(error_msg)
                    raise ServiceUnavailableException(f"Error response from {task.url}")
                task_json = await task.json()
                responses.append(task_json)
        return responses


def _get_token() -> str:
    token: str = request.headers["Authorization"] if request and "Authorization" in request.headers else None
    return token.replace("Bearer ", "") if token else None
