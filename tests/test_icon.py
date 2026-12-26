# -*- coding: utf-8 -*-
"""게임 파일 없이 도는 시험: 상자 하나로 ini·버퍼를 만들어 끝까지 돌리고, 두 번 돌린 결과가 바이트까지 같은지 본다.
  python -X utf8 -m unittest discover -s tests"""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
import numpy as np
from PIL import Image

S = Path(__file__).resolve().parents[1] / "scripts"


def box_mod(d, shift):
    c = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], "f4") * [.1, .06, .08]
    f = [(0, 1, 5, 4, (0, -1, 0)), (1, 2, 6, 5, (1, 0, 0)), (2, 3, 7, 6, (0, 1, 0)), (3, 0, 4, 7, (-1, 0, 0)), (4, 5, 6, 7, (0, 0, 1)), (3, 2, 1, 0, (0, 0, -1))]
    P, T, I = [], [], []
    for x in (0, shift):                                # 상자 둘: 하나는 늘 보이고 하나는 hat = 1에서만
        for q in f:
            b = len(P); P += [[*(c[k] + [x, 0, 1]), *q[4], 1, 0, 0, 1] for k in q[:4]]; T += [(0, 0), (1, 0), (1, 1), (0, 1)]; I += [b, b + 1, b + 2, b, b + 2, b + 3]
    np.array(P, "<f4").tofile(d / "BoxPosition.buf"); t = np.zeros((len(T), 20), np.uint8); t[:, 4:8] = np.array(T, "<f2").view(np.uint8).reshape(-1, 4); t.tofile(d / "BoxTexcoord.buf")
    np.array(I, "<u4").tofile(d / "Box.ib"); np.zeros(8, "u1").tofile(d / "BoxBlend.buf")
    a = np.zeros((64, 64, 3), np.uint8); a[:] = (200, 120, 60); a[16:48, 16:48] = (60, 120, 200); Image.fromarray(a).save(d / "Diffuse.png")
    (d / "Mod.ini").write_text("""[Constants]
global persist $hat = 0
[TextureOverrideBox]
hash = 00000000
ib = ResourceBoxIB
ps-t3 = ResourceBoxDiffuse
drawindexed = 36, 0, 0
if $hat == 1
    drawindexed = 36, 36, 0
endif
[ResourceBoxPosition]
type = Buffer
stride = 40
filename = BoxPosition.buf
[ResourceBoxBlend]
type = Buffer
stride = 32
filename = BoxBlend.buf
[ResourceBoxTexcoord]
type = Buffer
stride = 20
filename = BoxTexcoord.buf
[ResourceBoxIB]
type = Buffer
format = DXGI_FORMAT_R32_UINT
filename = Box.ib
[ResourceBoxDiffuse]
filename = Diffuse.png
""", "utf-8")


class T(unittest.TestCase):
    def test_make_twice(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); box_mod(d, .5); got = []
            for n in "ab":
                (d / f"{n}.json").write_text(json.dumps(dict(ini="Mod.ini", out=n, values={"hat": [0, 1]}, icons=[dict(name="box", toggle="hat", value=1)])), "utf-8")
                r = subprocess.run([sys.executable, "-X", "utf8", S / "item_icon.py", "make", d / f"{n}.json", "--style", "both", "--still"], capture_output=True, text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr); got.append({p.name: p.read_bytes() for p in sorted((d / n).glob("*.png"))})
            self.assertEqual(len(got[0]), 3); self.assertEqual(got[0], got[1])

    def test_full_loop(self):
        sys.path.insert(0, str(S)); import item_icon as ii
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); box_mod(d, .5); it = dict(name="box", toggle="hat", value=1)
            for sty, n in (("treasure", 64), ("boss", 120)):
                _, v, _ = ii.one((str(d / "Mod.ini"), str(d), dict(values={"hat": [0, 1]}), it, sty, 128, False, False)); self.assertEqual(v["불합격"], []); self.assertEqual(len(ii.untile(d / f"box_{sty}.png", 128, ii.COL[sty])), n)

    def test_deferred_ib_gets_its_own_vertices(self):
        """본체 ib를 다리 구역의 지연 드로우가 먼저 그려도 본체 정점과 짝지어야 한다."""
        sys.path.insert(0, str(S)); import item_icon as ii
        for own, vb in ((True, ""), (False, "vb1 = ResourceBoxTexcoord\n")):        # 본체 구역이 직접 적은 ib / 직접 바꿔 끼운 vb
            with tempfile.TemporaryDirectory() as t:
                d = Path(t); box_mod(d, .5); x = np.fromfile(d / "Box.ib", "<u4"); x.tofile(d / "Split.ib"); x.tofile(d / "Leg.ib"); rng = np.random.default_rng(1)
                p = np.fromfile(d / "BoxPosition.buf", "<f4").reshape(-1, 10); q = np.vstack([p, p]); q[:, :3] = rng.random((len(q), 3)); q.tofile(d / "LegPosition.buf"); np.zeros((len(q), 20), "u1").tofile(d / "LegTexcoord.buf")
                m = (d / "Mod.ini").read_text("utf-8"); m = m.replace("[TextureOverrideBox]", "[TextureOverrideLegA]\nib = ResourceLegIB\ndrawindexed = 36, 0, 0\nrun = CommandListDeferred\n[CommandListDeferred]\n" + vb + "ib = ResourceSplitIB\ndrawindexed = 36, 36, 0\n[TextureOverrideBox]")
                if own: m = m.replace("[ResourceBoxPosition]", "ib = ResourceSplitIB\ndrawindexed = 36, 0, 0\n[ResourceBoxPosition]")
                for n, k, e in (("LegPosition", "stride = 40", "buf"), ("LegTexcoord", "stride = 20", "buf"), ("LegIB", "format = DXGI_FORMAT_R32_UINT", "ib"), ("SplitIB", "format = DXGI_FORMAT_R32_UINT", "ib")): m += f"[Resource{n}]\ntype = Buffer\n{k}\nfilename = {n.removesuffix('IB')}.{e}\n"
                (d / "Mod.ini").write_text(m, "utf-8"); M = ii.Mod(d / "Mod.ini"); self.assertIs(M.comp["resourcesplitib"], M.name["box"]); self.assertIs(M.comp["resourcelegib"], M.name["leg"])

    def test_focus_moves_only_the_camera(self):
        sys.path.insert(0, str(S)); import item_icon as ii, studio
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); box_mod(d, .5); M = ii.Mod(d / "Mod.ini"); tex = M.texture(d / "Diffuse.png"); a, b = M.tris("resourceboxib", 0, 36), M.tris("resourceboxib", 36, 36); b[:, :3] = b[:, :3] * .3
            n = lambda p: sum(len(v) for v, _ in p.g); far, near = studio.Part([(a, tex), (b, tex)], 0, "no"), studio.Part([(a, tex), (b, tex)], 0, "no", "major"); self.assertEqual(n(far), n(near)); self.assertTrue(np.allclose(near.c, (a[:, :3].min(0) + a[:, :3].max(0)) / 2))
            st = studio.Studio(128); got = []
            for p in (far, near): st.load(p); got.append((studio.treasure(st, p, "none", False, True, [36])[0][..., 3] > 128).mean())
            self.assertGreater(got[1], got[0] * 1.5)
            with self.assertRaises(SystemExit): studio.Part([(a, tex)], 0, "no", {"z": [50, 60]})
            with self.assertRaises(SystemExit): studio.Part([(a, tex)], 0, "no", {"높이": [0, 1]})
            l, r, mid = (a + np.array([x, 0, 0, 0, 0, 0, 0, 0], "f4") for x in (-.3, .3, 0)); q = studio.Part([(l, tex), (r, tex), (mid, tex)], 0, "one"); self.assertEqual(n(q), 72); self.assertGreater(q.p[:, 0].min(), -.11)


if __name__ == "__main__":
    unittest.main()
