"""Independent panel configurations and consistency checks for shared axes."""
from dataclasses import replace
from .engine import PlotConfig


def panel_config(index, defaults, overrides):
    values = overrides.get(index)
    return defaults if values is None else replace(PlotConfig(**values), figsize=defaults.figsize)


def validate_shared_axes(configs, share_x=False, share_y=False):
    for axis, enabled in (("x", share_x), ("y", share_y)):
        if not enabled or not configs:
            continue
        signatures = {(getattr(config, axis + "scale"),
                       tuple(getattr(config, axis + "lim")) if getattr(config, axis + "lim") is not None else None)
                      for config in configs}
        if len(signatures) > 1:
            raise ValueError(f"Shared {axis.upper()} requires matching limits and scales in every populated panel. "
                             f"Disable Share {axis.upper()} or align the panel settings.")
