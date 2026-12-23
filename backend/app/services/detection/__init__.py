"""Pedestrian obstruction detection pipeline (Phase 4).

Modules:
- ``classes``: target obstruction classes and the model-label mapping.
- ``preprocess``: image validation and OpenCV preprocessing.
- ``model``: YOLO detector wrapper with the Ultralytics runtime.
- ``serialization``: API response builders for stored analyses.
- ``analysis``: orchestration, storage and capabilities.

This package file is intentionally light. Import the submodule you need so
that importing one part (for example ``serialization``) does not load OpenCV
or PyTorch.
"""
