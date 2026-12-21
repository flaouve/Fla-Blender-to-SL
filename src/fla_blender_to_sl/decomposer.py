"""Budget-capped deterministic PCA-OBB decomposer for complex meshes."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fla_blender_to_sl.classifier import classify_mesh
from fla_blender_to_sl.ir import MaterialInfo, MeshData
from fla_blender_to_sl.schema import PrimitiveType
from fla_blender_to_sl.transforms import MIN_SCALE


def _connected_face_components(faces: np.ndarray, num_vertices: int) -> list[np.ndarray]:
    """Find vertex-connected face components using pure-Python Union-Find (no scipy/networkx)."""
    parent = list(range(num_vertices))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for face in faces:
        v0 = int(face[0])
        for v in face[1:]:
            union(v0, int(v))

    groups: dict[int, list[int]] = {}
    for face_idx, face in enumerate(faces):
        root = find(int(face[0]))
        groups.setdefault(root, []).append(face_idx)

    return [faces[indices] for indices in groups.values()]


@dataclass(frozen=True)
class DecomposedPart:
    """Single oriented primitive box produced by complex mesh decomposition."""

    primitive_type: PrimitiveType
    center_blender: np.ndarray
    rotation_blender_3x3: np.ndarray
    extents_blender: np.ndarray


def _fit_obb(points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Fit a right-handed PCA oriented bounding box to a 3D point set."""
    pts = np.asarray(points, dtype=float)
    if len(pts) == 0:
        return np.zeros(3, dtype=float), np.eye(3, dtype=float), np.full(3, MIN_SCALE, dtype=float), MIN_SCALE ** 3

    mean = pts.mean(axis=0)
    centered = pts - mean
    if len(pts) >= 3:
        cov = (centered.T @ centered) / float(len(pts))
        eigvals, eigvecs = np.linalg.eigh(cov)
        order = np.argsort(eigvals)[::-1]
        axes = eigvecs[:, order].copy()
        if np.linalg.det(axes) < 0.0:
            axes[:, 2] *= -1.0
    else:
        axes = np.eye(3, dtype=float)

    proj = pts @ axes
    p_min = proj.min(axis=0)
    p_max = proj.max(axis=0)
    extents = np.maximum(p_max - p_min, MIN_SCALE)
    center_local = 0.5 * (p_min + p_max)
    center_world = axes @ center_local
    volume = float(extents[0] * extents[1] * extents[2])
    return center_world, axes, extents, volume


@dataclass
class _Cluster:
    vertices: np.ndarray
    faces: np.ndarray
    center: np.ndarray
    axes: np.ndarray
    extents: np.ndarray
    volume: float
    splittable: bool = True


def _make_cluster(vertices: np.ndarray, faces: np.ndarray) -> _Cluster:
    if len(faces) > 0:
        pts = vertices[np.unique(faces.reshape(-1))]
    else:
        pts = vertices
    center, axes, extents, volume = _fit_obb(pts)
    return _Cluster(
        vertices=vertices,
        faces=faces,
        center=center,
        axes=axes,
        extents=extents,
        volume=volume,
        splittable=len(faces) >= 2,
    )


def _fit_cluster_primitive(cluster: _Cluster) -> DecomposedPart:
    """Classify a cluster into the best-matching primitive (reusing classify_mesh) with Z as height axis."""
    if len(cluster.faces) == 0:
        return DecomposedPart(
            primitive_type=PrimitiveType.CUBE,
            center_blender=cluster.center,
            rotation_blender_3x3=cluster.axes,
            extents_blender=cluster.extents,
        )

    unique_idx, inv = np.unique(cluster.faces.reshape(-1), return_inverse=True)
    local_verts = cluster.vertices[unique_idx]
    local_faces = inv.reshape(cluster.faces.shape)
    dummy_mat = MaterialInfo(name="Cluster", base_color_linear=(1.0, 1.0, 1.0, 1.0))

    # Try cyclic axis permutations so the shape's height axis (e.g. cylinder/cone/capsule) can align to local Z.
    # Also try world identity axes first so axis-aligned shapes keep clean (0, 0, 0) rotations.
    candidate_frames: list[np.ndarray] = [
        np.eye(3, dtype=float),
        cluster.axes,
        cluster.axes[:, [1, 2, 0]],
        cluster.axes[:, [2, 0, 1]],
    ]
    best_part: DecomposedPart | None = None
    best_confidence = -1.0

    for raw_frame in candidate_frames:
        frame = raw_frame.copy()
        if np.linalg.det(frame) < 0.0:
            frame[:, 0] *= -1.0
        pts_local = (local_verts - cluster.center) @ frame
        res = classify_mesh(MeshData(pts_local, local_faces, dummy_mat))
        if not res.is_complex and res.primitive_type is not None and res.confidence > best_confidence:
            p_min = pts_local.min(axis=0)
            p_max = pts_local.max(axis=0)
            extents = np.maximum(p_max - p_min, MIN_SCALE)
            center_local = 0.5 * (p_min + p_max)
            center_world = cluster.center + frame @ center_local
            best_part = DecomposedPart(
                primitive_type=res.primitive_type,
                center_blender=center_world,
                rotation_blender_3x3=frame,
                extents_blender=extents,
            )
            best_confidence = res.confidence

    if best_part is not None:
        return best_part

    return DecomposedPart(
        primitive_type=PrimitiveType.CUBE,
        center_blender=cluster.center,
        rotation_blender_3x3=cluster.axes,
        extents_blender=cluster.extents,
    )


def decompose_complex_mesh(
    mesh: MeshData,
    max_primitives: int = 16,
    min_improvement: float = 0.08,
) -> list[DecomposedPart]:
    """Approximate a complex mesh with 1..max_primitives oriented primitive shapes."""
    budget = max(1, int(max_primitives))
    vertices = np.asarray(mesh.vertices, dtype=float)
    faces = np.asarray(mesh.faces, dtype=int)

    if vertices.ndim != 2 or vertices.shape[0] == 0 or vertices.shape[1] != 3:
        return []

    clusters: list[_Cluster] = []
    if len(faces) > 0:
        components = _connected_face_components(faces, len(vertices))
        if 1 <= len(components) <= budget:
            for comp_faces in components:
                clusters.append(_make_cluster(vertices, comp_faces))
        else:
            clusters.append(_make_cluster(vertices, faces))
    else:
        clusters.append(_make_cluster(vertices, faces))

    while len(clusters) < budget:
        candidates = [idx for idx, c in enumerate(clusters) if c.splittable and len(c.faces) >= 2]
        if not candidates:
            break

        best_idx = max(candidates, key=lambda idx: clusters[idx].volume)
        parent = clusters[best_idx]

        face_centroids = parent.vertices[parent.faces].mean(axis=1)
        principal_axis = parent.axes[:, 0]
        projections = face_centroids @ principal_axis
        median = float(np.median(projections))

        left_mask = projections <= median
        right_mask = ~left_mask
        if not np.any(left_mask) or not np.any(right_mask):
            order = np.argsort(projections)
            mid = len(order) // 2
            left_faces = parent.faces[order[:mid]]
            right_faces = parent.faces[order[mid:]]
        else:
            left_faces = parent.faces[left_mask]
            right_faces = parent.faces[right_mask]

        if len(left_faces) == 0 or len(right_faces) == 0:
            parent.splittable = False
            continue

        left_cluster = _make_cluster(parent.vertices, left_faces)
        right_cluster = _make_cluster(parent.vertices, right_faces)

        if (left_cluster.volume + right_cluster.volume) < parent.volume * (1.0 - min_improvement):
            clusters.pop(best_idx)
            clusters.append(left_cluster)
            clusters.append(right_cluster)
        else:
            parent.splittable = False

    return [_fit_cluster_primitive(c) for c in clusters]
