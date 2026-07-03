"""
Namespace manager for Notebook IDE Backend.

Creates and manages per-user K8s namespaces for resource isolation.
Each user gets a deterministic namespace based on their user ID.
"""

import hashlib
import logging
from typing import Optional

from .client import get_k8s_client
from ..config import get_config

logger = logging.getLogger(__name__)


class NamespaceManager:
    """Manages K8s namespaces for user isolation."""

    def __init__(self):
        self._config = get_config()
        self._k8s = get_k8s_client()

    def get_namespace_name(self, user_id: str) -> str:
        """
        Generate a deterministic namespace name for a user.

        Format: {prefix}-{hash_of_user_id}
        Uses first 8 chars of SHA256 hash for readability.
        """
        user_hash = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:8]
        return f"{self._config.namespace_prefix}-{user_hash}"

    def ensure_namespace(self, user_id: str) -> str:
        """
        Ensure a namespace exists for the user.
        Creates it if it doesn't exist.

        Returns the namespace name.
        """
        namespace = self.get_namespace_name(user_id)

        try:
            from kubernetes import client
            from kubernetes.client import V1Namespace, V1ObjectMeta

            # Check if namespace already exists
            try:
                self._k8s.core_v1.read_namespace(name=namespace)
                logger.debug(f"Namespace '{namespace}' already exists")
                return namespace
            except client.ApiException as e:
                if e.status != 404:
                    raise

            # Create the namespace
            labels = {
                "app.kubernetes.io/name": "notebook-ide",
                "app.kubernetes.io/part-of": "notebook-ide",
                "notebook-ide/user-id": user_id,
                "notebook-ide/managed-by": "notebook-ide-backend",
            }

            ns_obj = V1Namespace(
                metadata=V1ObjectMeta(
                    name=namespace,
                    labels=labels,
                    annotations={
                        "notebook-ide/user-id": user_id,
                        "notebook-ide/created-by": "notebook-ide-backend",
                    },
                )
            )

            self._k8s.core_v1.create_namespace(body=ns_obj)
            logger.info(f"Created namespace '{namespace}' for user '{user_id}'")

            # Create a ResourceQuota for the namespace
            self._create_resource_quota(namespace)

            return namespace

        except ImportError:
            logger.warning("kubernetes package not available")
            return namespace
        except Exception as e:
            logger.error(f"Failed to ensure namespace '{namespace}': {e}")
            raise

    def _create_resource_quota(self, namespace: str) -> None:
        """Create a ResourceQuota for a user namespace to prevent resource abuse."""
        try:
            from kubernetes.client import (
                V1ResourceQuota,
                V1ObjectMeta,
                V1ResourceQuotaSpec,
            )

            quota_name = "notebook-ide-quota"
            quota = V1ResourceQuota(
                metadata=V1ObjectMeta(
                    name=quota_name,
                    namespace=namespace,
                ),
                spec=V1ResourceQuotaSpec(
                    hard={
                        "requests.cpu": self._config.max_cpu_per_user,
                        "requests.memory": self._config.max_memory_per_user,
                        "limits.cpu": self._config.max_cpu_per_user,
                        "limits.memory": self._config.max_memory_per_user,
                        "pods": str(self._config.max_pods_per_user),
                        "requests.nvidia.com/gpu": str(self._config.max_gpu_per_user),
                    }
                ),
            )

            self._k8s.core_v1.create_namespaced_resource_quota(
                namespace=namespace,
                body=quota,
            )
            logger.debug(f"Created ResourceQuota in namespace '{namespace}'")

        except Exception as e:
            logger.warning(f"Failed to create ResourceQuota: {e}")

    def delete_namespace(self, user_id: str) -> bool:
        """
        Delete a user's namespace and all resources in it.
        Use with caution - this destroys all user data.

        Returns True if deleted, False if not found.
        """
        namespace = self.get_namespace_name(user_id)

        try:
            from kubernetes import client

            try:
                self._k8s.core_v1.read_namespace(name=namespace)
            except client.ApiException as e:
                if e.status == 404:
                    return False
                raise

            self._k8s.core_v1.delete_namespace(name=namespace)
            logger.info(f"Deleted namespace '{namespace}' for user '{user_id}'")
            return True

        except Exception as e:
            logger.error(f"Failed to delete namespace '{namespace}': {e}")
            raise

    def namespace_exists(self, user_id: str) -> bool:
        """Check if a namespace exists for the user."""
        namespace = self.get_namespace_name(user_id)
        try:
            from kubernetes import client

            try:
                self._k8s.core_v1.read_namespace(name=namespace)
                return True
            except client.ApiException as e:
                if e.status == 404:
                    return False
                raise
        except Exception:
            return False
