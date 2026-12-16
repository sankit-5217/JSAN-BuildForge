"""Webhook Celery tasks."""
import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict
from uuid import UUID

import httpx
from celery import shared_task

from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.models import (
    Webhook,
    WebhookDelivery,
    WebhookEvent,
)
from app.services.openbao import openbao_service


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_kwargs={"max_retries": 3},
)
def deliver_webhook_task(
    self,
    webhook_id: str,
    event: str,
    payload: Dict[str, Any],
    retry_count: int = 0,
    is_test: bool = False,
):
    """Deliver webhook to endpoint."""
    return asyncio.run(_deliver_webhook(webhook_id, event, payload, retry_count, is_test))


async def _deliver_webhook(
    webhook_id: str,
    event: str,
    payload: Dict[str, Any],
    retry_count: int,
    is_test: bool,
):
    """Async webhook delivery."""
    async with AsyncSessionLocal() as db:
        webhook = await db.get(Webhook, UUID(webhook_id))
        if not webhook:
            return {"status": "failed", "error": "Webhook not found"}

        if not webhook.is_active and not is_test:
            return {"status": "skipped", "reason": "Webhook inactive"}

        # Create delivery record
        delivery = WebhookDelivery(
            webhook_id=webhook.id,
            event=event,
            payload=payload,
            attempt=retry_count + 1,
        )
        db.add(delivery)
        await db.commit()
        await db.refresh(delivery)

        # Prepare headers
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "JSAN-BuildForge-Webhook/1.0",
            "X-Webhook-Event": event,
            "X-Webhook-Delivery": str(delivery.id),
            "X-Webhook-Timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if webhook.headers:
            headers.update(webhook.headers)

        # Add signature if secret configured
        if webhook.secret:
            import hmac
            import hashlib
            body = json.dumps(payload).encode()
            signature = hmac.new(
                webhook.secret.encode(),
                body,
                hashlib.sha256,
            ).hexdigest()
            headers["X-Webhook-Signature"] = f"sha256={signature}"

        # Deliver
        start_time = datetime.now(timezone.utc)
        success = False
        response_status = None
        response_body = None
        error = None

        try:
            async with httpx.AsyncClient(timeout=webhook.timeout_seconds) as client:
                response = await client.post(
                    webhook.url,
                    json=payload,
                    headers=headers,
                )
                response_status = response.status_code
                response_body = response.text[:1000]  # Limit size
                success = 200 <= response_status < 300

        except httpx.TimeoutException:
            error = "Timeout"
        except httpx.ConnectError:
            error = "Connection failed"
        except Exception as e:
            error = str(e)

        end_time = datetime.now(timezone.utc)
        duration_ms = int((end_time - start_time).total_seconds() * 1000)

        # Update delivery record
        delivery.success = success
        delivery.response_status = response_status
        delivery.response_body = response_body
        delivery.error = error
        delivery.duration_ms = duration_ms
        delivery.completed_at = end_time

        # Retry logic
        if not success and not is_test and retry_count < webhook.max_retries:
            # Schedule retry
            deliver_webhook_task.apply_async(
                args=[webhook_id, event, payload, retry_count + 1, is_test],
                countdown=2 ** retry_count * 10,  # Exponential backoff: 10s, 20s, 40s...
            )
        elif not success and not is_test:
            delivery.retry_exhausted = True

        await db.commit()

        return {
            "status": "delivered" if success else "failed",
            "delivery_id": str(delivery.id),
            "response_status": response_status,
            "error": error,
        }


@shared_task
def cleanup_webhook_deliveries(days: int = 30):
    """Clean up old webhook delivery records."""
    return asyncio.run(_cleanup_webhook_deliveries(days))


async def _cleanup_webhook_deliveries(days: int):
    """Async cleanup of webhook deliveries."""
    from sqlalchemy import delete
    from datetime import timedelta

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    async with async_session_factory() as db:
        result = await db.execute(
            delete(WebhookDelivery).where(WebhookDelivery.created_at < cutoff)
        )
        await db.commit()

    return {"deleted": result.rowcount}