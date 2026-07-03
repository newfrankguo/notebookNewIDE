"""
Service manager for Notebook IDE Backend.

Creates and manages K8s ClusterIP Services for kernel pods.
These services provide stable internal DNS names for WebSocket
communication between the kernel gateway and kernel pods.
"""

import logging
from typing import Optional

from .client import get_k8s_client
from ..config import get_config

logger = logging.getLogger(__name__)

# Port that the kernel listener runs on inside the pod
KERNEL_PORT = 8888


class ServiceManager:
    """Manages K8s Services for kernel pods."""

    def __init__(self):
        self._config = get_config()
        self._k8s = get_k8s_client()

    def get_service_name(self, pod_name: str) -> str:
        """Get the service name for a given pod name."""
        return f"svc-{pod_name}"

    def create_service(
        self,
        namespace: str,
        pod_name: str,
        port: int = KERNEL_PORT,
    ) -> str:
        """
        Create a ClusterIP Service for a kernel pod.

        The service provides a stable internal DNS name for the pod,
        allowing the kernel gateway to connect via WebSocket.

        Returns the service URL (e.g., 'http://svc-kernel-abc123:8888').
        """
        service_name = self.get_service_name(pod_name)

        try:
            from kubernetes import client
            from kubernetes.client import (
                V1Service,
                V1ObjectMeta,
                V1ServiceSpec,
                V1ServicePort,
            )

            service = V1Service(
                metadata=V1ObjectMeta(
                    name=service_name,
                    namespace=namespace,
                    labels={
                        "app.kubernetes.io/name": "kernel-service",
                        "app.kubernetes.io/part-of": "notebook-ide",
                        "notebook-ide/pod-name": pod_name,
                    },
                ),
                spec=V1ServiceSpec(
                    type="ClusterIP",
                    selector={
                        "notebook-ide/kernel-id": pod_name.replace("kernel-", ""),
                    },
                    ports=[
                        V1ServicePort(
                            port=port,
                            target_port=port,
                            protocol="TCP",
                            name="kernel-http",
                        )
                    ],
                ),
            )

            self._k8s.core_v1.create_namespaced_service(
                namespace=namespace,
                body=service,
            )
            logger.info(
                f"Created Service '{service_name}' for pod '{pod_name}' "
                f"in namespace '{namespace}'"
            )

            # Return the internal service URL
            return f"http://{service_name}.{namespace}.svc.cluster.local:{port}"

        except ImportError:
            logger.warning("kubernetes package not available")
            return f"http://{service_name}:{port}"
        except Exception as e:
            logger.error(f"Failed to create Service '{service_name}': {e}")
            raise

    def delete_service(self, namespace: str, pod_name: str) -> bool:
        """
        Delete the Service for a kernel pod.

        Returns True if deleted, False if not found.
        """
        service_name = self.get_service_name(pod_name)

        try:
            from kubernetes import client

            try:
                self._k8s.core_v1.read_namespaced_service(
                    name=service_name,
                    namespace=namespace,
                )
            except client.ApiException as e:
                if e.status == 404:
                    return False
                raise

            self._k8s.core_v1.delete_namespaced_service(
                name=service_name,
                namespace=namespace,
            )
            logger.info(f"Deleted Service '{service_name}' in namespace '{namespace}'")
            return True

        except Exception as e:
            logger.error(f"Failed to delete Service '{service_name}': {e}")
            raise

    def get_service_url(self, namespace: str, pod_name: str) -> Optional[str]:
        """
        Get the service URL for a kernel pod.

        Returns None if the service doesn't exist.
        """
        service_name = self.get_service_name(pod_name)

        try:
            from kubernetes import client

            try:
                self._k8s.core_v1.read_namespaced_service(
                    name=service_name,
                    namespace=namespace,
                )
                return f"http://{service_name}.{namespace}.svc.cluster.local:{KERNEL_PORT}"
            except client.ApiException as e:
                if e.status == 404:
                    return None
                raise

        except Exception as e:
            logger.warning(f"Failed to get service URL: {e}")
            return None

    def get_cluster_ip(self, namespace: str, pod_name: str) -> Optional[str]:
        """
        Get the ClusterIP of the service for a kernel pod.

        Returns None if the service doesn't exist.
        """
        service_name = self.get_service_name(pod_name)

        try:
            from kubernetes import client

            try:
                svc = self._k8s.core_v1.read_namespaced_service(
                    name=service_name,
                    namespace=namespace,
                )
                return svc.spec.cluster_ip
            except client.ApiException as e:
                if e.status == 404:
                    return None
                raise

        except Exception as e:
            logger.warning(f"Failed to get ClusterIP: {e}")
            return None
