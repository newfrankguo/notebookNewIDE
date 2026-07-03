"""
API route definitions for Notebook IDE Backend.

All routes are prefixed with /api/lazy-k8s/ and registered
via the jupyter-server web application.
"""

import logging
from typing import List, Tuple, Type

from jupyter_server.utils import url_path_join

logger = logging.getLogger(__name__)

# Route prefix
API_PREFIX = "api/lazy-k8s"


def setup_routes(base_url: str) -> List[Tuple[str, Type]]:
    """
    Build the list of (url_pattern, handler_class) tuples for all
    Notebook IDE API routes.

    Args:
        base_url: The jupyter-server base URL to prepend to all routes.

    Returns:
        List of (pattern, handler_class) tuples ready for web_app.add_handlers().
    """
    # Import here to avoid circular imports
    from .handlers import (
        ResourceSpecListHandler,
        ResourceSpecDetailHandler,
        AllocateHandler,
        ReleaseHandler,
        StatusHandler,
        KernelListHandler,
        KeepAliveHandler,
        QuotaHandler,
        HealthHandler,
    )

    routes: List[Tuple[str, Type]] = [
        # Resource spec CRUD
        (f"{API_PREFIX}/resource-specs", ResourceSpecListHandler),
        (f"{API_PREFIX}/resource-specs/(.*)", ResourceSpecDetailHandler),

        # Kernel allocation & lifecycle
        (f"{API_PREFIX}/allocate", AllocateHandler),
        (f"{API_PREFIX}/release/(.*)", ReleaseHandler),
        (f"{API_PREFIX}/status/(.*)", StatusHandler),
        (f"{API_PREFIX}/kernels", KernelListHandler),
        (f"{API_PREFIX}/keepalive/(.*)", KeepAliveHandler),

        # Quota & health
        (f"{API_PREFIX}/quota", QuotaHandler),
        (f"{API_PREFIX}/health", HealthHandler),
    ]

    # Prepend base_url to each route pattern
    full_routes = [
        (url_path_join(base_url, pattern), handler_class)
        for pattern, handler_class in routes
    ]

    for pattern, handler_class in full_routes:
        logger.debug(f"Registered route: {pattern} -> {handler_class.__name__}")

    return full_routes
