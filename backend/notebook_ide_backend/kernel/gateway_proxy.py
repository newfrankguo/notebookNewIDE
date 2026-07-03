"""
Kernel Gateway proxy for Notebook IDE Backend.

Proxies requests to the Jupyter Kernel Gateway, which manages
remote kernel containers. Handles WebSocket proxying and
kernel listing.
"""

import logging
from typing import Any, Dict, List, Optional

import requests

from ..config import get_config

logger = logging.getLogger(__name__)


class KernelGatewayProxy:
    """
    Proxy to the Jupyter Kernel Gateway.

    The Kernel Gateway manages kernel lifecycle and provides
    REST + WebSocket APIs for kernel communication.
    """

    def __init__(self):
        self._config = get_config()
        self._base_url = self._config.kernel_gateway_url.rstrip("/")
        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})

    @property
    def base_url(self) -> str:
        """Get the base URL of the kernel gateway."""
        return self._base_url

    def is_available(self) -> bool:
        """Check if the kernel gateway is reachable."""
        try:
            resp = self._session.get(f"{self._base_url}/api", timeout=5)
            return resp.status_code == 200
        except Exception as e:
            logger.warning(f"Kernel gateway not available: {e}")
            return False

    def list_kernels(self) -> List[Dict[str, Any]]:
        """
        List all active kernels from the gateway.

        Returns a list of kernel info dicts.
        """
        try:
            resp = self._session.get(f"{self._base_url}/api/kernels", timeout=10)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"Failed to list kernels from gateway: {e}")
            return []

    def get_kernel(self, kernel_id: str) -> Optional[Dict[str, Any]]:
        """
        Get information about a specific kernel.

        Returns None if not found.
        """
        try:
            resp = self._session.get(
                f"{self._base_url}/api/kernels/{kernel_id}",
                timeout=10,
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"Failed to get kernel '{kernel_id}': {e}")
            return None

    def start_kernel(
        self,
        kernel_name: str = "python3",
        env: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Start a new kernel on the gateway.

        Returns kernel info dict or None on failure.
        """
        try:
            payload: Dict[str, Any] = {"name": kernel_name}
            if env:
                payload["env"] = env

            resp = self._session.post(
                f"{self._base_url}/api/kernels",
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"Failed to start kernel on gateway: {e}")
            return None

    def restart_kernel(self, kernel_id: str) -> bool:
        """Restart a kernel. Returns True on success."""
        try:
            resp = self._session.post(
                f"{self._base_url}/api/kernels/{kernel_id}/restart",
                timeout=30,
            )
            return resp.status_code == 200
        except Exception as e:
            logger.error(f"Failed to restart kernel '{kernel_id}': {e}")
            return False

    def interrupt_kernel(self, kernel_id: str) -> bool:
        """Interrupt a kernel. Returns True on success."""
        try:
            resp = self._session.post(
                f"{self._base_url}/api/kernels/{kernel_id}/interrupt",
                timeout=10,
            )
            return resp.status_code == 200
        except Exception as e:
            logger.error(f"Failed to interrupt kernel '{kernel_id}': {e}")
            return False

    def delete_kernel(self, kernel_id: str) -> bool:
        """Delete a kernel from the gateway. Returns True on success."""
        try:
            resp = self._session.delete(
                f"{self._base_url}/api/kernels/{kernel_id}",
                timeout=15,
            )
            return resp.status_code == 204 or resp.status_code == 200
        except Exception as e:
            logger.error(f"Failed to delete kernel '{kernel_id}': {e}")
            return False

    def get_kernel_channels_url(self, kernel_id: str) -> str:
        """
        Get the WebSocket URL for kernel communication channels.

        The frontend connects to this URL to establish a WebSocket
        connection for executing code and receiving output.
        """
        ws_url = self._base_url.replace("http://", "ws://").replace("https://", "wss://")
        return f"{ws_url}/api/kernels/{kernel_id}/channels"

    def list_kernel_specs(self) -> List[Dict[str, Any]]:
        """
        List available kernel specifications from the gateway.

        Returns a list of kernel spec dicts (name, display_name, etc.).
        """
        try:
            resp = self._session.get(f"{self._base_url}/api/kernelspecs", timeout=10)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict) and "kernelspecs" in data:
                return list(data["kernelspecs"].values())
            return data if isinstance(data, list) else []
        except Exception as e:
            logger.error(f"Failed to list kernel specs: {e}")
            return []

    def get_connection_info(self, kernel_id: str) -> Optional[Dict[str, Any]]:
        """
        Get connection info for a kernel (ports, transport, etc.).

        Returns None if not available.
        """
        try:
            resp = self._session.get(
                f"{self._base_url}/api/kernels/{kernel_id}",
                timeout=10,
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.warning(f"Failed to get connection info for '{kernel_id}': {e}")
            return None
