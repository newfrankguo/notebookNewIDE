"""
Jupyter Server Extension entry point for Notebook IDE.

This module registers all REST API handlers and initializes
the K8s client, kernel gateway proxy, and idle monitor.
"""

import logging
import os
from typing import Any, Optional

from jupyter_server.serverapp import ServerApp
from jupyter_server.utils import url_path_join

from .config import get_config
from .routes import setup_routes
from .utils.idle_monitor import IdleMonitor, set_idle_monitor

logger = logging.getLogger(__name__)

# Module-level references for cleanup
_idle_monitor: Optional[IdleMonitor] = None


def _get_user_from_request(handler) -> str:
    """
    Extract user identity from request.
    In production, this integrates with OAuth2 / JupyterHub auth.
    Falls back to a default user for development.
    """
    # TODO: Integrate with OAuth2 / JupyterHub
    # For now, use a header or default to 'dev-user'
    user = handler.request.headers.get("X-Notebook-User", "")
    if not user:
        # Try to get from JupyterHub auth
        user = getattr(handler, "current_user", None)
        if user and isinstance(user, dict):
            user = user.get("name", "")
        else:
            user = "dev-user"
    return user


def load_jupyter_server_extension(server_app: ServerApp) -> None:
    """
    Load the Notebook IDE server extension.

    Called by jupyter-server when the extension is enabled.
    Registers all API routes and starts background services.
    """
    config = get_config()

    # Configure logging
    logging.basicConfig(level=getattr(logging, config.log_level.upper(), logging.INFO))
    logger.info("Loading Notebook IDE Backend extension v0.1.0...")
    logger.info(f"Kernel Gateway URL: {config.kernel_gateway_url}")
    logger.info(f"Namespace prefix: {config.namespace_prefix}")
    logger.info(f"Idle timeout: {config.idle_timeout_seconds}s")

    # Initialize the K8s client (lazy - will connect on first use)
    try:
        from .k8s.client import get_k8s_client

        k8s_client = get_k8s_client()
        k8s_client.init()
        logger.info("K8s client initialized successfully")
    except Exception as e:
        logger.warning(f"K8s client initialization deferred: {e}")
        logger.warning("K8s features will be unavailable until configured")

    # Register API routes
    base_url = server_app.web_app.settings["base_url"]
    handlers = setup_routes(base_url)

    # Register the handlers with the server
    server_app.web_app.add_handlers(".*$", handlers)

    # Log all registered routes
    for pattern, handler_class in handlers:
        logger.debug(f"  Route: {pattern} -> {handler_class.__name__}")

    # Start idle monitor (background thread for auto-recycling pods)
    global _idle_monitor
    if config.enable_idle_monitor:
        _idle_monitor = IdleMonitor(
            timeout_seconds=config.idle_timeout_seconds,
            check_interval=config.idle_check_interval_seconds,
        )
        set_idle_monitor(_idle_monitor)
        _idle_monitor.start()
        logger.info(
            f"Idle monitor started (timeout={config.idle_timeout_seconds}s, "
            f"interval={config.idle_check_interval_seconds}s)"
        )

    logger.info("Notebook IDE Backend extension loaded successfully")


def unload_jupyter_server_extension(server_app: ServerApp) -> None:
    """Unload the extension and clean up resources."""
    global _idle_monitor
    if _idle_monitor is not None:
        _idle_monitor.stop()
        _idle_monitor = None
        logger.info("Idle monitor stopped")

    # Clean up K8s client
    try:
        from .k8s.client import get_k8s_client

        k8s_client = get_k8s_client()
        k8s_client.close()
    except Exception:
        pass

    logger.info("Notebook IDE Backend extension unloaded")


# For jupyter-server entry point discovery
def _jupyter_server_extension_points():
    """Return the extension entry points for jupyter-server."""
    return [{"module": "notebook_ide_backend.server_extension"}]


def _jupyter_server_extension_paths():
    """Return the extension paths for backward compatibility."""
    return [{"module": "notebook_ide_backend.server_extension"}]
