"""
src/adapters package

Exports adapter interface and factory.
"""

from .base import RTLSAdapter, get_adapter

__all__ = [
    "RTLSAdapter",
    "get_adapter",
]