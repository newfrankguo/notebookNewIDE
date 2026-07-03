"""
Resource specification data model.

Represents a predefined resource configuration that users can select
when allocating a K8s kernel Pod (CPU, memory, GPU, image).
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, Optional


@dataclass
class ResourceSpec:
    """
    A resource specification for a kernel Pod.

    Attributes:
        name: Unique identifier (e.g., 'small', 'medium', 'gpu')
        display_name: Human-readable name shown in UI
        cpu: CPU limit string (e.g., '1', '2', '4')
        memory: Memory limit string (e.g., '2Gi', '8Gi')
        gpu: Number of GPUs to request
        image: Container image to use
        description: Short description of the spec
    """

    name: str = ""
    display_name: str = ""
    cpu: str = "1"
    memory: str = "2Gi"
    gpu: int = 0
    image: str = "base-notebook:latest"
    description: str = ""

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ResourceSpec":
        """Create a ResourceSpec from a dictionary."""
        return cls(
            name=data.get("name", ""),
            display_name=data.get("display_name", ""),
            cpu=str(data.get("cpu", "1")),
            memory=data.get("memory", "2Gi"),
            gpu=int(data.get("gpu", 0)),
            image=data.get("image", "base-notebook:latest"),
            description=data.get("description", ""),
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)

    def to_k8s_resources(self) -> Dict[str, Any]:
        """
        Convert to K8s resource requirements format.

        Returns a dict with 'requests' and 'limits' suitable for
        a Pod's container resources field.
        """
        resources: Dict[str, Any] = {
            "requests": {
                "cpu": self.cpu,
                "memory": self.memory,
            },
            "limits": {
                "cpu": self.cpu,
                "memory": self.memory,
            },
        }

        if self.gpu > 0:
            gpu_key = "nvidia.com/gpu"
            resources["requests"][gpu_key] = str(self.gpu)
            resources["limits"][gpu_key] = str(self.gpu)

        return resources

    def validate(self) -> Optional[str]:
        """
        Validate the resource spec.
        Returns an error message string if invalid, None if valid.
        """
        if not self.name:
            return "Resource spec name is required"
        if not self.cpu:
            return "CPU is required"
        if not self.memory:
            return "Memory is required"
        if not self.image:
            return "Image is required"
        if self.gpu < 0:
            return "GPU count cannot be negative"
        return None

    def __repr__(self) -> str:
        return (
            f"ResourceSpec(name={self.name!r}, cpu={self.cpu!r}, "
            f"memory={self.memory!r}, gpu={self.gpu}, image={self.image!r})"
        )
