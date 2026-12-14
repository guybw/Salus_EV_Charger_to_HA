"""Tests for the API client and shadow helpers, with Cognito and boto3 mocked."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from custom_components.salus_ev_charger import api
from custom_components.salus_ev_charger.api import (
    SalusApiClient,
    SalusApiError,
    SalusAuthExpired,
    extract_reported_properties,
)
from custom_components.salus_ev_charger.shadow_helpers import connector, flat, meter

from .conftest import EMAIL, PROPERTIES, THING_NAME, make_shadow, make_shadow_payload

IDENTITY_ID = "eu-central-1:00000000-0000-0000-0000-000000000000"


class NotAuthorized(Exception):
    """Looks like a botocore ClientError for NotAuthorizedException."""

    response = {"Error": {"Code": "NotAuthorizedException"}}


# --- pure helpers ---------------------------------------------------------


def test_extract_reported_properties() -> None:
    assert extract_reported_properties(make_shadow()) == PROPERTIES


@pytest.mark.parametrize(
    "shadow", [{}, {"state": {}}, {"state": {"reported": {}}}, {"state": None}]
)
def test_extract_reported_properties_malformed(shadow) -> None:
    assert extract_reported_properties(shadow) == {}


def test_shadow_helpers() -> None:
    assert flat(PROPERTIES, "ep0:sCharger:SoftwareVersion") == "2.2.4"
    assert connector(PROPERTIES, "ep0:sCharger:ChargingStatus") == "Charging"
    # A flat value passes straight through connector().
    assert connector(PROPERTIES, "ep0:sCharger:StaticLoadManagement") == 16
    assert meter(PROPERTIES, "Power") == 7200
    assert meter(PROPERTIES, "Voltage") is None
    assert meter({}, "Power") is None
    assert meter({"ep0:sCharger:MeterValues": "bad"}, "Power") is None


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (NotAuthorized("denied"), True),
        (Exception("An error occurred (NotAuthorizedException)"), True),
        (Exception("Refresh Token has expired"), True),
        (Exception("Connection reset"), False),
    ],
)
def test_is_auth_expired(exc, expected) -> None:
    assert api._is_auth_expired(exc) is expected


# --- client with AWS mocked -----------------------------------------------


@pytest.fixture
def cognito_cls():
    with patch.object(api, "Cognito") as cls:
        cls.return_value.refresh_token = "rotated-token"
        cls.return_value.id_token = "id-token"
        yield cls


@pytest.fixture
def aws():
    """boto3.client(...) mocked per service name."""
    identity = MagicMock()
    identity.get_id.return_value = {"IdentityId": IDENTITY_ID}
    identity.get_credentials_for_identity.return_value = {
        "Credentials": {
            "AccessKeyId": "AKIA",
            "SecretKey": "secret",
            "SessionToken": "session",
            "Expiration": datetime.now(timezone.utc) + timedelta(hours=1),
        }
    }
    dynamodb = MagicMock()
    dynamodb.query.return_value = {
        "Items": [{"Own": {"S": json.dumps({"list": [THING_NAME]})}}]
    }
    iot = MagicMock()
    iot.get_thing_shadow.side_effect = lambda **_: make_shadow_payload()
    clients = {"cognito-identity": identity, "dynamodb": dynamodb, "iot-data": iot}
    with patch.object(api.boto3, "client", side_effect=lambda name, **_: clients[name]):
        yield clients


def test_login_success(cognito_cls) -> None:
    client = SalusApiClient(username=EMAIL)
    client.login("pw")
    cognito_cls.return_value.authenticate.assert_called_once_with(password="pw")
    assert client.refresh_token == "rotated-token"


def test_login_failure(cognito_cls) -> None:
    cognito_cls.return_value.authenticate.side_effect = Exception("bad password")
    with pytest.raises(SalusApiError, match="Login failed"):
        SalusApiClient(username=EMAIL).login("pw")


def test_no_refresh_token() -> None:
    with pytest.raises(SalusApiError, match="No refresh token"):
        SalusApiClient(username=EMAIL).get_shadow()


def test_get_thing_name_from_dynamodb(cognito_cls, aws) -> None:
    client = SalusApiClient(username=EMAIL, refresh_token="t")
    assert client.get_thing_name() == THING_NAME
    query = aws["dynamodb"].query.call_args.kwargs
    assert query["ExpressionAttributeValues"] == {":v": {"S": IDENTITY_ID}}
    # The refresh token pycognito hands back is kept for persisting.
    assert client.refresh_token == "rotated-token"


@pytest.mark.parametrize(
    "items", [[], [{"Own": {"S": json.dumps({"list": []})}}]]
)
def test_get_thing_name_no_devices(cognito_cls, aws, items) -> None:
    aws["dynamodb"].query.return_value = {"Items": items}
    with pytest.raises(SalusApiError):
        SalusApiClient(username=EMAIL, refresh_token="t").get_thing_name()


def test_get_shadow(cognito_cls, aws) -> None:
    client = SalusApiClient(username=EMAIL, refresh_token="t", thing_name=THING_NAME)
    assert client.get_shadow() == make_shadow()
    aws["iot-data"].get_thing_shadow.assert_called_once_with(thingName=THING_NAME)
    # A known thing name skips the DynamoDB lookup.
    aws["dynamodb"].query.assert_not_called()


def test_aws_credentials_are_cached(cognito_cls, aws) -> None:
    client = SalusApiClient(username=EMAIL, refresh_token="t", thing_name=THING_NAME)
    client.get_shadow()
    client.get_shadow()
    assert aws["cognito-identity"].get_credentials_for_identity.call_count == 1


def test_update_shadow_payload(cognito_cls, aws) -> None:
    client = SalusApiClient(username=EMAIL, refresh_token="t", thing_name=THING_NAME)
    client.update_shadow({"ep0:sCharger:SetStaticLoadManagement": 10})
    call = aws["iot-data"].update_thing_shadow.call_args.kwargs
    assert call["thingName"] == THING_NAME
    assert json.loads(call["payload"]) == {
        "state": {
            "desired": {
                "000000000003": {
                    "properties": {"ep0:sCharger:SetStaticLoadManagement": 10}
                }
            }
        }
    }


def test_shadow_fetch_error(cognito_cls, aws) -> None:
    aws["iot-data"].get_thing_shadow.side_effect = Exception("timeout")
    client = SalusApiClient(username=EMAIL, refresh_token="t", thing_name=THING_NAME)
    with pytest.raises(SalusApiError, match="Shadow fetch failed") as err:
        client.get_shadow()
    assert not isinstance(err.value, SalusAuthExpired)


def test_revoked_refresh_token_raises_auth_expired(cognito_cls, aws) -> None:
    cognito_cls.return_value.renew_access_token.side_effect = NotAuthorized("revoked")
    client = SalusApiClient(username=EMAIL, refresh_token="t", thing_name=THING_NAME)
    with pytest.raises(SalusAuthExpired):
        client.get_shadow()


def test_network_error_on_token_fetch_is_not_auth_expired(cognito_cls, aws) -> None:
    cognito_cls.return_value.renew_access_token.side_effect = Exception("DNS failure")
    client = SalusApiClient(username=EMAIL, refresh_token="t", thing_name=THING_NAME)
    with pytest.raises(SalusApiError) as err:
        client.get_shadow()
    assert not isinstance(err.value, SalusAuthExpired)


def test_expired_token_on_later_refresh(cognito_cls, aws) -> None:
    client = SalusApiClient(username=EMAIL, refresh_token="t", thing_name=THING_NAME)
    client.get_shadow()
    # Force the cached AWS credentials to expire so Cognito is checked again.
    client._aws_creds_expiry = 0
    cognito_cls.return_value.check_token.side_effect = NotAuthorized("revoked")
    with pytest.raises(SalusAuthExpired):
        client.get_shadow()
