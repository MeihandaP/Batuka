"""
rst_core_dpf.py -- konversi ANSYS .rst menjadi .vtu memakai ansys-dpf-core.

Membutuhkan DPF Server dari instalasi ANSYS (atau DPF Server standalone).
ansys-dpf-core mencari server secara otomatis lewat variabel AWP_ROOT.

Mapping tipe elemen memakai NAMA enum DPF, bukan angka, dan hanya memakai
nama yang tersedia di versi DPF yang terpasang (getattr). Dengan begitu
kode tidak gagal jika sebuah versi tidak punya nama tertentu.
"""

import numpy as np


STRESS_ARRAY_NAME = "von Mises Stress"

UNIT_TO_MPA = {
    "MPa": 1.0,
    "Pa": 1e-6,
    "kPa": 1e-3,
    "GPa": 1e3,
}

SUSPICIOUS_STRESS_MPA = 1e4

# Nama enum DPF -> nama tipe meshio dan jumlah node
VOLUME_TYPES = {
    "Tet10": ("tetra10", 10),
    "Tet4": ("tetra", 4),
    "Hex20": ("hexahedron20", 20),
    "Hex8": ("hexahedron", 8),
    "Wedge15": ("wedge15", 15),
    "Wedge6": ("wedge", 6),
}


class ConversionCancelled(Exception):
    pass


def build_element_mapping(dpf):
    """Mapping nilai enum DPF -> (nama meshio, jumlah node) untuk elemen volume."""
    et = dpf.elements.element_types
    mapping = {}
    for dpf_name, (mesh_name, n_nodes) in VOLUME_TYPES.items():
        value = getattr(et, dpf_name, None)
        if value is not None:
            mapping[value] = (mesh_name, n_nodes)
    return mapping


def convert(rst_path, output_path, time_step, unit_label, log, stop_flag):
    """Jalankan konversi.

    time_step : int (1-based) atau None untuk set terakhir
    unit_label: satuan stress di ANSYS, salah satu kunci UNIT_TO_MPA
    log       : callback(str)
    stop_flag : callback() -> bool
    """
    from ansys.dpf import core as dpf
    import meshio

    if unit_label not in UNIT_TO_MPA:
        raise ValueError(f"Unknown unit: {unit_label}")
    factor = UNIT_TO_MPA[unit_label]

    log(f"Opening file: {rst_path}")
    model = dpf.Model(rst_path)
    mesh = model.metadata.meshed_region

    if time_step is None:
        time_step = model.metadata.time_freq_support.n_sets
    log(f"Result set: {time_step}")

    log("Reading node coordinates...")
    points = np.array(mesh.nodes.coordinates_field.data, dtype=np.float64).reshape(-1, 3)
    node_ids = np.array(mesh.nodes.scoping.ids, dtype=np.int64)
    id_to_local = {int(nid): i for i, nid in enumerate(node_ids)}

    log("Reading elements...")
    type_map = build_element_mapping(dpf)
    if not type_map:
        raise RuntimeError("No volume element type was recognized by DPF.")

    cells_by_type = {}
    n_skipped_nonvolume = 0
    n_bad_nodes = 0
    elements = mesh.elements
    total = len(elements)

    for i in range(total):
        if i % 5000 == 0 and stop_flag():
            raise ConversionCancelled()
        if i % 20000 == 0 and i:
            log(f"  ... element {i}/{total}")

        elem = elements.element_by_index(i)
        entry = type_map.get(elem.type)
        if entry is None:
            n_skipped_nonvolume += 1
            continue

        mesh_name, n_expected = entry
        try:
            local = [id_to_local[int(nid)] for nid in elem.node_ids[:n_expected]]
        except KeyError:
            n_bad_nodes += 1
            continue
        if len(local) != n_expected:
            n_bad_nodes += 1
            continue
        cells_by_type.setdefault(mesh_name, []).append(local)

    if not cells_by_type:
        raise RuntimeError("No volume elements could be mapped.")
    cells = [(name, np.array(lst, dtype=np.int64)) for name, lst in cells_by_type.items()]
    n_elements = sum(len(lst) for lst in cells_by_type.values())
    log(f"Volume elements: {n_elements}   skipped (non-volume): {n_skipped_nonvolume}")
    if n_bad_nodes:
        log(f"Skipped (incomplete nodes): {n_bad_nodes}")

    if stop_flag():
        raise ConversionCancelled()

    log("Reading von Mises stress...")
    stress_result = model.results.stress(time_scoping=time_step)
    field = stress_result.eqv().outputs.fields_container()[0]
    vm_map = dict(zip(np.array(field.scoping.ids).tolist(),
                      np.array(field.data, dtype=np.float64).tolist()))

    stress_raw = np.array([vm_map.get(int(nid), np.nan) for nid in node_ids],
                          dtype=np.float64)
    n_missing = int(np.isnan(stress_raw).sum())
    stress_mpa = np.nan_to_num(stress_raw * factor, nan=0.0)
    if n_missing:
        log(f"[WARNING] {n_missing} nodes without stress value, set to 0.0.")

    s_max = float(np.max(stress_mpa))
    s_med = float(np.median(stress_mpa))
    log(f"Stress (MPa): median={s_med:.4g}, max={s_max:.4g}")

    if stop_flag():
        raise ConversionCancelled()

    log("Writing .vtu file...")
    meshio.write(output_path, meshio.Mesh(
        points=points,
        cells=cells,
        point_data={STRESS_ARRAY_NAME: stress_mpa},
    ))
    log(f"Done: {output_path}")

    return {
        "n_nodes": len(points),
        "n_elements": n_elements,
        "n_skipped_2d": n_skipped_nonvolume,
        "n_missing_stress": n_missing,
        "stress_max_mpa": s_max,
    }
