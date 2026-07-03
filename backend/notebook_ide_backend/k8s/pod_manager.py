"""
Pod manager for Notebook IDE Backend.

Handles creation, deletion, status querying, and readiness watching
of kernel Pods in K8s.
"""

import logging
import time
from typing import Any, Dict, Optional

from .client import get_k8s_client
from ..config import get_config
from ..models.resource_spec import ResourceSpec

logger = logging.getLogger(__name__)


class PodManager:
    """Manages K8s kernel Pods."""

    def __init__(self):
        self._config = get_config()
        self._k8s = get_k8s_client()

    def create_kernel_pod(
        self,
        namespace: str,
        user_id: str,
        kernel_id: str,
        spec: ResourceSpec,
        kernel_name: str = "python3",
    ) -> str:
        """
        Create a kernel Pod in the specified namespace.

        Args:
            namespace: K8s namespace
            user_id: User who owns this pod
            kernel_id: Unique kernel identifier
            spec: Resource specification (CPU, memory, GPU, image)
            kernel_name: Kernel type (e.g., 'python3')

        Returns:
            The created pod name.
        """
        pod_name = f"kernel-{kernel_id}"

        try:
            from kubernetes import client
            from kubernetes.client import (
                V1Pod,
                V1ObjectMeta,
                V1PodSpec,
                V1Container,
                V1ResourceRequirements,
                V1EnvVar,
                V1Volume,
                V1VolumeMount,
                V1PersistentVolumeClaimVolumeSource,
                V1PodSecurityContext,
                V1SecurityContext,
            )

            # Build resource requirements
            resources = spec.to_k8s_resources()
            resource_req = V1ResourceRequirements(
                requests=resources.get("requests"),
                limits=resources.get("limits"),
            )

            # Environment variables
            env_vars = [
                V1EnvVar(name="KERNEL_ID", value=kernel_id),
                V1EnvVar(name="USER_ID", value=user_id),
                V1EnvVar(name="KERNEL_NAME", value=kernel_name),
                V1EnvVar(name="JUPYTER_DATA_DIR", value="/home/jupyter/work"),
            ]

            # Container definition
            container = V1Container(
                name="kernel",
                image=spec.image,
                image_pull_policy="IfNotPresent",
                command=["python", "-m", "ipykernel_launcher"],
                args=["-f", "{connection_file}"],
                env=env_vars,
                resources=resource_req,
                volume_mounts=[
                    V1VolumeMount(
                        name="user-data",
                        mount_path="/home/jupyter/work",
                    ),
                ],
                security_context=V1SecurityContext(
                    run_as_non_root=True,
                    run_as_user=1000,
                    allow_privilege_escalation=False,
                ),
            )

            # Pod definition
            pod_spec = V1PodSpec(
                containers=[container],
                restart_policy="Never",
                termination_grace_period_seconds=self._config.pod_termination_grace_period,
                volumes=[
                    V1Volume(
                        name="user-data",
                        persistent_volume_claim=V1PersistentVolumeClaimVolumeSource(
                            claim_name=f"user-{user_id}-pvc",
                        ),
                    ),
                ],
            )

            # Add GPU toleration if requesting GPU
            if spec.gpu > 0:
                from kubernetes.client import (
                    V1Toleration,
                    V1NodeSelectorTerm,
                    V1NodeSelectorRequirement,
                    V1Affinity,
                    V1NodeAffinity,
                    V1PreferredSchedulingTerm,
                )
                pod_spec.tolerations = [
                    V1Toleration(
                        key="nvidia.com/gpu",
                        operator="Exists",
                        effect="NoSchedule",
                    )
                ]

            labels = {
                "app.kubernetes.io/name": "kernel-pod",
                "app.kubernetes.io/part-of": "notebook-ide",
                "notebook-ide/kernel-id": kernel_id,
                "notebook-ide/user-id": user_id,
                "notebook-ide/resource-spec": spec.name,
            }

            pod = V1Pod(
                metadata=V1ObjectMeta(
                    name=pod_name,
                    namespace=namespace,
                    labels=labels,
                    annotations={
                        "notebook-ide/kernel-id": kernel_id,
                        "notebook-ide/user-id": user_id,
                        "notebook-ide/created-at": str(int(time.time())),
                    },
                ),
                spec=pod_spec,
            )

            self._k8s.core_v1.create_namespaced_pod(
                namespace=namespace,
                body=pod,
            )
            logger.info(
                f"Created kernel Pod '{pod_name}' in namespace '{namespace}' "
                f"(image={spec.image}, cpu={spec.cpu}, memory={spec.memory}, gpu={spec.gpu})"
            )

            return pod_name

        except ImportError:
            logger.warning("kubernetes package not available")
            return pod_name
        except Exception as e:
            logger.error(f"Failed to create kernel Pod: {e}")
            raise

    def delete_pod(self, namespace: str, pod_name: str) -> bool:
        """
        Delete a kernel Pod.

        Returns True if deleted, False if not found.
        """
        try:
            from kubernetes import client
            from kubernetes.client import V1DeleteOptions

            try:
                self._k8s.core_v1.read_namespaced_pod(
                    name=pod_name,
                    namespace=namespace,
                )
            except client.ApiException as e:
                if e.status == 404:
                    logger.debug(f"Pod '{pod_name}' not found in '{namespace}'")
                    return False
                raise

            self._k8s.core_v1.delete_namespaced_pod(
                name=pod_name,
                namespace=namespace,
                body=V1DeleteOptions(
                    grace_period_seconds=self._config.pod_termination_grace_period,
                ),
            )
            logger.info(f"Deleted kernel Pod '{pod_name}' in namespace '{namespace}'")
            return True

        except Exception as e:
            logger.error(f"Failed to delete Pod '{pod_name}': {e}")
            raise

    def get_pod_status(self, namespace: str, pod_name: str) -> str:
        """
        Get the current phase of a Pod.

        Returns: 'Pending', 'Running', 'Succeeded', 'Failed', or 'Unknown'.
        """
        try:
            from kubernetes import client

            try:
                pod = self._k8s.core_v1.read_namespaced_pod(
                    name=pod_name,
                    namespace=namespace,
                )
                return pod.status.phase or "Unknown"
            except client.ApiException as e:
                if e.status == 404:
                    return "NotFound"
                raise

        except Exception as e:
            logger.warning(f"Failed to get pod status for '{pod_name}': {e}")
            return "Unknown"

    def get_pod_details(self, namespace: str, pod_name: str) -> Optional[Dict[str, Any]]:
        """
        Get detailed pod information including status, conditions, and IP.

        Returns a dict with pod details or None if not found.
        """
        try:
            from kubernetes import client

            try:
                pod = self._k8s.core_v1.read_namespaced_pod(
                    name=pod_name,
                    namespace=namespace,
                )
                return {
                    "name": pod.metadata.name,
                    "namespace": pod.metadata.namespace,
                    "phase": pod.status.phase,
                    "pod_ip": pod.status.pod_ip,
                    "host_ip": pod.status.host_ip,
                    "conditions": [
                        {
                            "type": c.type,
                            "status": c.status,
                            "reason": c.reason,
                            "message": c.message,
                        }
                        for c in (pod.status.conditions or [])
                    ],
                    "container_statuses": [
                        {
                            "name": cs.name,
                            "ready": cs.ready,
                            "image": cs.image,
                            "state": str(cs.state),
                        }
                        for cs in (pod.status.container_statuses or [])
                    ],
                    "labels": pod.metadata.labels or {},
                    "created_at": (
                        pod.metadata.creation_timestamp.isoformat()
                        if pod.metadata.creation_timestamp
                        else None
                    ),
                }
            except client.ApiException as e:
                if e.status == 404:
                    return None
                raise

        except Exception as e:
            logger.error(f"Failed to get pod details for '{pod_name}': {e}")
            return None

    def wait_for_pod_ready(
        self,
        namespace: str,
        pod_name: str,
        timeout: Optional[int] = None,
        poll_interval: int = 2,
    ) -> bool:
        """
        Poll until a Pod is in Running state or timeout.

        Returns True if pod is running, False if timed out or failed.
        """
        if timeout is None:
            timeout = self._config.pod_creation_timeout_seconds

        start_time = time.time()

        while time.time() - start_time < timeout:
            phase = self.get_pod_status(namespace, pod_name)

            if phase == "Running":
                return True
            elif phase in ("Failed", "Succeeded"):
                logger.error(
                    f"Pod '{pod_name}' entered terminal state: {phase}"
                )
                return False
            elif phase == "NotFound":
                logger.error(f"Pod '{pod_name}' not found")
                return False

            time.sleep(poll_interval)

        logger.error(
            f"Timed out waiting for Pod '{pod_name}' to be ready "
            f"(timeout={timeout}s)"
        )
        return False

    def get_pod_ip(self, namespace: str, pod_name: str) -> Optional[str]:
        """Get the pod IP address."""
        details = self.get_pod_details(namespace, pod_name)
        if details:
            return details.get("pod_ip")
        return None

    def list_user_pods(self, namespace: str, user_id: str) -> list:
        """List all kernel pods for a user in a namespace."""
        try:
            label_selector = f"notebook-ide/user-id={user_id}"
            pods = self._k8s.core_v1.list_namespaced_pod(
                namespace=namespace,
                label_selector=label_selector,
            )
            return [
                {
                    "name": p.metadata.name,
                    "phase": p.status.phase,
                    "pod_ip": p.status.pod_ip,
                    "created_at": (
                        p.metadata.creation_timestamp.isoformat()
                        if p.metadata.creation_timestamp
                        else None
                    ),
                }
                for p in (pods.items or [])
            ]
        except Exception as e:
            logger.error(f"Failed to list pods for user '{user_id}': {e}")
            return []
