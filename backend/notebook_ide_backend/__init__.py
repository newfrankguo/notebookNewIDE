"""
Notebook IDE Backend - Cloud Multi-User JupyterLab with K8s Lazy Kernel Creation.

A jupyter-server extension that provides:
  - Resource specification CRUD
  - K8s Pod scheduling with lazy creation
  - Kernel gateway proxy and remote kernel registration
  - User resource quota validation
  - Pod lifecycle management (idle auto-recycle, manual release)
"""

__version__ = "0.1.0"
__author__ = "Notebook IDE Team"
__email__ = ""
__license__ = "MIT"

# Extension metadata
EXTENSION_NAME = "notebook_ide_backend"
EXTENSION_VERSION = __version__

# API prefix for all lazy-k8s endpoints
API_PREFIX = "lazy-k8s"


def _jupyter_server_extension_points():
    """Return the extension entry points for jupyter-server."""
    return [{"module": "notebook_ide_backend.server_extension"}]


def _jupyter_server_extension_paths():
    """Return the extension paths for backward compatibility."""
    return [{"module": "notebook_ide_backend.server_extension"}]
