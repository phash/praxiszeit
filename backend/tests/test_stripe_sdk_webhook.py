"""Webhook-Prüfung gegen das ECHTE Stripe-SDK (nicht gemockt).

Die übrigen Billing-Tests ersetzen ``stripe_service`` bzw. das SDK; dieser Test
hält fest, dass ``verify_and_parse_event`` mit der installierten SDK-Hauptversion
eine korrekt signierte Nutzlast annimmt und eine falsch signierte mit 400
ablehnt (Absicherung für SDK-Hauptversionssprünge, Audit R1-A).
"""
import hashlib
import hmac
import json
import time

import pytest
from fastapi import HTTPException

from app.config import settings
from app.services import stripe_service

_SECRET = "whsec_" + "0123456789abcdef" * 2


def _header(payload: bytes, secret: str, ts: int | None = None) -> str:
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


@pytest.fixture
def stripe_configured(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_" + "x" * 24)
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", _SECRET)


def _payload() -> bytes:
    return json.dumps({
        "id": "evt_test_1",
        "object": "event",
        "type": "customer.subscription.updated",
        "data": {"object": {
            "id": "sub_1", "object": "subscription", "status": "active",
            "customer": "cus_1", "metadata": {"tenant_id": "t-1"},
            "items": {"object": "list", "data": [{"price": {"id": "price_1"}}]},
        }},
    }).encode()


def test_valid_signature_parses_event(stripe_configured):
    payload = _payload()
    event = stripe_service.verify_and_parse_event(payload, _header(payload, _SECRET))
    assert event["id"] == "evt_test_1"
    assert event["type"] == "customer.subscription.updated"
    obj = event["data"]["object"]
    assert stripe_service._g(obj, "status") == "active"
    items = stripe_service._g(stripe_service._g(obj, "items"), "data")
    assert stripe_service._g(stripe_service._g(items[0], "price"), "id") == "price_1"
    assert stripe_service._g(stripe_service._g(obj, "metadata"), "tenant_id") == "t-1"


def test_wrong_signature_is_rejected(stripe_configured):
    payload = _payload()
    with pytest.raises(HTTPException) as exc:
        stripe_service.verify_and_parse_event(payload, _header(payload, "whsec_other"))
    assert exc.value.status_code == 400
