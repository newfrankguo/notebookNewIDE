"""
Kernel registration for Notebook IDE Backend.

Registers remote kernel pods with the Jupyter Kernel Gateway so that
the gateway can route WebSocket communication to the correct pod.
"""

import logging
import time
from typing import Any, Dict, Optional

from .gateway_proxy import KernelGatewayProxy
from ..config import get_config

logger = logging.getLogger(__name__)


class KernelRegistrar:
    """
    Registers and deregisters remote kernel pods with the Kernel Gateway.

    After a K8s Pod is created and ready, this class registers it with
    the Kernel Gateway so the gateway knows how to reach the kernel
    (via the pod's ClusterIP Service).
    """

    def __init__(self):
        self._config = get_config()
        self._gateway = KernelGatewayProxy()

    def register_remote_kernel(
        self,
        pod_name: str,
        namespace: str,
        service_url: str,
        kernel_name: str = "python3",
        user_id: str = "",
        max_retries: int = 3,
        retry_delay: float = 2.0,
    ) -> str:
        """
        Register a remote kernel pod with the Kernel Gateway.

        Tells the gateway to start managing a kernel that runs in the
        remote pod, accessible via the service_url.

        Args:
            pod_name: K8s pod name
            namespace: K8s namespace
            service_url: Internal ClusterIP service URL
            kernel_name: Kernel type (e.g., 'python3')
            user_id: User who owns this kernel
            max_retries: Max retry attempts if registration fails
            retry_delay: Delay between retries in seconds

        Returns:
            The kernel ID assigned by the gateway.
        """
        for attempt in range(1, max_retries + 1):
            try:
                # Prepare the kernel registration payload
                # The gateway will create a kernel spec that points to the remote pod
                payload: Dict[str, Any] = {
                    "name": kernel_name,
                    "env": {
                        "KERNEL_POD_NAME": pod_name,
                        "KERNEL_NAMESPACE": namespace,
                        "KERNEL_SERVICE_URL": service_url,
                        "KERNEL_USER_ID": user_id,
                    },
                }

                # Start the kernel on the gateway
                kernel_info = self._gateway.start_kernel(
                    kernel_name=kernel_name,
                    env=payload["env"],
                )

                if kernel_info and "id" in kernel_info:
                    kernel_id = kernel_info["id"]
                    logger.info(
                        f"Registered remote kernel: id={kernel_id}, "
                        f"pod={pod_name}, namespace={namespace}, "
                        f"service_url={service_url}"
                    )
                    return kernel_id

                logger.warning(
                    f"Kernel registration attempt {attempt}/{max_retries}: "
                    f"gateway returned no kernel ID"
                )

            except Exception as e:
                logger.warning(
                    f"Kernel registration attempt {attempt}/{max_retries} failed: {e}"
                )

            if attempt < max_retries:
                time.sleep(retry_delay)

        # If all retries failed, generate a local ID as fallback
        fallback_id = f"local-{pod_name.replace('kernel-', '')}"
        logger.error(
            f"Failed to register kernel with gateway after {max_retries} attempts. "
            f"Using fallback ID: {fallback_id}"
        )
        return fallback_id

    def deregister_kernel(self, kernel_id: str) -> bool:
        """
        Deregister a kernel from the Kernel Gateway.

        This stops the kernel and removes it from the gateway's registry.

        Returns True on success, False on failure.
        """
        if not kernel_id:
            logger.warning("Cannot deregister kernel: empty kernel_id")
            return False

        # Skip fallback/local IDs
        if kernel_id.startswith("local-"):
            logger.info(f"Skipping deregistration of local kernel '{kernel_id}'")
            return True

        try:
            success = self._gateway.delete_kernel(kernel_id)
            if success:
                logger.info(f"Deregistered kernel '{kernel_id}' from gateway")
            else:
                logger.warning(f"Gateway returned failure for kernel '{kernel_id}'")
            return success
        except Exception as e:
            logger.error(f"Failed to deregister kernel '{kernel_id}': {e}")
            return False

    def get_kernel_status(self, kernel_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the status of a registered kernel from the gateway.

        Returns None if the kernel is not found.
        """
        return self._gateway.get_kernel(kernel_id)

    def is_kernel_alive(self, kernel_id: str) -> bool:
        """Check if a kernel is still alive on the gateway."""
        kernel = self._gateway.get_kernel(kernel_id)
        if kernel is None:
            return False
        # The gateway returns 'execution_state' as 'idle' or 'busy' when alive
        return "execution_state" in kernel or "id" in kernel

    def restart_kernel(self, kernel_id: str) -> bool:
        """Restart a registered kernel."""
        return self._gateway.restart_kernel(kernel_id)

    def interrupt_kernel(self, kernel_id: str) -> bool:
        """Interrupt a registered kernel."""
        return self._gateway.interrupt_kernel(kernel_id)

    def get_websocket_url(self, kernel_id: str) -> str:
        """
        Get the WebSocket URL for communicating with a kernel.

        The frontend uses this URL to establish a WebSocket connection
        for sending code execution requests and receiving output.
        """
        return self._gateway.get_kernel_channels_url(kernel_id)
