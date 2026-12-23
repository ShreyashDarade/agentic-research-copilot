"""Read the active alerts from Alertmanager."""

from dataclasses import dataclass

import httpx

from app.core.config import Settings


@dataclass(frozen=True)
class ActiveAlert:
    summary: str
    description: str
    severity: str


async def list_active_alerts(settings: Settings) -> list[ActiveAlert] | None:
    """Return None when Alertmanager is not set up or cannot be reached."""
    if settings.alertmanager_url is None:
        return None
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.get(
                f"{settings.alertmanager_url}/api/v2/alerts", params={"active": "true"}
            )
            response.raise_for_status()
            alerts = response.json()
    except httpx.HTTPError:
        return None
    return [
        ActiveAlert(
            summary=alert["annotations"].get("summary", alert["labels"]["alertname"]),
            description=alert["annotations"].get("description", ""),
            severity=alert["labels"].get("severity", "warning"),
        )
        for alert in alerts
    ]
