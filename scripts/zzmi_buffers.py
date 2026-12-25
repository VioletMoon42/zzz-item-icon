# -*- coding: utf-8 -*-
"""Read ZZMI mod vertex / index buffers into numpy arrays (pure Python + numpy, read-only).

Layouts (ZZMI body-type export; checked on real mods 2026-12):
  Position.buf  stride 40 : POSITION float32 x3, NORMAL float32 x3, TANGENT float32 x4
  Texcoord.buf  stride 20+: COLOR uint8 x4 @0, TEXCOORD (uv0) float16 x2 @4, TEXCOORD1 float32 x2 @8, rest ignored
  Blend.buf     stride 32 : weights float32 x4, indices uint32 x4   (not needed for a rest-pose preview)
  *.ib          R32_UINT (or R16_UINT) triangle list
A different Texcoord layout can be given as {"color": 0, "uv0": [4, "f2"], "uv1": [8, "f4"]} (offset, numpy type; null = absent).
Always look at the "check" block (uv range, winding agreement): a wrong layout shows up there.

  python -X utf8 zzmi_buffers.py <mod.ini> [--component Body]
"""
import argparse
import json
import os
import sys

import numpy as np

DEFAULT_LAYOUT = {"color": 0, "uv0": [4, "f2"], "uv1": [8, "f4"]}


def read_position(path, stride=40):
    a = np.fromfile(path, np.float32)
    n = stride // 4
    if stride % 4 or a.size % n:
        raise ValueError("Position buffer size does not fit stride %s: %s" % (stride, path))
    a = a.reshape(-1, n)
    return a[:, 0:3].astype(np.float64), a[:, 3:6].astype(np.float64)


def read_texcoord(path, stride, layout=None):
    lay = dict(DEFAULT_LAYOUT)
    lay.update(layout or {})
    raw = np.fromfile(path, np.uint8)
    if raw.size % stride:
        raise ValueError("Texcoord buffer size does not fit stride %s: %s" % (stride, path))
    t = raw.reshape(-1, stride)
    out = {"col": None, "uv0": None, "uv1": None}
    if lay.get("color") is not None and stride >= lay["color"] + 4:
        out["col"] = t[:, lay["color"]:lay["color"] + 4].astype(np.float32) / 255.0
    for key in ("uv0", "uv1"):
        spec = lay.get(key)
        if not spec:
            continue
        off, dt = spec
        size = np.dtype(dt).itemsize * 2
        if stride < off + size:
            continue
        out[key] = t[:, off:off + size].copy().view(np.dtype(dt)).reshape(-1, 2).astype(np.float32)
    return out


def read_ib(path, fmt="DXGI_FORMAT_R32_UINT"):
    dt = np.uint16 if "R16" in (fmt or "").upper() else np.uint32
    return np.fromfile(path, dt).astype(np.int64)


def clean_tris(ib, first, count):
    """Index range -> (n,3) triangles without degenerate ones (parts cut out of a range leave 0,0,0 triangles)."""
    if count is None:
        first, count = 0, len(ib)
    t = ib[first:first + (count // 3) * 3].reshape(-1, 3)
    return t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]


def winding_agreement(pos, nrm, tris):
    """Share of triangles whose face normal points the same way as the vertex normals (0..1)."""
    if len(tris) == 0:
        return 1.0
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    fn = np.cross(b - a, c - a)
    vn = nrm[tris].sum(1)
    return float(np.mean((fn * vn).sum(1) > 0))


def orient(pos, nrm, tris):
    """Triangles wound so that Blender front faces follow the buffer normals (majority vote per range)."""
    return tris if winding_agreement(pos, nrm, tris) > 0.5 else tris[:, ::-1].copy()


def load_component(ini, comp, flip_x=True, layout=None):
    """ini: zzmi_ini.Ini, comp: dict(position=, texcoord=, ib=[...]) with Resource names.
    flip_x: mod buffers are in dump coordinates; the game FBX imported at x100 is x-mirrored against them."""
    bufs = {k.lower(): v for k, v in ini.buffers().items()}

    def buf(name):
        b = bufs.get((name or "").lower())
        if b is None:
            raise KeyError("Buffer resource not found in ini: %s" % name)
        if not os.path.isfile(b["file"]):
            raise FileNotFoundError(b["file"])
        return b
    pb = buf(comp["position"])
    P, N = read_position(pb["file"], pb["stride"] or 40)
    S = np.array([-1.0, 1.0, 1.0]) if flip_x else np.ones(3)
    D = dict(P=P * S, N=N * S, col=None, uv0=None, uv1=None, ib={}, n=len(P), flip_x=bool(flip_x))
    if comp.get("texcoord"):
        tb = buf(comp["texcoord"])
        D.update(read_texcoord(tb["file"], tb["stride"] or 20, layout))
        if D["uv0"] is not None and len(D["uv0"]) != len(P):
            raise ValueError("Texcoord vertex count %d != Position vertex count %d" % (len(D["uv0"]), len(P)))
    for name in comp.get("ib") or []:
        b = buf(name)
        D["ib"][name.lower()] = read_ib(b["file"], b["format"])
    return D


def check(D):
    rep = dict(vertices=D["n"], bounds=[D["P"].min(0).round(4).tolist(), D["P"].max(0).round(4).tolist()], ib={})
    if D["uv0"] is not None:
        rep["uv0_range"] = [float(D["uv0"].min()), float(D["uv0"].max())]
    if D["uv1"] is not None:
        rep["uv1_range"] = [float(D["uv1"].min()), float(D["uv1"].max())]
    if D["col"] is not None:
        rep["color_mean"] = D["col"].mean(0).round(3).tolist()
    for name, ib in D["ib"].items():
        t = clean_tris(ib, 0, None)
        rep["ib"][name] = dict(indices=int(len(ib)), max_index=int(ib.max()) if len(ib) else -1,
                               degenerate=int(len(ib) // 3 - len(t)),
                               winding_agreement=round(winding_agreement(D["P"], D["N"], t), 4))
    return rep


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import zzmi_ini
    ap = argparse.ArgumentParser(description="Check a ZZMI mod's buffers can be read for preview rendering (read-only)")
    ap.add_argument("ini")
    ap.add_argument("--component", help="only this component (name from 'zzmi_ini.py components')")
    ap.add_argument("--no-flip-x", action="store_true")
    a = ap.parse_args()
    ini = zzmi_ini.Ini(a.ini)
    out = {}
    for name, comp in ini.components().items():
        if a.component and name.lower() != a.component.lower():
            continue
        try:
            out[name] = check(load_component(ini, comp, flip_x=not a.no_flip_x))
        except Exception as e:   # noqa: BLE001 - report per component
            out[name] = dict(error="%s: %s" % (type(e).__name__, e))
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
