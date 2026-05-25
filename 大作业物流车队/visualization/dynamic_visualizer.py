"""
Project-local compatibility wrapper for the integrated dynamic visualizer.

The latest unified UI/export flow keeps using `大作业物流车队/` as the
authoritative MARL implementation, but the shared dynamic animation renderer
now lives in the repository root so every module exports the same HTML style.
"""

from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT_VISUALIZER = Path(__file__).resolve().parents[2] / "visualization" / "dynamic_visualizer.py"
if not ROOT_VISUALIZER.exists():
    raise FileNotFoundError(f"Shared dynamic visualizer not found: {ROOT_VISUALIZER}")

spec = spec_from_file_location("_shared_dynamic_visualizer", ROOT_VISUALIZER)
if spec is None or spec.loader is None:
    raise ImportError(f"Unable to load shared dynamic visualizer: {ROOT_VISUALIZER}")

module = module_from_spec(spec)
spec.loader.exec_module(module)

DynamicCityVisualizer = module.DynamicCityVisualizer

__all__ = ["DynamicCityVisualizer"]
