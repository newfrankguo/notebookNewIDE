"""
Idle monitor for Notebook IDE Backend.

Runs a background thread that periodically checks for idle kernels.
If a kernel has been idle for longer than the configured timeout,
it is automatically recycled (Pod deleted, resources released).
"""

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class IdleMonitor:
    """
    Background thread that monitors kernel activity and auto-recycles idle pods.

    Tracks the last activity timestamp for each kernel. When a kernel
    has been idle for longer than the configured timeout, the monitor
    triggers cleanup of the pod and associated resources.
    """

    def __init__(
        self,
        timeout_seconds: int = 300,
        check_interval: int = 60,
    ):
        """
        Initialize the idle monitor.

        Args:
            timeout_seconds: How long a kernel can be idle before recycling (default: 300s / 5min)
            check_interval: How often to check for idle kernels (default: 60s)
        """
        self._timeout = timeout_seconds
        self._interval = check_interval
        self._last_activity: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._running = False

    def start(self) -> None:
        """Start the idle monitor background thread."""
        if self._running:
            logger.warning("Idle monitor is already running")
            return

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name="idle-monitor",
        )
        self._thread.start()
        self._running = True
        logger.info(
            f"Idle monitor started (timeout={self._timeout}s, interval={self._interval}s)"
        )

    def stop(self) -> None:
        """Stop the idle monitor background thread."""
        if not self._running:
            return

        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=10)
        self._running = False
        logger.info("Idle monitor stopped")

    def touch(self, kernel_id: str) -> None:
        """
        Update the last activity timestamp for a kernel.

        Called whenever the kernel executes code or receives a keep-alive ping.
        """
        with self._lock:
            self._last_activity[kernel_id] = time.time()

    def remove(self, kernel_id: str) -> None:
        """Remove a kernel from monitoring (e.g., when manually released)."""
        with self._lock:
            self._last_activity.pop(kernel_id, None)

    def get_idle_time(self, kernel_id: str) -> Optional[float]:
        """
        Get the idle time in seconds for a kernel.

        Returns None if the kernel is not being tracked.
        """
        with self._lock:
            last = self._last_activity.get(kernel_id)
            if last is None:
                return None
            return time.time() - last

    def get_all_idle_times(self) -> Dict[str, float]:
        """Get idle times for all tracked kernels."""
        with self._lock:
            now = time.time()
            return {kid: now - ts for kid, ts in self._last_activity.items()}

    def _run(self) -> None:
        """Main monitoring loop (runs in background thread)."""
        logger.debug("Idle monitor thread started")

        while not self._stop_event.is_set():
            try:
                self._check_idle_kernels()
            except Exception as e:
                logger.error(f"Error in idle monitor check: {e}", exc_info=True)

            # Wait for the check interval or until stopped
            self._stop_event.wait(timeout=self._interval)

        logger.debug("Idle monitor thread exiting")

    def _check_idle_kernels(self) -> None:
        """Check all tracked kernels for idle timeout."""
        with self._lock:
            now = time.time()
            idle_kernels = [
                kid
                for kid, last_time in self._last_activity.items()
                if now - last_time > self._timeout
            ]

        if not idle_kernels:
            return

        logger.info(
            f"Found {len(idle_kernels)} idle kernel(s) exceeding timeout "
            f"of {self._timeout}s"
        )

        for kernel_id in idle_kernels:
            idle_time = self.get_idle_time(kernel_id)
            if idle_time is not None:
                logger.info(
                    f"Auto-recycling idle kernel '{kernel_id}' "
                    f"(idle for {idle_time:.0f}s)"
                )
            self._recycle_kernel(kernel_id)

    def _recycle_kernel(self, kernel_id: str) -> None:
        """
        Recycle an idle kernel: delete pod, service, and deregister from gateway.

        This is called when a kernel has been idle for too long.
        """
        try:
            # Import here to avoid circular imports
            from ..handlers import _active_pods

            pod_info = _active_pods.get(kernel_id)
            if not pod_info:
                # Pod not in active list, just remove from monitoring
                self.remove(kernel_id)
                return

            logger.info(
                f"Recycling idle kernel: id={kernel_id}, pod={pod_info.pod_name}, "
                f"namespace={pod_info.namespace}, user={pod_info.user_id}"
            )

            # Deregister from kernel gateway
            try:
                from ..kernel.registration import KernelRegistrar

                registrar = KernelRegistrar()
                registrar.deregister_kernel(pod_info.kernel_id)
            except Exception as e:
                logger.warning(f"Failed to deregister kernel '{kernel_id}': {e}")

            # Delete Service
            try:
                from ..k8s.service_manager import ServiceManager

                svc_mgr = ServiceManager()
                svc_mgr.delete_service(pod_info.namespace, pod_info.pod_name)
            except Exception as e:
                logger.warning(f"Failed to delete service for kernel '{kernel_id}': {e}")

            # Delete Pod
            try:
                from ..k8s.pod_manager import PodManager

                pod_mgr = PodManager()
                pod_mgr.delete_pod(pod_info.namespace, pod_info.pod_name)
            except Exception as e:
                logger.error(f"Failed to delete pod for kernel '{kernel_id}': {e}")

            # Remove from active pods
            if kernel_id in _active_pods:
                del _active_pods[kernel_id]

            # Remove from monitoring
            self.remove(kernel_id)

            logger.info(f"Successfully recycled idle kernel '{kernel_id}'")

        except Exception as e:
            logger.error(f"Failed to recycle kernel '{kernel_id}': {e}", exc_info=True)


# Singleton instance
_idle_monitor: Optional[IdleMonitor] = None


def get_idle_monitor() -> Optional[IdleMonitor]:
    """Get the global idle monitor instance."""
    return _idle_monitor


def set_idle_monitor(monitor: IdleMonitor) -> None:
    """Set the global idle monitor instance (used by server_extension)."""
    global _idle_monitor
    _idle_monitor = monitor
