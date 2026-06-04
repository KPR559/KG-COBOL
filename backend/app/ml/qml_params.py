"""Load/save trained QML entangling-layer weights."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from app.config import get_settings

PARAM_VERSION = 2


def params_path() -> Path:
    settings = get_settings()
    if settings.qml_params_path:
        return Path(settings.qml_params_path)
    return Path(__file__).resolve().parents[2] / "data" / "qml_params.npz"


def n_qubits_for_pca() -> int:
    n_comp = get_settings().qml_pca_components
    return max(2, int(np.ceil(np.log2(n_comp))))


def default_entangle_weights(
    n_layers: int | None = None,
    n_qubits: int | None = None,
) -> np.ndarray:
    settings = get_settings()
    layers = n_layers if n_layers is not None else settings.qml_entangle_layers
    wires = n_qubits if n_qubits is not None else n_qubits_for_pca()
    rng = np.random.default_rng(0)
    return rng.uniform(-0.15, 0.15, size=(layers, wires, 3)).astype(float)


def default_params() -> dict[str, np.ndarray]:
    return {
        "entangle_weights": default_entangle_weights(),
        "version": np.array([PARAM_VERSION], dtype=int),
    }


def load_params() -> dict[str, np.ndarray]:
    path = params_path()
    if not path.is_file():
        return default_params()

    data = np.load(path)
    version = int(data["version"][0]) if "version" in data else 1
    if version < PARAM_VERSION or "entangle_weights" not in data:
        return default_params()

    return {
        "entangle_weights": np.asarray(data["entangle_weights"], dtype=float),
        "version": np.array([version], dtype=int),
    }


def save_params(entangle_weights: np.ndarray) -> Path:
    path = params_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        path,
        entangle_weights=np.asarray(entangle_weights, dtype=float),
        version=np.array([PARAM_VERSION], dtype=int),
    )
    return path
