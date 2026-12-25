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


if __name__ == "__main__":
    unittest.main()
