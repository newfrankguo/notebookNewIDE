"""
Configuration for Notebook IDE Backend.

All settings can be overridden via environment variables.
In K8s deployments, these are injected via ConfigMap.
"""

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


def _get_env(key: str, default: str) -> str:
    """Get environment variable or return default."""
    return os.environ.get(key, default)


def _get_env_int(key: str, default: int) -> int:
    """Get environment variable as int or return default."""
    try:
        return int(os.environ.get(key, str(default)))
    except (ValueError, TypeError):
        return default


def _get_env_json(key: str, default: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Get environment variable as JSON list or return default."""
    raw = os.environ.get(key)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return default


# --- Default resource specifications ---
DEFAULT_RESOURCE_SPECS: List[Dict[str, Any]] = [
    {
        "name": "small",
        "display_name": "Small (1 CPU, 2Gi RAM)",
        "cpu": "1",
        "memory": "2Gi",
        "gpu": 0,
        "image": "base-notebook:latest",
        "description": "Lightweight tasks, data exploration",
    },
    {
        "name": "medium",
        "display_name": "Medium (2 CPU, 4Gi RAM)",
        "cpu": "2",
        "memory": "4Gi",
        "gpu": 0,
        "image": "base-notebook:latest",
        "description": "Standard data analysis, ML training",
    },
    {
        "name": "large",
        "display_name": "Large (4 CPU, 8Gi RAM)",
        "cpu": "4",
        "memory": "8Gi",
        "gpu": 0,
        "image": "base-notebook:latest",
        "description": "Heavy computation, large datasets",
    },
    {
        "name": "gpu",
        "display_name": "GPU (4 CPU, 16Gi RAM, 1 GPU)",
        "cpu": "4",
        "memory": "16Gi",
        "gpu": 1,
        "image": "gpu-notebook:latest",
        "description": "Deep learning, GPU-accelerated tasks",
    },
]


@dataclass
class NotebookIDEConfig:
    """Central configuration for Notebook IDE Backend."""

    # --- Kernel Gateway ---
    kernel_gateway_url: str = field(
        default_factory=lambda: _get_env("KERNEL_GATEWAY_URL", "http://kernel-gateway:8888")
    )

    # --- Idle auto-recycle ---
    idle_timeout_seconds: int = field(
        default_factory=lambda: _get_env_int("IDLE_TIMEOUT_SECONDS", 300)
    )
    idle_check_interval_seconds: int = field(
        default_factory=lambda: _get_env_int("IDLE_CHECK_INTERVAL_SECONDS", 60)
    )

    # --- Namespace management ---
    namespace_prefix: str = field(
        default_factory=lambda: _get_env("NAMESPACE_PREFIX", "notebook-user")
    )

    # --- Storage ---
    default_pvc_size: str = field(
        default_factory=lambda: _get_env("DEFAULT_PVC_SIZE", "10Gi")
    )
    storage_class_name: str = field(
        default_factory=lambda: _get_env("STORAGE_CLASS_NAME", "notebook-ide-storage")
    )

    # --- User quotas ---
    max_pods_per_user: int = field(
        default_factory=lambda: _get_env_int("MAX_PODS_PER_USER", 3)
    )
    max_memory_per_user: str = field(
        default_factory=lambda: _get_env("MAX_MEMORY_PER_USER", "16Gi")
    )
    max_gpu_per_user: int = field(
        default_factory=lambda: _get_env_int("MAX_GPU_PER_USER", 1)
    )
    max_cpu_per_user: str = field(
        default_factory=lambda: _get_env("MAX_CPU_PER_USER", "8")
    )

    # --- Pod creation ---
    pod_creation_timeout_seconds: int = field(
        default_factory=lambda: _get_env_int("POD_CREATION_TIMEOUT_SECONDS", 120)
    )
    pod_termination_grace_period: int = field(
        default_factory=lambda: _get_env_int("POD_TERMINATION_GRACE_PERIOD", 30)
    )

    # --- Resource specs ---
    resource_specs: List[Dict[str, Any]] = field(
        default_factory=lambda: _get_env_json("RESOURCE_SPECS", DEFAULT_RESOURCE_SPECS)
    )

    # --- Logging ---
    log_level: str = field(
        default_factory=lambda: _get_env("LOG_LEVEL", "INFO")
    )

    # --- Kubernetes client ---
    kube_config_file: Optional[str] = field(
        default_factory=lambda: os.environ.get("KUBE_CONFIG_FILE")
    )
    kube_config_b64: Optional[str] = field(
        default_factory=lambda: os.environ.get("KUBE_CONFIG_B64")
    )

    # --- Authentication ---
    oauth_client_id: Optional[str] = field(
        default_factory=lambda: os.environ.get("OAUTH_CLIENT_ID")
    )
    oauth_client_secret: Optional[str] = field(
        default_factory=lambda: os.environ.get("OAUTH_CLIENT_SECRET")
    )

    # --- API settings ---
    api_prefix: str = "lazy-k8s"
    enable_idle_monitor: bool = True

    def get_resource_spec(self, name: str) -> Optional[Dict[str, Any]]:
        """Get a resource spec by name."""
        for spec in self.resource_specs:
            if spec.get("name") == name:
                return spec
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize config to dict (for debugging / API response)."""
        return {
            "kernel_gateway_url": self.kernel_gateway_url,
            "idle_timeout_seconds": self.idle_timeout_seconds,
            "idle_check_interval_seconds": self.idle_check_interval_seconds,
            "namespace_prefix": self.namespace_prefix,
            "default_pvc_size": self.default_pvc_size,
            "storage_class_name": self.storage_class_name,
            "max_pods_per_user": self.max_pods_per_user,
            "max_memory_per_user": self.max_memory_per_user,
            "max_gpu_per_user": self.max_gpu_per_user,
            "max_cpu_per_user": self.max_cpu_per_user,
            "pod_creation_timeout_seconds": self.pod_creation_timeout_seconds,
            "pod_termination_grace_period": self.pod_termination_grace_period,
            "resource_specs": self.resource_specs,
            "log_level": self.log_level,
            "api_prefix": self.api_prefix,
            "enable_idle_monitor": self.enable_idle_monitor,
        }


# Singleton config instance
_config: Optional[NotebookIDEConfig] = None


def get_config() -> NotebookIDEConfig:
    """Get the global configuration instance (singleton)."""
    global _config
    if _config is None:
        _config = NotebookIDEConfig()
    return _config


def reload_config() -> NotebookIDEConfig:
    """Force reload configuration from environment variables."""
    global _config
    _config = NotebookIDEConfig()
    return _config
