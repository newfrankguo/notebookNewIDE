"""Data models sub-package for Notebook IDE Backend."""

from .resource_spec import ResourceSpec
from .pod_info import PodInfo

__all__ = [
    "ResourceSpec",
    "PodInfo",
]
