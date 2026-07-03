"""Kernel gateway sub-package for Notebook IDE Backend."""

from .gateway_proxy import KernelGatewayProxy
from .registration import KernelRegistrar

__all__ = [
    "KernelGatewayProxy",
    "KernelRegistrar",
]
