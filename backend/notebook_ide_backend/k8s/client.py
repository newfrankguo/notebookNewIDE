"""
Kubernetes client wrapper for Notebook IDE Backend.

Handles initialization of the K8s Python SDK client, supporting both
in-cluster (ServiceAccount) and out-of-cluster (kubeconfig) configurations.
"""

import base64
import logging
import os
import tempfile
from typing import Optional

logger = logging.getLogger(__name__)


class K8sClient:
    """
    Singleton wrapper around the Kubernetes Python SDK.

    Provides access to CoreV1Api and other K8s API clients.
    Automatically detects in-cluster vs out-of-cluster configuration.
    """

    def __init__(self):
        self._initialized = False
        self._available = False
        self._api_client = None
        self._core_v1 = None
        self._rbac_auth_v1 = None
        self._storage_v1 = None
        self._apps_v1 = None

    def init(self) -> None:
        """
        Initialize the K8s client.

        Tries in-cluster config first (when running in a Pod),
        falls back to kubeconfig file or base64-encoded config.
        """
        try:
            from kubernetes import client, config

            # Try in-cluster config first
            try:
                config.load_incluster_config()
                logger.info("K8s client initialized with in-cluster config")
                self._available = True
            except Exception:
                # Try kubeconfig file
                kube_config_file = os.environ.get("KUBE_CONFIG_FILE")
                kube_config_b64 = os.environ.get("KUBE_CONFIG_B64")

                if kube_config_b64:
                    # Decode base64-encoded kubeconfig
                    config_content = base64.b64decode(kube_config_b64).decode("utf-8")
                    with tempfile.NamedTemporaryFile(
                        mode="w", suffix=".yaml", delete=False
                    ) as f:
                        f.write(config_content)
                        kube_config_file = f.name
                    logger.info("K8s client using base64-decoded kubeconfig")

                if kube_config_file:
                    config.load_kube_config(config_file=kube_config_file)
                    logger.info(f"K8s client initialized with kubeconfig: {kube_config_file}")
                    self._available = True
                else:
                    # Try default kubeconfig location
                    try:
                        config.load_kube_config()
                        logger.info("K8s client initialized with default kubeconfig")
                        self._available = True
                    except Exception as e:
                        logger.warning(f"No K8s configuration found: {e}")
                        self._available = False

            if self._available:
                self._api_client = client.ApiClient()
                self._core_v1 = client.CoreV1Api(self._api_client)
                self._rbac_auth_v1 = client.RbacAuthorizationV1Api(self._api_client)
                self._storage_v1 = client.StorageV1Api(self._api_client)
                self._apps_v1 = client.AppsV1Api(self._api_client)

        except ImportError:
            logger.error("kubernetes package not installed. Run: pip install kubernetes")
            self._available = False
        except Exception as e:
            logger.error(f"Failed to initialize K8s client: {e}")
            self._available = False

        self._initialized = True

    @property
    def core_v1(self):
        """Get CoreV1Api client."""
        if not self._initialized:
            self.init()
        if not self._available:
            raise RuntimeError("K8s client is not available")
        return self._core_v1

    @property
    def rbac_auth_v1(self):
        """Get RbacAuthorizationV1Api client."""
        if not self._initialized:
            self.init()
        if not self._available:
            raise RuntimeError("K8s client is not available")
        return self._rbac_auth_v1

    @property
    def storage_v1(self):
        """Get StorageV1Api client."""
        if not self._initialized:
            self.init()
        if not self._available:
            raise RuntimeError("K8s client is not available")
        return self._storage_v1

    @property
    def apps_v1(self):
        """Get AppsV1Api client."""
        if not self._initialized:
            self.init()
        if not self._available:
            raise RuntimeError("K8s client is not available")
        return self._apps_v1

    def is_available(self) -> bool:
        """Check if K8s client is available and connected."""
        if not self._initialized:
            self.init()
        return self._available

    def close(self) -> None:
        """Close the K8s client and release resources."""
        if self._api_client:
            self._api_client.close()
            self._api_client = None
        self._core_v1 = None
        self._rbac_auth_v1 = None
        self._storage_v1 = None
        self._apps_v1 = None
        self._available = False
        self._initialized = False
        logger.info("K8s client closed")


# Singleton instance
_k8s_client: Optional[K8sClient] = None


def get_k8s_client() -> K8sClient:
    """Get the global K8s client singleton."""
    global _k8s_client
    if _k8s_client is None:
        _k8s_client = K8sClient()
    return _k8s_client
