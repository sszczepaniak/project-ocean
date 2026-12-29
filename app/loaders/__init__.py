"""
Pure-Python 3.9 stdlib domain loaders for Project Ocean:
- ceti: Project CETI whale vocalization, coda phonology, coarticulation, and hardware/ingest metadata.
- bioacoustics: PAMGuard WAV catalog/analysis, PGDF binary chunk scanner, ML detections, CalCOFI stations.
- robotics: Stonefish worlds, objects, robots, semantic classes, materials, OBJ/STL meshes, Awesome catalog.
"""

import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(APP_DIR)
REPOS_DIR = os.path.join(PROJECT_ROOT, "repos")


def safe_subpath(base_dir, rel_or_abs_path):
    """Return normalized path guaranteed to reside inside base_dir, or None."""
    abs_base = os.path.abspath(base_dir)
    candidate = os.path.normpath(
        rel_or_abs_path if os.path.isabs(rel_or_abs_path) else os.path.join(abs_base, rel_or_abs_path)
    )
    try:
        if os.path.commonpath([abs_base, candidate]) != abs_base:
            return None
    except ValueError:
        return None
    return candidate
