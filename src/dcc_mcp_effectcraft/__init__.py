"""Unpublished EffectCraft adapter candidate."""

from .native import EffectCraftNativeSession

__version__ = "0.1.0.dev0"


def __getattr__(name):
    if name == "EffectCraftMcpServer":
        from .server import EffectCraftMcpServer

        return EffectCraftMcpServer
    raise AttributeError(name)


__all__ = ["EffectCraftNativeSession", "EffectCraftMcpServer", "__version__"]
