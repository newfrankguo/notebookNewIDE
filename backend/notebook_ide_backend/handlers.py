"""
Tornado request handlers for Notebook IDE Backend API.

Each handler corresponds to a REST endpoint defined in routes.py.
Handlers interact with K8s managers, kernel gateway, and quota manager.
"""

import json
import logging
import uuid
from typing import Any, Dict, List, Optional

from jupyter_server.base.handlers import APIHandler
from jupyter_server.utils import url_path_join
from tornado import web

from .config import get_config
from .models.resource_spec import ResourceSpec
from .models.pod_info import PodInfo

logger = logging.getLogger(__name__)

# In-memory store for active pods (in production, use a database)
_active_pods: Dict[str, PodInfo] = {}
# In-memory store for custom resource specs (augments config defaults)
_custom_specs: Dict[str, ResourceSpec] = {}


def _get_user_id(handler: APIHandler) -> str:
    """Extract user ID from request. Falls back to 'dev-user'."""
    user = handler.request.headers.get("X-Notebook-User", "")
    if not user:
        user = "dev-user"
    return user


def _get_all_specs() -> List[ResourceSpec]:
    """Get all resource specs (defaults + custom)."""
    config = get_config()
    specs = [ResourceSpec.from_dict(s) for s in config.resource_specs]
    for spec in _custom_specs.values():
        # Override defaults with custom specs of same name
        specs = [s for s in specs if s.name != spec.name]
        specs.append(spec)
    return specs


def _find_spec(name: str) -> Optional[ResourceSpec]:
    """Find a resource spec by name."""
    for spec in _get_all_specs():
        if spec.name == name:
            return spec
    return None


class HealthHandler(APIHandler):
    """Health check endpoint."""

    @web.authenticated
    async def get(self):
        """GET /api/lazy-k8s/health - Check system health."""
        config = get_config()
        try:
            from .k8s.client import get_k8s_client

            k8s = get_k8s_client()
            k8s_healthy = k8s.is_available()
        except Exception:
            k8s_healthy = False

        self.finish(
            json.dumps(
                {
                    "status": "healthy" if k8s_healthy else "degraded",
                    "k8s_available": k8s_healthy,
                    "gateway_url": config.kernel_gateway_url,
                    "active_pods": len(_active_pods),
                    "version": "0.1.0",
                }
            )
        )


class ResourceSpecListHandler(APIHandler):
    """List and create resource specs."""

    @web.authenticated
    async def get(self):
        """GET /api/lazy-k8s/resource-specs - List all resource specs."""
        specs = [s.to_dict() for s in _get_all_specs()]
        self.finish(json.dumps({"specs": specs, "count": len(specs)}))

    @web.authenticated
    async def post(self):
        """POST /api/lazy-k8s/resource-specs - Create a new resource spec."""
        try:
            data = json.loads(self.request.body)
            spec = ResourceSpec.from_dict(data)
            error = spec.validate()
            if error:
                self.set_status(400)
                self.finish(json.dumps({"error": error}))
                return

            if _find_spec(spec.name):
                self.set_status(409)
                self.finish(json.dumps({"error": f"Spec '{spec.name}' already exists"}))
                return

            _custom_specs[spec.name] = spec
            self.set_status(201)
            self.finish(json.dumps({"spec": spec.to_dict(), "message": "Created"}))
        except json.JSONDecodeError:
            self.set_status(400)
            self.finish(json.dumps({"error": "Invalid JSON body"}))
        except Exception as e:
            logger.error(f"Error creating resource spec: {e}")
            self.set_status(500)
            self.finish(json.dumps({"error": str(e)}))


class ResourceSpecDetailHandler(APIHandler):
    """Get, update, or delete a specific resource spec."""

    @web.authenticated
    async def get(self, name: str):
        """GET /api/lazy-k8s/resource-specs/{name} - Get a specific spec."""
        spec = _find_spec(name)
        if not spec:
            self.set_status(404)
            self.finish(json.dumps({"error": f"Spec '{name}' not found"}))
            return
        self.finish(json.dumps({"spec": spec.to_dict()}))

    @web.authenticated
    async def put(self, name: str):
        """PUT /api/lazy-k8s/resource-specs/{name} - Update a spec."""
        try:
            data = json.loads(self.request.body)
            spec = ResourceSpec.from_dict(data)
            spec.name = name  # Ensure name matches URL
            error = spec.validate()
            if error:
                self.set_status(400)
                self.finish(json.dumps({"error": error}))
                return

            _custom_specs[name] = spec
            self.finish(json.dumps({"spec": spec.to_dict(), "message": "Updated"}))
        except json.JSONDecodeError:
            self.set_status(400)
            self.finish(json.dumps({"error": "Invalid JSON body"}))
        except Exception as e:
            logger.error(f"Error updating resource spec: {e}")
            self.set_status(500)
            self.finish(json.dumps({"error": str(e)}))

    @web.authenticated
    async def delete(self, name: str):
        """DELETE /api/lazy-k8s/resource-specs/{name} - Delete a spec."""
        if name in _custom_specs:
            del _custom_specs[name]
            self.finish(json.dumps({"message": f"Spec '{name}' deleted"}))
        else:
            self.set_status(404)
            self.finish(json.dumps({"error": f"Spec '{name}' not found or is default"}))


class AllocateHandler(APIHandler):
    """Allocate a K8s kernel Pod for the user."""

    @web.authenticated
    async def post(self):
        """
        POST /api/lazy-k8s/allocate - Allocate a kernel Pod.

        Request body:
            {
                "resource_spec": "medium",   # Spec name
                "notebook_path": "/path/to/notebook.ipynb",  # Optional
                "kernel_name": "python3"     # Optional, defaults to python3
            }

        Response:
            {
                "kernel_id": "...",
                "pod_name": "...",
                "namespace": "...",
                "status": "running",
                "service_url": "...",
                "progress": 5,
                "progress_message": "Kernel ready!"
            }
        """
        user_id = _get_user_id(self)

        try:
            data = json.loads(self.request.body)
            spec_name = data.get("resource_spec", "small")
            notebook_path = data.get("notebook_path", "")
            kernel_name = data.get("kernel_name", "python3")

            # Find the resource spec
            spec = _find_spec(spec_name)
            if not spec:
                self.set_status(404)
                self.finish(json.dumps({"error": f"Resource spec '{spec_name}' not found"}))
                return

            # Validate quota
            try:
                from .quota.manager import QuotaManager

                quota_mgr = QuotaManager()
                quota_ok, quota_error = quota_mgr.check_quota(user_id, spec)
                if not quota_ok:
                    self.set_status(403)
                    self.finish(json.dumps({"error": f"Quota exceeded: {quota_error}"}))
                    return
            except Exception as e:
                logger.warning(f"Quota check failed (continuing): {e}")

            # Generate kernel ID
            kernel_id = str(uuid.uuid4())[:8]

            # Ensure user namespace exists
            try:
                from .k8s.namespace_manager import NamespaceManager

                ns_mgr = NamespaceManager()
                namespace = ns_mgr.ensure_namespace(user_id)
            except Exception as e:
                logger.error(f"Failed to ensure namespace: {e}")
                self.set_status(500)
                self.finish(json.dumps({"error": f"Namespace creation failed: {e}"}))
                return

            # Create PVC for user (if not exists)
            try:
                from .k8s.pvc_manager import PVCManager

                pvc_mgr = PVCManager()
                pvc_mgr.create_pvc_if_not_exists(namespace, user_id)
            except Exception as e:
                logger.warning(f"PVC creation deferred: {e}")

            # Create the kernel Pod
            try:
                from .k8s.pod_manager import PodManager

                pod_mgr = PodManager()
                pod_name = pod_mgr.create_kernel_pod(
                    namespace=namespace,
                    user_id=user_id,
                    kernel_id=kernel_id,
                    spec=spec,
                    kernel_name=kernel_name,
                )
            except Exception as e:
                logger.error(f"Failed to create pod: {e}")
                self.set_status(500)
                self.finish(json.dumps({"error": f"Pod creation failed: {e}"}))
                return

            # Create Service for the pod
            try:
                from .k8s.service_manager import ServiceManager

                svc_mgr = ServiceManager()
                service_url = svc_mgr.create_service(namespace, pod_name)
            except Exception as e:
                logger.warning(f"Service creation deferred: {e}")
                service_url = ""

            # Wait for pod to be ready (non-blocking - return immediately)
            pod_info = PodInfo(
                pod_name=pod_name,
                namespace=namespace,
                kernel_id=kernel_id,
                user_id=user_id,
                phase="Pending",
                service_url=service_url,
                resource_spec_name=spec_name,
                image=spec.image,
            )
            _active_pods[kernel_id] = pod_info

            # Try to register with kernel gateway
            try:
                from .kernel.registration import KernelRegistrar

                registrar = KernelRegistrar()
                # Wait for pod readiness in background - for now, return pending
                pod_info.phase = pod_mgr.get_pod_status(namespace, pod_name)

                if pod_info.is_running and service_url:
                    gateway_kernel_id = registrar.register_remote_kernel(
                        pod_name=pod_name,
                        namespace=namespace,
                        service_url=service_url,
                        kernel_name=kernel_name,
                        user_id=user_id,
                    )
                    pod_info.kernel_id = gateway_kernel_id
            except Exception as e:
                logger.warning(f"Kernel registration deferred: {e}")

            # Update idle monitor
            try:
                from .utils.idle_monitor import get_idle_monitor

                monitor = get_idle_monitor()
                if monitor:
                    monitor.touch(kernel_id)
            except Exception:
                pass

            self.set_status(200)
            self.finish(
                json.dumps(
                    {
                        "kernel_id": pod_info.kernel_id or kernel_id,
                        "pod_name": pod_info.pod_name,
                        "namespace": pod_info.namespace,
                        "status": pod_info.phase,
                        "service_url": pod_info.service_url,
                        "progress": pod_info.get_progress_step(),
                        "progress_message": pod_info.get_progress_message(),
                    }
                )
            )

        except json.JSONDecodeError:
            self.set_status(400)
            self.finish(json.dumps({"error": "Invalid JSON body"}))
        except Exception as e:
            logger.error(f"Allocation error: {e}", exc_info=True)
            self.set_status(500)
            self.finish(json.dumps({"error": str(e)}))


class ReleaseHandler(APIHandler):
    """Release (delete) a kernel Pod."""

    @web.authenticated
    async def delete(self, kernel_id: str):
        """
        DELETE /api/lazy-k8s/release/{kernel_id} - Release a kernel Pod.

        Deletes the Pod, Service, and deregisters from KernelGateway.
        """
        user_id = _get_user_id(self)

        if kernel_id not in _active_pods:
            self.set_status(404)
            self.finish(json.dumps({"error": f"Kernel '{kernel_id}' not found"}))
            return

        pod_info = _active_pods[kernel_id]

        # Verify ownership
        if pod_info.user_id != user_id:
            self.set_status(403)
            self.finish(json.dumps({"error": "Not authorized to release this kernel"}))
            return

        # Deregister from kernel gateway
        try:
            from .kernel.registration import KernelRegistrar

            registrar = KernelRegistrar()
            registrar.deregister_kernel(pod_info.kernel_id)
        except Exception as e:
            logger.warning(f"Kernel deregistration failed: {e}")

        # Delete Service
        try:
            from .k8s.service_manager import ServiceManager

            svc_mgr = ServiceManager()
            svc_mgr.delete_service(pod_info.namespace, pod_info.pod_name)
        except Exception as e:
            logger.warning(f"Service deletion failed: {e}")

        # Delete Pod
        try:
            from .k8s.pod_manager import PodManager

            pod_mgr = PodManager()
            pod_mgr.delete_pod(pod_info.namespace, pod_info.pod_name)
        except Exception as e:
            logger.error(f"Pod deletion failed: {e}")

        # Remove from active pods
        del _active_pods[kernel_id]

        # Remove from idle monitor
        try:
            from .utils.idle_monitor import get_idle_monitor

            monitor = get_idle_monitor()
            if monitor:
                monitor.remove(kernel_id)
        except Exception:
            pass

        self.finish(
            json.dumps(
                {
                    "kernel_id": kernel_id,
                    "message": "Kernel released and resources freed",
                }
            )
        )


class StatusHandler(APIHandler):
    """Get the status of a kernel Pod."""

    @web.authenticated
    async def get(self, kernel_id: str):
        """
        GET /api/lazy-k8s/status/{kernel_id} - Get pod/kernel status.

        Returns current phase, progress, and connection info.
        """
        if kernel_id not in _active_pods:
            self.set_status(404)
            self.finish(json.dumps({"error": f"Kernel '{kernel_id}' not found"}))
            return

        pod_info = _active_pods[kernel_id]

        # Refresh status from K8s
        try:
            from .k8s.pod_manager import PodManager

            pod_mgr = PodManager()
            phase = pod_mgr.get_pod_status(pod_info.namespace, pod_info.pod_name)
            pod_info.phase = phase
        except Exception as e:
            logger.warning(f"Failed to refresh pod status: {e}")

        self.finish(
            json.dumps(
                {
                    "kernel_id": pod_info.kernel_id,
                    "pod_name": pod_info.pod_name,
                    "namespace": pod_info.namespace,
                    "phase": pod_info.phase,
                    "status": pod_info.status,
                    "created_at": pod_info.created_at,
                    "service_url": pod_info.service_url,
                    "image": pod_info.image,
                    "resource_spec": pod_info.resource_spec_name,
                    "last_activity": pod_info.last_activity,
                    "progress": pod_info.get_progress_step(),
                    "progress_message": pod_info.get_progress_message(),
                }
            )
        )


class KernelListHandler(APIHandler):
    """List active kernels for the current user."""

    @web.authenticated
    async def get(self):
        """GET /api/lazy-k8s/kernels - List active kernels."""
        user_id = _get_user_id(self)
        user_pods = [
            pod.to_dict()
            for pod in _active_pods.values()
            if pod.user_id == user_id
        ]
        self.finish(
            json.dumps(
                {
                    "kernels": user_pods,
                    "count": len(user_pods),
                }
            )
        )


class KeepAliveHandler(APIHandler):
    """Update the idle timer for a kernel (prevent auto-recycle)."""

    @web.authenticated
    async def post(self, kernel_id: str):
        """POST /api/lazy-k8s/keepalive/{kernel_id} - Touch idle timer."""
        if kernel_id not in _active_pods:
            self.set_status(404)
            self.finish(json.dumps({"error": f"Kernel '{kernel_id}' not found"}))
            return

        pod_info = _active_pods[kernel_id]
        pod_info.update_activity()

        try:
            from .utils.idle_monitor import get_idle_monitor

            monitor = get_idle_monitor()
            if monitor:
                monitor.touch(kernel_id)
        except Exception:
            pass

        self.finish(
            json.dumps(
                {
                    "kernel_id": kernel_id,
                    "last_activity": pod_info.last_activity,
                    "message": "Keep-alive updated",
                }
            )
        )


class QuotaHandler(APIHandler):
    """Get user quota information."""

    @web.authenticated
    async def get(self):
        """
        GET /api/lazy-k8s/quota - Get user quota and current usage.

        Returns limits and current consumption.
        """
        user_id = _get_user_id(self)
        config = get_config()

        # Count active pods for user
        user_pods = [p for p in _active_pods.values() if p.user_id == user_id]
        active_count = len(user_pods)

        # Calculate current resource usage
        total_gpu = sum(
            _find_spec(p.resource_spec_name).gpu
            for p in user_pods
            if _find_spec(p.resource_spec_name)
        )

        try:
            from .quota.manager import QuotaManager

            quota_mgr = QuotaManager()
            usage = quota_mgr.get_usage(user_id)
        except Exception:
            usage = {
                "active_pods": active_count,
                "total_gpu": total_gpu,
            }

        self.finish(
            json.dumps(
                {
                    "user_id": user_id,
                    "limits": {
                        "max_pods": config.max_pods_per_user,
                        "max_memory": config.max_memory_per_user,
                        "max_gpu": config.max_gpu_per_user,
                        "max_cpu": config.max_cpu_per_user,
                    },
                    "usage": usage,
                    "remaining": {
                        "pods": max(0, config.max_pods_per_user - active_count),
                        "gpu": max(0, config.max_gpu_per_user - total_gpu),
                    },
                }
            )
        )
