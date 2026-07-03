"""
Quota manager for Notebook IDE Backend.

Validates user resource quotas before allocating kernel Pods.
Checks: pod count, total memory, total CPU, total GPU.
"""

import logging
from typing import Any, Dict, Tuple

from ..config import get_config
from ..models.resource_spec import ResourceSpec

logger = logging.getLogger(__name__)


def _parse_memory_to_mib(mem_str: str) -> int:
    """
    Parse a K8s memory string to MiB (mebibytes).

    Examples: '2Gi' -> 2048, '512Mi' -> 512, '1G' -> 954, '1024Ki' -> 1
    """
    if not mem_str:
        return 0

    mem_str = mem_str.strip()

    # Extract numeric part and suffix
    num_part = ""
    suffix = ""
    for i, ch in enumerate(mem_str):
        if ch.isdigit() or ch == ".":
            num_part += ch
        else:
            suffix = mem_str[i:]
            break

    if not num_part:
        return 0

    try:
        value = float(num_part)
    except ValueError:
        return 0

    # Convert based on suffix
    suffix_lower = suffix.lower()
    if suffix_lower in ("gi", "gib"):
        return int(value * 1024)
    elif suffix_lower in ("mi", "mib"):
        return int(value)
    elif suffix_lower in ("ki", "kib"):
        return int(value / 1024)
    elif suffix_lower == "g":
        return int(value * 1000 * 1000 / 1024)  # GB to MiB
    elif suffix_lower == "m":
        return int(value * 1000 * 1000 / 1024)  # MB to MiB
    elif suffix_lower == "k":
        return int(value * 1000 / 1024)  # KB to MiB
    else:
        # No suffix, assume bytes
        return int(value / (1024 * 1024))


def _parse_cpu_to_millicores(cpu_str: str) -> int:
    """
    Parse a K8s CPU string to millicores.

    Examples: '1' -> 1000, '500m' -> 500, '2' -> 2000
    """
    if not cpu_str:
        return 0

    cpu_str = cpu_str.strip()

    if cpu_str.endswith("m"):
        try:
            return int(cpu_str[:-1])
        except ValueError:
            return 0
    else:
        try:
            return int(float(cpu_str) * 1000)
        except ValueError:
            return 0


class QuotaManager:
    """
    Manages user resource quotas.

    Validates that a user's resource allocation request does not
    exceed their configured limits (max pods, memory, CPU, GPU).
    """

    def __init__(self):
        self._config = get_config()

    def check_quota(
        self,
        user_id: str,
        spec: ResourceSpec,
    ) -> Tuple[bool, str]:
        """
        Check if a user can allocate a pod with the given resource spec.

        Returns:
            (True, "") if quota allows, (False, error_message) if exceeded.
        """
        # Get current usage
        usage = self.get_usage(user_id)

        # Check pod count
        if usage["active_pods"] >= self._config.max_pods_per_user:
            return (
                False,
                f"Max pods limit reached ({self._config.max_pods_per_user}). "
                f"Currently using {usage['active_pods']} pods. "
                f"Release an existing kernel before allocating a new one.",
            )

        # Check memory
        max_mem_mib = _parse_memory_to_mib(self._config.max_memory_per_user)
        current_mem_mib = usage.get("total_memory_mib", 0)
        requested_mem_mib = _parse_memory_to_mib(spec.memory)
        if current_mem_mib + requested_mem_mib > max_mem_mib:
            return (
                False,
                f"Memory limit would be exceeded. "
                f"Max: {self._config.max_memory_per_user}, "
                f"Current: {usage.get('total_memory', '0')} used, "
                f"Requested: {spec.memory}.",
            )

        # Check CPU
        max_cpu_mc = _parse_cpu_to_millicores(self._config.max_cpu_per_user)
        current_cpu_mc = usage.get("total_cpu_mc", 0)
        requested_cpu_mc = _parse_cpu_to_millicores(spec.cpu)
        if current_cpu_mc + requested_cpu_mc > max_cpu_mc:
            return (
                False,
                f"CPU limit would be exceeded. "
                f"Max: {self._config.max_cpu_per_user} cores, "
                f"Current: {usage.get('total_cpu_mc', 0) / 1000:.1f} cores used, "
                f"Requested: {spec.cpu} cores.",
            )

        # Check GPU
        if spec.gpu > 0:
            max_gpu = self._config.max_gpu_per_user
            current_gpu = usage.get("total_gpu", 0)
            if current_gpu + spec.gpu > max_gpu:
                return (
                    False,
                    f"GPU limit would be exceeded. "
                    f"Max: {max_gpu}, Current: {current_gpu} in use, "
                    f"Requested: {spec.gpu}.",
                )

        logger.info(
            f"Quota check passed for user '{user_id}': "
            f"spec={spec.name}, cpu={spec.cpu}, memory={spec.memory}, gpu={spec.gpu}"
        )
        return (True, "")

    def get_usage(self, user_id: str) -> Dict[str, Any]:
        """
        Get current resource usage for a user.

        Counts active pods and sums their resource allocations.
        """
        # Import here to avoid circular imports
        from ..handlers import _active_pods, _find_spec

        user_pods = [p for p in _active_pods.values() if p.user_id == user_id]

        total_memory_mib = 0
        total_cpu_mc = 0
        total_gpu = 0
        active_pods = len(user_pods)

        for pod in user_pods:
            spec = _find_spec(pod.resource_spec_name)
            if spec:
                total_memory_mib += _parse_memory_to_mib(spec.memory)
                total_cpu_mc += _parse_cpu_to_millicores(spec.cpu)
                total_gpu += spec.gpu

        # Format memory for display
        if total_memory_mib >= 1024:
            total_memory_display = f"{total_memory_mib / 1024:.1f}Gi"
        else:
            total_memory_display = f"{total_memory_mib}Mi"

        # Format CPU for display
        total_cpu_display = f"{total_cpu_mc / 1000:.1f}"

        return {
            "active_pods": active_pods,
            "total_memory_mib": total_memory_mib,
            "total_memory": total_memory_display,
            "total_cpu_mc": total_cpu_mc,
            "total_cpu": total_cpu_display,
            "total_gpu": total_gpu,
        }

    def get_limits(self) -> Dict[str, Any]:
        """Get the configured quota limits."""
        return {
            "max_pods": self._config.max_pods_per_user,
            "max_memory": self._config.max_memory_per_user,
            "max_memory_mib": _parse_memory_to_mib(self._config.max_memory_per_user),
            "max_cpu": self._config.max_cpu_per_user,
            "max_cpu_mc": _parse_cpu_to_millicores(self._config.max_cpu_per_user),
            "max_gpu": self._config.max_gpu_per_user,
        }

    def get_quota_summary(self, user_id: str) -> Dict[str, Any]:
        """Get a complete quota summary (limits + usage + remaining)."""
        usage = self.get_usage(user_id)
        limits = self.get_limits()

        return {
            "user_id": user_id,
            "limits": limits,
            "usage": usage,
            "remaining": {
                "pods": max(0, limits["max_pods"] - usage["active_pods"]),
                "memory_mib": max(0, limits["max_memory_mib"] - usage["total_memory_mib"]),
                "cpu_mc": max(0, limits["max_cpu_mc"] - usage["total_cpu_mc"]),
                "gpu": max(0, limits["max_gpu"] - usage["total_gpu"]),
            },
        }
