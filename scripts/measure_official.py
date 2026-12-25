# -*- coding: utf-8 -*-
"""게임이 바뀌었을 때 공식 원본을 다시 재서 spec.json과 비교한다. 뽑아 둔 그림 폴더만 읽는다(게임 파일은 안 건드림).
  python -X utf8 measure_official.py <BigBoss###Big.png·Zenkov_Collection_*NonBG.png 가 든 폴더>
그림은 각자 자기 게임 파일에서 AnimeStudio 같은 도구로 뽑는다(Texture2D). 뽑은 그림은 배포하지 않는다."""
import re, sys, warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from studio import SPEC, boss_bg

warnings.simplefilter("ignore", RuntimeWarning)


def boss(p):
    im = Image.open(p).convert("RGB")
    if im.size != (4096, 2048): return None
    a = np.asarray(im).astype(float); f = np.stack([a[i // 16 * 256:i // 16 * 256 + 256, i % 16 * 256:i % 16 * 256 + 256] for i in range(0, 128, 8)]); f = f[f[:, -1].max((1, 2)) > 40]
    if not len(f): return None
    e = np.concatenate([f[:, :, :4], f[:, :, -4:]], 2); return np.array([np.median(e[:, y].reshape(-1, 3), 0) for y in (64, 100, 128, 160, 192, 224, 250)])


def treasure(p):
    im = Image.open(p).convert("RGBA")
    if im.size != (2048, 2048): return None
    a = np.asarray(im.crop((0, 1792, 256, 2048))).astype(int); m = a[..., 3] > 128
    if m.sum() < 3000: return None
    y, x = np.nonzero(m); d = nd.distance_transform_edt(m); l = a[..., :3].max(-1); dk = [(l[m & (d > i) & (d <= i + 1)] < 60).mean() for i in range(14)]
    k = next((i for i, q in enumerate(dk) if q < .5), 14); v = l[m & (d > 7)]
    return [k + (dk[k] if k < 14 else 0) if np.mean(dk[8:]) < .35 else np.nan, max(np.ptp(x), np.ptp(y)) / 256, m.mean(), *np.percentile(v, [2, 10, 25, 50, 75, 90])]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); R = Path(sys.argv[1]); u = lambda g: list({p.name: p for p in sorted(R.rglob(g))}.values())
    with ThreadPoolExecutor(6) as ex:
        for rank, g in (("red", "BigBoss*Big.png"), ("purple", "SmallBoss*Big.png")):
            b = [x for x in ex.map(boss, [p for p in u(g) if re.fullmatch(r"(Big|Small)Boss\d+Big", p.stem)]) if x is not None]
            if not b: print("보스 재료 그림이 없다:", g); continue
            w = (boss_bg(256, rank) * 255)[[64, 100, 128, 160, 192, 224, 250], 0]; q = np.nanmedian(b, 0); print(f"보스 바탕 {rank}: {len(b)}종, 규격과 최대 차이 {np.nanmax(np.abs(q - w)):.0f}/255")
        t = [x for x in ex.map(treasure, u("Zenkov_Collection_*NonBG.png")) if x]
    if not t: sys.exit("귀중품 그림이 없다")
    T = SPEC["treasure"]; q = np.nanmedian(np.array(t), 0); print(f"귀중품 {len(t)}종: 외곽선 {q[0]:.2f} (합격 {T['range']['outline']}) · 긴 변 {q[1]:.3f} ({T['long_side']}) · 면적 {q[2]:.2f} · 명암 {q[3:].round().astype(int).tolist()} ({T['tone']})")
