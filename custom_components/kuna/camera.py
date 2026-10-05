"""
For more details about this platform, please refer to the documentation at
https://github.com/marthoc/kuna
"""
from datetime import timedelta
import logging

from homeassistant.components.camera import Camera
from homeassistant.util.dt import utcnow
from .const import (
    DOMAIN,
    ATTR_NOTIFICATIONS_ENABLED,
    ATTR_SERIAL_NUMBER,
    ATTR_VOLUME,
    CONF_STREAM_INTERVAL,
    MANUFACTURER,
)


_LOGGER = logging.getLogger(__name__)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    """Kuna only uses config flow for configuration."""
    pass


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up Kuna cameras from a config entry."""

    kuna = hass.data[DOMAIN]
    config = config_entry.data

    devices = []

    for camera in kuna.account.cameras.values():
        device = KunaCamera(kuna, camera, config)
        devices.append(device)
        _LOGGER.info("Added camera for Kuna camera: {}".format(device.name))

    async_add_entities(devices, True)


class KunaCamera(Camera):
    def __init__(self, kuna, camera, config):
        super().__init__()
        self._account = kuna
        self._camera = camera
        self._config = config
        self._original_id = self._camera.serial_number
        self._name = "{} Camera".format(self._camera.name)
        self._unique_id = "{}-Camera".format(self._camera.serial_number)
        self._last_image = None
        self._next_snapshot_at = None
        self._error_count = 0
        self._backoff_until = None

    @property
    def available(self):
        return self._camera.status

    @property
    def unique_id(self):
        """Return the unique ID of the camera."""
        return self._unique_id

    @property
    def name(self):
        """Return the name of the camera."""
        return self._name

    @property
    def brand(self):
        return "Kuna"

    @property
    def is_recording(self):
        """Return the state of the camera."""
        return self._camera.recording_active

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._camera.serial_number)},
            "name": self._camera.name,
            "manufacturer": MANUFACTURER,
            "model": "Camera",
            "sw_version": self._camera.build,
        }

    @property
    def device_state_attributes(self):
        attributes = {
            ATTR_SERIAL_NUMBER: self._camera.serial_number,
            ATTR_NOTIFICATIONS_ENABLED: self._camera.notifications_enabled,
            ATTR_VOLUME: self._camera.volume,
        }
        return attributes

    def update(self):
        """Fetch state data from the updated account camera dict."""
        self.is_streaming = True
        try:
            self._camera = self._account.account.cameras[self._original_id]
        except KeyError:
            _LOGGER.error(
                "Update failed for {}: camera no longer in Kuna account?".format(
                    self._original_id
                )
            )

    def update_callback(self):
        """Schedule a state update."""
        self.schedule_update_ha_state(True)

    async def async_added_to_hass(self):
        """Add callback after being added to hass."""
        self._account.add_update_listener(self.update_callback)

    def _ready_for_snapshot(self, now):
        return self._next_snapshot_at is None or now > self._next_snapshot_at

    def _in_backoff(self, now):
        """Check if we're in a backoff period due to API errors."""
        return self._backoff_until is not None and now < self._backoff_until

    async def _check_api_status(self):
        """Check if the Kuna API itself is healthy."""
        session = self._account._websession
        status_url = "https://server.kunasystems.com/api/v1/status/"

        try:
            async with session.get(status_url) as response:
                if response.status == 200:
                    data = await response.json()
                    detail = data.get("detail", "Unknown")
                    _LOGGER.info(f"Kuna API status check: {detail}")
                    return detail == "API is OK."
                else:
                    _LOGGER.warning(f"Kuna API status endpoint returned {response.status}")
                    return False
        except Exception as e:
            _LOGGER.error(f"Failed to check Kuna API status: {e}")
            return False

    async def _get_thumbnail_direct(self):
        """Fetch thumbnail directly with correct URL construction (fixes double-slash bug in pykuna)."""
        # Access the websession from KunaAccount and token from the camera object
        session = self._account._websession

        # Try to get token from camera object, if not available use the account
        try:
            token = self._camera.token
        except AttributeError:
            # Fallback: try to get from account
            try:
                token = self._account.account.token
            except AttributeError:
                # Last resort: use pykuna's method (which has the double-slash bug)
                _LOGGER.warning("Could not access token, falling back to pykuna method")
                _LOGGER.debug(f"Camera attributes: {dir(self._camera)}")
                _LOGGER.debug(f"Account attributes: {dir(self._account.account)}")
                return await self._camera.get_thumbnail()

        # Construct URL correctly - no double slash when no event ID
        url = f"https://server.kunasystems.com/api/v1/cameras/{self._camera.serial_number}/thumbnail/"
        params = {"live": "1"}
        headers = {"Authorization": f"Bearer {token}"}

        async with session.get(url, headers=headers, params=params) as response:
            if response.status == 200:
                return await response.read()
            else:
                error_text = await response.text()
                raise Exception(f"{response.status}: {error_text}")

    async def async_camera_image(self, width: int | None = None, height: int | None = None):
        """Get and return an image from the camera, only once every stream_interval seconds."""
        stream_interval = timedelta(seconds=self._config[CONF_STREAM_INTERVAL])
        now = utcnow()

        # If we're in backoff period, return cached image or None
        if self._in_backoff(now):
            _LOGGER.debug(f"In backoff period for {self.name}, returning cached image")
            return self._last_image

        if self._ready_for_snapshot(now):
            try:
                # Use our direct thumbnail fetch instead of pykuna's buggy method
                self._last_image = await self._get_thumbnail_direct()
                self._next_snapshot_at = now + stream_interval
                # Reset error count on success
                self._error_count = 0
                self._backoff_until = None
            except Exception as e:
                error_str = str(e)
                self._error_count += 1
                _LOGGER.error(f"Error fetching thumbnail for {self.name}: {error_str}")

                # Implement exponential backoff for 503 errors
                if "503" in error_str or "Service Unavailable" in error_str:
                    # Exponential backoff: 2^error_count seconds, max 300 seconds (5 minutes)
                    backoff_seconds = min(2 ** self._error_count, 300)
                    self._backoff_until = now + timedelta(seconds=backoff_seconds)
                    _LOGGER.warning(
                        f"API rate limited for {self.name}. Backing off for {backoff_seconds} seconds "
                        f"(error count: {self._error_count})"
                    )
                # For all errors, keep the stale image instead of clearing it
                # This ensures the dashboard shows the last successful image
        return self._last_image
