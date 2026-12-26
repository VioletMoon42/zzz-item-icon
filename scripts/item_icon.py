# -*- coding: utf-8 -*-
"""젠존제 공식 규격 아이콘 만들기. 각도·빛·색·외곽선은 studio.py가 정한다. 여기서 정하는 것은 "무슨 부품인가"뿐이다.

  python -X utf8 item_icon.py make  job.json [--style treasure|boss|both] [--size 256] [--only 이름 ...] [--still]
  python -X utf8 item_icon.py draws mod.ini --set hair=2          부품 구간 찾기(그리는 구간 목록)

출력: <out>/<이름>_<스타일>.png(장면 바둑판), _still.png(대표 한 장), .mp4(--video), sheet.png, report.json"""
import argparse, json, re, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
Image.MAX_IMAGE_PIXELS = None
import zzmi_buffers as zb, zzmi_ini
from studio import SPEC, Part, Studio, boss, treasure, boss_bg

COL = {"treasure": 8, "boss": 16}
REP = {"treasure": 36, "boss": 0}                      # 대표 한 장(공식에서 물건 정면이 가장 잘 보이는 장면)


def read_mod(path):
    """ini 하나 + 같은 폴더 아래의 다른 ini에 있는 리소스·커맨드 목록까지 합친다. CustomShader 안의 그리기도 따라간다."""
    I = zzmi_ini.Ini(str(path)); base = Path(I.dir)
    for f in sorted(base.rglob("*.ini")):
        if f.name.lower().startswith("disabled") or f.resolve() == Path(I.path).resolve() or any(q.lower().startswith("disabled") for q in f.relative_to(base).parts): continue
        try: X = zzmi_ini.Ini(str(f))
        except OSError: continue
        for k in X.order:
            if k in I.sections or not k.startswith(("resource", "commandlist", "customshader")): continue
            I.sections[k] = [(n, re.sub(r"(?i)^(filename\s*=\s*)(.+)$", lambda m: m[1] + str(f.parent / m[2].strip()), t)) for n, t in X.sections[k]]; I.names[k] = X.names[k]; I.order.append(k)
    for k in list(I.order):
        if k.startswith("customshader"): I.sections["commandlist_" + k] = I.sections[k]
        I.sections[k] = [(n, re.sub(r"@[\w\-\\.\[\]]+", "1", re.sub(r"(?i)^run\s*=\s*(customshader\w+)$", r"run = commandlist_\1", t))) for n, t in I.sections[k]]
        if k.startswith("customshader"): I.sections["commandlist_" + k] = I.sections[k]
    return I


class Mod:
    """모드 폴더 하나. 토글 상태에서 그려지는 구간을 부품으로 꺼낸다. 읽기만 한다."""

    def __init__(s, ini):
        s.ini = read_mod(ini); s.comp = {}; s.tex = {}
        for n, c in s.ini.components().items():
            try: d = zb.load_component(s.ini, c)
            except (KeyError, FileNotFoundError, ValueError): continue
            for ib in d["ib"]: s.comp[ib] = d
            s.name = getattr(s, "name", {}); s.name[n.lower()] = d
        s.bufs = {k.lower(): v for k, v in s.ini.buffers().items()}
        s.match()
        if not s.comp: raise SystemExit(f"메시를 못 읽었다: {ini} (버퍼 파일이 같은 폴더에 있어야 한다)")

    def match(s):
        """이름이 안 맞는 ib의 정점 버퍼 짝을 찾는다. 지연 드로우는 남의 구역(LegsA)에서 본체 ib를 그리므로 처음 만난 구역을 믿지 않는다.
        순서: 그리기 직전에 직접 바꿔 끼운 vb > ib를 직접 적은 구역 > 커맨드 목록을 부른 구역. 같은 순위면 삼각형이 덜 늘어지는 쪽."""
        vb = {v.lower(): n.lower() for n, c in s.ini.components().items() for v in (c["position"], c["texcoord"], c["blend"]) if v}; C = {}
        for d in s.ini.evaluate(all_branches=True)["draws"]:
            ib = (d["ib"] or "").lower(); b = s.bufs.get(ib)
            if ib in s.comp or not b or not Path(b["file"]).is_file(): continue
            n = vb.get(zzmi_ini.norm_res(d["vb"] or "")); r = 0
            if n not in s.name: n = max((q for q in s.name if q in d["section"].lower()), key=len, default=None); r = 1 if d["own"] else 2
            if n: C.setdefault(ib, {}); C[ib][n] = min(r, C[ib].get(n, 9))
        for ib, c in C.items():
            b = s.bufs[ib]; x = zb.read_ib(b["file"], b["format"]); t = zb.clean_tris(x, 0, None); c = {n: r for n, r in c.items() if len(t) and x.max() < s.name[n]["n"]}
            if c: q = s.name[min(c, key=lambda n: (c[n], float(np.ptp(s.name[n]["P"][t], 1).max(1).mean())))]; q["ib"][ib] = x; s.comp[ib] = q

    def draws(s, state):
        out = {}
        for d in s.ini.evaluate({"ps": 1, **state})["draws"]:
            if d["ib"] and d["ib"].lower() in s.comp: out.setdefault(zzmi_ini.range_key(d), d)
        return out

    def texture(s, path):
        path = str(path)
        if path not in s.tex:
            try: a = np.asarray(Image.open(path).convert("RGB"))       # BC1~BC7 DDS도 Pillow가 그대로 읽는다
            except (OSError, NotImplementedError) as e: raise SystemExit(f"텍스처를 못 읽었다: {path} ({e}). PNG로 바꿔 작업표의 texture에 적는다.")
            while a.shape[0] > 4096: a = a[::2, ::2]
            s.tex[path] = np.ascontiguousarray(a[..., :3])
        return s.tex[path]

    def tris(s, ib, first, count):
        d = s.comp[ib]; t = zb.clean_tris(d["ib"][ib], first, count); i = t.ravel(); uv = d["uv0"][i] if d["uv0"] is not None else np.zeros((len(i), 2))
        return np.hstack([d["P"][i], d["N"][i], uv]).astype("f4")


def pick(mod, it, job):
    """아이콘 하나의 삼각형 묶음. 우선순위: ranges(직접 적은 구간) > toggle(그 값에서만 나오는 구간)."""
    st = {**job.get("state", {}), **it.get("state", {})}; dt = it.get("texture") or job.get("texture"); base = Path(mod.ini.dir)
    if it.get("ranges"):
        L = [(q[0].lower(), q[1], q[2], q[3] if len(q) > 3 else None) for q in it["ranges"]]
        if not dt and any(not q[3] for q in L):            # 텍스처를 안 적었으면 그 토글 상태에서 ini가 쓰는 것(색 토글의 상태별 그림)
            me = {(k[0].removeprefix("resource"), k[1], k[2]): d["textures"].get("Diffuse") for k, d in mod.draws(st).items()}; L = [(*q[:3], q[3] or me.get((q[0].removeprefix("resource"), q[1], q[2]))) for q in L]
    else:
        v, val = it["toggle"], it["value"]; me = mod.draws({**st, v: val}); oth = [mod.draws({**st, v: o}) for o in it.get("values", job.get("values", {}).get(v, [0, 1])) if o != val]
        keep = [k for k in me if not all(k in o for o in oth)]
        L = [(k[0], k[1], k[2], me[k]["textures"].get("Diffuse")) for k in keep]
        if not L:
            used = " ".join(x.lower() for k in mod.ini.draw_sections() for _, x in mod.ini.sections[k.lower()] if x.lower().startswith(("if ", "else if ")))
            via = sorted({m[1] for k in mod.ini.sections.values() for _, x in k if (m := re.match(rf"(?i)^\$(\w+)\s*=\s*\${re.escape(v)}$", x)) and re.search(rf"\${m[1].lower()}\b", used)})      # $cur_cloth = $cloth처럼 다른 변수로 옮겨 쓰는 모드
            raise SystemExit(f"{it['name']}: {v}={val}에서만 나오는 구간이 없다. " + (f"이 모드는 {v}를 {', '.join(via)}에 옮겨 쓴다. toggle에 그 이름을 적는다." if via else "텍스처만 바뀌는 토글이면 ranges로 보여 줄 부품을 적는다."))
    G = {}
    for ib, f, c, t in L:
        p = base / it["texture"] if it.get("texture") else mod.ini.resource_file(t) if t and mod.ini.resource_file(t) else (base / t if t else base / dt if dt else None)
        if p is None: raise SystemExit(f"{it['name']}: 텍스처를 모르는 구간 {ib} {f} {c}. job의 texture에 디퓨즈 경로를 적는다.")
        G.setdefault(str(p), []).append(mod.tris(ib if ib in mod.comp else "resource" + ib, f, c))
    P = [(v, mod.texture(p)) for p, w in G.items() for v in w if len(v)]
    return P if it.get("focus") else gather(P)             # 볼 곳을 정했으면 부품을 옮기지 않는다


def gather(P):
    """멀리 떨어진 부품(손목과 발목)은 공식 묶음 아이콘처럼 큰 것 옆에 붙여 모은다. 원래 붙어 있으면 그대로 둔다."""
    Q = []
    for v, t in P:                                     # 손목 한 쌍은 한쪽만 남긴 뒤에 잰다
        q = Part([(v, t)]).g; Q.append((q[0][0] if q else v, t))
    sz = [np.ptp(v[:, :3], 0).max() for v, _ in Q]; al = np.vstack([v[:, :3] for v, _ in Q])
    if len(Q) < 2 or np.ptp(al, 0).max() < 2.2 * max(sz): return P
    o = np.argsort(sz)[::-1]; b = Q[o[0]][0]; c0 = (b[:, :3].min(0) + b[:, :3].max(0)) / 2; h = np.ptp(b[:, :3], 0) / 2; out = [Q[o[0]]]
    for k, i in enumerate(o[1:]):
        v, t = Q[i]; v = v.copy(); c = (v[:, :3].min(0) + v[:, :3].max(0)) / 2; e = np.ptp(v[:, :3], 0) / 2; v[:, :3] += c0 - c + np.array([(h[0] + e[0] * .5) * (1 if k % 2 == 0 else -1), -(h[1] + e[1]) * .5, -(h[2] + e[2] * .5)]); out.append((v, t))
    return out


# ---------------------------------------------------------------- 규격 검사
def check_treasure(F, star, focus=False):
    T = SPEC["treasure"]; G = T["range"]; bad = []; n = F.shape[1]; u = n / 256; R = {"outline": [], "long_side": [], "area": [], "tone50": [], "tone90": []}
    if len(F) not in (1, T["frames"]): bad.append(f"장면 수 {len(F)} (공식 {T['frames']})")
    for f in F[::8]:
        m = f[..., 3] > 128; y, x = np.nonzero(m); R["long_side"].append(max(np.ptp(x), np.ptp(y)) / n + 1 / n); R["area"].append(m.mean()); d = nd.distance_transform_edt(np.pad(m, 1, mode="edge" if focus else "constant"))[1:-1, 1:-1] / u; l = f[..., :3].max(-1)
        dk = []
        for i in range(14):                                # 작은 그림에서 픽셀이 없는 구간은 앞 구간 값을 잇는다
            q = m & (d > i) & (d <= i + 1); dk.append(np.mean(l[q] < 60) if q.any() else dk[-1] if dk else 1.)
        k = next((i for i, q in enumerate(dk) if q < .5), 14); v = l[m & (d > 7)]        # 공식을 잰 방식과 같다(measure_official.py)
        if np.mean(dk[8:]) < .35: R["outline"].append(k + (dk[k] if k < 14 else 0))      # 속까지 검은 물건은 테두리 굵기를 이걸로 못 잰다
        if len(v): R["tone50"].append(np.percentile(v, 50)); R["tone90"].append(np.percentile(v, 90))
    R = {k: round(float(np.median(v)), 3) for k, v in R.items() if v}
    for k, v in R.items():
        a, b = G[k]
        if k == "tone50": a = 45                       # 공식 검은 물건(037·039)도 45 이상
        if k == "tone90": a = 130
        if k == "area": a = .10                        # 사슬처럼 가는 물건
        if focus and k in ("area", "long_side"): b = {"area": .90, "long_side": 1.}[k]      # 칸 밖으로 넘치게 당긴 그림
        if k == "outline": e = .25 * (1 / u - 1); a -= max(e, 0); b += max(e, 0)          # 작은 그림은 픽셀이 굵어 자의 눈금 오차만큼 봐준다
        if not a <= v <= b: bad.append(f"{k} {v} (공식 {a}~{b})")
    return R, bad


def check_boss(F, rank, focus=False):
    low = .04 if rank == "none" else .06                # 공식 최소는 0.22. 옷 부품은 끈·사슬이 많아 낮춰 둔 값이고, 투명판은 칸 밖으로 안 넘쳐서 더 작다
    if rank == "none":                                 # 바탕 없는 판은 공식 바탕에 얹어 놓고 잰다
        b = boss_bg(F.shape[1], "red") * 255; a = F[..., 3:] / 255; F = np.concatenate([F[..., :3] * a + b * (1 - a), np.full_like(F[..., 3:], 255)], 3).round().astype(np.uint8); rank = "red"
    B = SPEC["boss"]; bad = []; n = F.shape[1]; bg = (boss_bg(n, rank) * 255).round()
    if len(F) not in (1, B["frames"]): bad.append(f"장면 수 {len(F)} (공식 {B['frames']})")
    a = []; t = []; e = 0
    for f in F[::12]:
        c = f[..., :3].astype(int); m = c.max(-1) > bg.max(-1) + 14; a.append(m.mean()); t.append(np.percentile(c[m].max(1), 90) if m.any() else 0); e = max(e, np.abs(c[0, 0] - bg[0, 0]).max())
    R = {"area": round(float(np.mean(a)), 3), "tone90": round(float(np.median(t)), 1)}
    top = .90 if focus else .70
    if not low <= R["area"] <= top: bad.append(f"area {R['area']} ({low}~{top:.2f})")
    if R["tone90"] < 120: bad.append(f"tone90 {R['tone90']} (120 이상)")
    if len(F) == B["frames"]:
        s = [np.abs(F[(i + 1) % len(F)].astype(int) - F[i]).mean() for i in (30, 60, 90, len(F) - 1)]
        R["loop"] = round(float(s[-1] / max(np.mean(s[:3]), 1e-6)), 2)
        if R["loop"] > 2.2: bad.append(f"처음과 끝이 안 이어진다({R['loop']}배)")
    return R, bad


def tile(F, col):
    n, z = len(F), F.shape[1]; o = np.zeros((-(-n // col) * z, col * z, 4), np.uint8)
    for i, f in enumerate(F): o[i // col * z:i // col * z + z, i % col * z:i % col * z + z] = f
    return Image.fromarray(o)


def untile(p, z, col):
    a = np.asarray(Image.open(p).convert("RGBA")); F = a.reshape(a.shape[0] // z, z, col, z, 4).transpose(0, 2, 1, 3, 4).reshape(-1, z, z, 4)
    k = len(F)
    while k > 1 and F[k - 1].max() == 0: k -= 1
    return F[:k]


_W = {}


def one(q):
    """아이콘 하나 × 스타일 하나. 작업 프로세스마다 모드와 그리기 장치를 한 번만 연다."""
    ini, out, job, it, sty, size, still, video = q; out = Path(out)
    if _W.get("ini") != (ini, size): _W.update(ini=(ini, size), mod=Mod(ini), st=Studio(size))
    st = _W["st"]; fc = it.get("focus"); part = Part(pick(_W["mod"], it, job), it.get("front"), it.get("pair", "auto"), fc); st.load(part); kind = it.get("disc", job.get("disc", "bag")); rank = it.get("rank", job.get("rank", "red"))
    only = [REP[sty]] if still else None; up = it.get("upright"); nm = f"{it['name']}_{sty}"
    if sty == "treasure":
        F, inf = treasure(st, part, kind, job.get("star", True), up, only); r, bad = check_treasure(treasure(st, part, "none", False, up, [REP[sty]])[0], False, bool(fc))
        rp = treasure(st, part, kind, False, up, [REP[sty]])[0][0]          # 공식 정지 아이콘에는 별이 없다
        if not still and len(F) != SPEC["treasure"]["frames"]: bad.append(f"장면 수 {len(F)}")
    else:
        F, inf = boss(st, part, rank, None, up, only); r, bad = check_boss(F, rank, bool(fc)); rp = F[0]
    if not fc and len(part.g) > 1:                         # 작은 부속 때문에 멀어 보이는 그림을 알려 준다(불합격은 아니다)
        k = np.ptp(Part(part.g, 0, "no", "major").f, 0).max() / np.ptp(part.p, 0).max()
        if k < .6: inf["참고"] = f"가장 큰 부품이 전체의 {k:.0%}. 작아 보이면 focus"
    if not still: tile(F, COL[sty]).save(out / f"{nm}.png", compress_level=3)
    Image.fromarray(rp).save(out / f"{nm}_still.png")
    if video and not still:
        rgb = (F[..., :3].astype(np.uint16) * F[..., 3:] // 255).astype(np.uint8)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size}x{size}", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(out / f"{nm}.mp4")], input=rgb.tobytes(), check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return nm, {**inf, "측정": r, "불합격": bad}, rp


def make(a):
    from concurrent.futures import ProcessPoolExecutor
    J = Path(a.job).resolve(); job = json.loads(J.read_text("utf-8-sig")); rel = lambda p: p if Path(p).is_absolute() else str(J.parent / p)
    out = Path(rel(job.get("out", "icons"))); out.mkdir(parents=True, exist_ok=True); rep = {}; thumbs = []
    styles = ["treasure", "boss"] if a.style == "both" else [a.style or job.get("style", "treasure")]
    Q = [(rel(job["ini"]), str(out), job, it, s, a.size, a.still, a.video) for it in job["icons"] if not a.only or it["name"] in a.only for s in styles]
    if not Q: raise SystemExit("만들 아이콘이 없다")
    with ProcessPoolExecutor(min(4, len(Q))) as ex:
        for nm, v, rp in ex.map(one, Q):
            rep[nm] = v; thumbs.append((nm, Image.fromarray(rp))); print("불합격" if v["불합격"] else "통과  ", nm, {k: q for k, q in v.items() if k not in ("측정", "불합격")}, v["측정"], *v["불합격"], flush=True)
    n = min(8, len(thumbs)); z = 200; S = Image.new("RGB", (n * z, -(-len(thumbs) // n) * (z + 18)), (24, 24, 26)); d = ImageDraw.Draw(S)
    for i, (k, im) in enumerate(thumbs):
        im = im.resize((z, z), Image.LANCZOS); S.paste(im, (i % n * z, i // n * (z + 18)), im); d.text((i % n * z + 4, i // n * (z + 18) + z + 2), k + (" X" if rep[k]["불합격"] else ""), fill=(255, 90, 80) if rep[k]["불합격"] else (220, 220, 220))
    S.save(out / "sheet.png"); (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), "utf-8"); k = sum(bool(v["불합격"]) for v in rep.values()); print(f"{len(rep)}개 중 불합격 {k}개 → {out / 'sheet.png'}"); return k == 0


def main():
    p = argparse.ArgumentParser(); s = p.add_subparsers(dest="cmd", required=True)
    m = s.add_parser("make"); m.add_argument("job"); m.add_argument("--style", choices=["treasure", "boss", "both"]); m.add_argument("--size", type=int, default=256, help="칸 크기(128 이상)"); m.add_argument("--only", nargs="*"); m.add_argument("--still", action="store_true"); m.add_argument("--video", action="store_true")
    q = s.add_parser("draws"); q.add_argument("ini"); q.add_argument("--set", action="append", default=[])
    a = p.parse_args(); sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "make" and a.size < 128: p.error("--size는 128 이상")
    if a.cmd == "make": sys.exit(0 if make(a) else 1)
    M = Mod(a.ini)
    for k, d in M.draws({x.split("=")[0]: float(x.split("=")[1]) for x in a.set}).items():
        q = M.comp[k[0]]; v = q["P"][zb.clean_tris(q["ib"][k[0]], k[1], k[2]).ravel()]; box = " ".join(f"{x} {l:.2f}~{h:.2f}" for x, l, h in zip("xyz", v.min(0), v.max(0))) if len(v) else ""      # focus에 적을 범위
        print(k[0], k[1], k[2], d["textures"].get("Diffuse", "-"), "ini", d["line"], box)


if __name__ == "__main__":
    main()
