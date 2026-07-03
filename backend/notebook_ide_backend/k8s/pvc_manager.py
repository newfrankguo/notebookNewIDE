"""
PVC (Persistent Volume Claim) manager for Notebook IDE Backend.

Manages persistent storage for user code and environment cache.
Each user gets a PVC that is mounted into their kernel pods.
"""

import logging
from typing import Optional

from .client import get_k8s_client
from ..config import get_config

logger = logging.getLogger(__name__)


class PVCManager:
    """Manages K8s Persistent Volume Claims for user storage."""

    def __init__(self):
        self._config = get_config()
        self._k8s = get_k8s_client()

    def get_pvc_name(self, user_id: str) -> str:
        """Get the deterministic PVC name for a user."""
        return f"user-{user_id}-pvc"

    def create_pvc(
        self,
        namespace: str,
        user_id: str,
        size: Optional[str] = None,
    ) -> str:
        """
        Create a PVC for a user in the specified namespace.

        Args:
            namespace: K8s namespace
            user_id: User identifier
            size: Storage size (e.g., '10Gi'). Defaults to config value.

        Returns:
            The PVC name.
        """
        pvc_name = self.get_pvc_name(user_id)
        storage_size = size or self._config.default_pvc_size

        try:
            from kubernetes import client
            from kubernetes.client import (
                V1PersistentVolumeClaim,
                V1ObjectMeta,
                V1PersistentVolumeClaimSpec,
                V1ResourceRequirements,
            )

            pvc = V1PersistentVolumeClaim(
                metadata=V1ObjectMeta(
                    name=pvc_name,
                    namespace=namespace,
                    labels={
                        "app.kubernetes.io/name": "notebook-ide",
                        "app.kubernetes.io/part-of": "notebook-ide",
                        "notebook-ide/user-id": user_id,
                    },
                    annotations={
                        "notebook-ide/user-id": user_id,
                        "notebook-ide/created-by": "notebook-ide-backend",
                    },
                ),
                spec=V1PersistentVolumeClaimSpec(
                    access_modes=["ReadWriteOnce"],
                    storage_class_name=self._config.storage_class_name,
                    resources=V1ResourceRequirements(
                        requests={"storage": storage_size}
                    ),
                ),
            )

            self._k8s.core_v1.create_namespaced_persistent_volume_claim(
                namespace=namespace,
                body=pvc,
            )
            logger.info(
                f"Created PVC '{pvc_name}' in namespace '{namespace}' "
                f"(size={storage_size}, storageClass={self._config.storage_class_name})"
            )

            return pvc_name

        except ImportError:
            logger.warning("kubernetes package not available")
            return pvc_name
        except Exception as e:
            logger.error(f"Failed to create PVC '{pvc_name}': {e}")
            raise

    def create_pvc_if_not_exists(
        self,
        namespace: str,
        user_id: str,
        size: Optional[str] = None,
    ) -> str:
        """
        Create a PVC if it doesn't already exist.

        Returns the PVC name.
        """
        pvc_name = self.get_pvc_name(user_id)

        try:
            from kubernetes import client

            try:
                self._k8s.core_v1.read_namespaced_persistent_volume_claim(
                    name=pvc_name,
                    namespace=namespace,
                )
                logger.debug(f"PVC '{pvc_name}' already exists in '{namespace}'")
                return pvc_name
            except client.ApiException as e:
                if e.status != 404:
                    raise

            return self.create_pvc(namespace, user_id, size)

        except Exception as e:
            logger.warning(f"PVC check/creation failed: {e}")
            return pvc_name

    def delete_pvc(self, namespace: str, user_id: str) -> bool:
        """
        Delete a user's PVC.

        Returns True if deleted, False if not found.
        """
        pvc_name = self.get_pvc_name(user_id)

        try:
            from kubernetes import client

            try:
                self._k8s.core_v1.read_namespaced_persistent_volume_claim(
                    name=pvc_name,
                    namespace=namespace,
                )
            except client.ApiException as e:
                if e.status == 404:
                    return False
                raise

            self._k8s.core_v1.delete_namespaced_persistent_volume_claim(
                name=pvc_name,
                namespace=namespace,
            )
            logger.info(f"Deleted PVC '{pvc_name}' in namespace '{namespace}'")
            return True

        except Exception as e:
            logger.error(f"Failed to delete PVC '{pvc_name}': {e}")
            raise

    def get_pvc_status(self, namespace: str, user_id: str) -> Optional[str]:
        """
        Get the status of a user's PVC.

        Returns: 'Bound', 'Pending', or None if not found.
        """
        pvc_name = self.get_pvc_name(user_id)

        try:
            from kubernetes import client

            try:
                pvc = self._k8s.core_v1.read_namespaced_persistent_volume_claim(
                    name=pvc_name,
                    namespace=namespace,
                )
                if pvc.status.phase:
                    return pvc.status.phase
                return "Unknown"
            except client.ApiException as e:
                if e.status == 404:
                    return None
                raise

        except Exception as e:
            logger.warning(f"Failed to get PVC status: {e}")
            return None

    def expand_pvc(self, namespace: str, user_id: str, new_size: str) -> bool:
        """
        Expand a PVC to a new size.

        Returns True if expanded, False if failed.
        """
        pvc_name = self.get_pvc_name(user_id)

        try:
            from kubernetes.client import (
                V1PersistentVolumeClaim,
                V1ResourceRequirements,
            )

            # Get current PVC
            pvc = self._k8s.core_v1.read_namespaced_persistent_volume_claim(
                name=pvc_name,
                namespace=namespace,
            )

            # Update size
            pvc.spec.resources.requests["storage"] = new_size

            self._k8s.core_v1.patch_namespaced_persistent_volume_claim(
                name=pvc_name,
                namespace=namespace,
                body=pvc,
            )
            logger.info(f"Expanded PVC '{pvc_name}' to {new_size}")
            return True

        except Exception as e:
            logger.error(f"Failed to expand PVC '{pvc_name}': {e}")
            return False
