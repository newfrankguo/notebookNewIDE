"""
Pod information data model.

Tracks the state of a K8s kernel Pod created for a user.
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional


@dataclass
class PodInfo:
    """
    Information about a kernel Pod running in K8s.

    Attributes:
        pod_name: K8s Pod name
        namespace: K8s namespace where the pod runs
        kernel_id: Unique kernel identifier (matches KernelGateway)
        user_id: User who owns this pod
        phase: Current pod phase (Pending, Running, Succeeded, Failed, Unknown)
        status: Detailed status message
        created_at: ISO timestamp of pod creation
        service_url: Internal ClusterIP service URL for kernel communication
        resource_spec_name: Name of the resource spec used
        image: Container image used
        last_activity: ISO timestamp of last kernel activity (for idle tracking)
    """

    pod_name: str = ""
    namespace: str = ""
    kernel_id: str = ""
    user_id: str = ""
    phase: str = "Pending"
    status: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    service_url: str = ""
    resource_spec_name: str = ""
    image: str = ""
    last_activity: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PodInfo":
        """Create a PodInfo from a dictionary."""
        return cls(
            pod_name=data.get("pod_name", ""),
            namespace=data.get("namespace", ""),
            kernel_id=data.get("kernel_id", ""),
            user_id=data.get("user_id", ""),
            phase=data.get("phase", "Pending"),
            status=data.get("status", ""),
            created_at=data.get("created_at", ""),
            service_url=data.get("service_url", ""),
            resource_spec_name=data.get("resource_spec_name", ""),
            image=data.get("image", ""),
            last_activity=data.get("last_activity", ""),
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)

    @property
    def is_running(self) -> bool:
        """Check if the pod is in Running state."""
        return self.phase == "Running"

    @property
    def is_pending(self) -> bool:
        """Check if the pod is in Pending state."""
        return self.phase == "Pending"

    @property
    def is_failed(self) -> bool:
        """Check if the pod is in a failed state."""
        return self.phase in ("Failed", "Unknown")

    def update_activity(self) -> None:
        """Update the last activity timestamp to now."""
        self.last_activity = datetime.now(timezone.utc).isoformat()

    def get_progress_step(self) -> int:
        """
        Get the current allocation progress step (0-5).

        Steps:
            0: Pending - quota validated, creating resources
            1: PVC created
            2: Pod created
            3: Pod starting (Pulling image, starting container)
            4: Pod running, registering kernel
            5: Kernel registered, ready to connect
        """
        if self.phase == "Pending" and not self.pod_name:
            return 0
        elif self.phase == "Pending" and self.pod_name:
            return 2
        elif self.phase == "Running" and not self.service_url:
            return 3
        elif self.phase == "Running" and self.service_url and not self.kernel_id:
            return 4
        elif self.phase == "Running" and self.kernel_id:
            return 5
        return 0

    def get_progress_message(self) -> str:
        """Get a human-readable progress message."""
        step = self.get_progress_step()
        messages = [
            "Validating quota and creating resources...",
            "Creating persistent storage...",
            "Creating kernel Pod...",
            "Pod starting, pulling image...",
            "Registering kernel with gateway...",
            "Kernel ready!",
        ]
        if 0 <= step < len(messages):
            return messages[step]
        return "Unknown status"

    def __repr__(self) -> str:
        return (
            f"PodInfo(pod_name={self.pod_name!r}, namespace={self.namespace!r}, "
            f"kernel_id={self.kernel_id!r}, phase={self.phase!r}, "
            f"user_id={self.user_id!r})"
        )
