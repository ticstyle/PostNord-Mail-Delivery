"""DataUpdateCoordinator for PostNord Mail Delivery."""

import logging
from datetime import UTC, datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

SWEDISH_MONTHS = {
    "januari": "01",
    "februari": "02",
    "mars": "03",
    "april": "04",
    "maj": "05",
    "juni": "06",
    "juli": "07",
    "augusti": "08",
    "september": "09",
    "oktober": "10",
    "november": "11",
    "december": "12",
}


def _parse_swedish_date(date_text: str) -> str | None:
    """Convert a PostNord date such as '30 november, 2026' to ISO format."""
    date_parts = date_text.split()
    if len(date_parts) < 3:
        return None

    month_number = SWEDISH_MONTHS.get(date_parts[1].lower().rstrip(","))
    if month_number is None:
        return None

    try:
        parsed_date = datetime.strptime(
            f"{date_parts[2]}-{month_number}-{date_parts[0]}",
            "%Y-%m-%d",
        )
    except ValueError:
        return None
    return parsed_date.strftime("%Y-%m-%d")


class PostNordUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching PostNord data asynchronously."""

    def __init__(self, hass: HomeAssistant, postal_code: int) -> None:
        """Initialize."""
        self.postal_code = postal_code
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from PostNord API."""
        url = f"https://portal.postnord.com/api/sendoutarrival/closest?postalCode={self.postal_code}"
        session = async_get_clientsession(self.hass)

        try:
            async with session.get(url, timeout=10) as resp:
                resp.raise_for_status()
                data = await resp.json()
        except Exception as err:
            raise UpdateFailed(f"Error communicating with PostNord API: {err}") from err

        delivery_date_text = str(data.get("delivery") or "").strip()
        upcoming_date_text = str(data.get("upcoming") or "").strip()
        formatted_delivery_date = _parse_swedish_date(delivery_date_text)
        formatted_upcoming_date = _parse_swedish_date(upcoming_date_text)

        state_value: int | str
        if formatted_delivery_date is not None:
            try:
                delivery_date = datetime.strptime(
                    formatted_delivery_date, "%Y-%m-%d"
                ).replace(tzinfo=UTC)
                num_days = (delivery_date - datetime.now(UTC)).days + 1
                state_value = max(num_days, 0)
            except ValueError:
                state_value = delivery_date_text
        else:
            formatted_delivery_date = (
                delivery_date_text if delivery_date_text else "Ingen utdelning planerad"
            )
            state_value = formatted_delivery_date

        return {
            "state": state_value,
            "next_delivery": formatted_delivery_date,
            "upcoming_delivery": formatted_upcoming_date,
            "postal_city": data.get("city", "").capitalize(),
            "last_update": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"),
        }
