# -*- coding: utf-8 -*-
"""공식 규격 스튜디오: 부품 메시 하나를 받아 보스 재료 / 베이글 귀중품 아이콘 장면을 그린다.
각도·조명·음영·외곽선·바탕·채움은 전부 spec.json과 이 파일에 고정돼 있다. 같은 입력이면 언제나 같은 그림이 나온다."""
import json
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as nd

SPEC = json.loads((Path(__file__).parent / "spec.json").read_text("utf-8-sig"))
SS = 4

VS = """#version 330
in vec3 p; in vec3 n; in vec2 u; uniform mat3 R; uniform vec3 C; uniform vec4 S; out vec3 N; out vec3 P; out vec2 U;
void main(){ vec3 q=R*(p-C); N=R*n; U=u; P=q*S.x; gl_Position=vec4(q.xy*S.x+S.yz, -q.z*S.x*.25, 1.); }"""
FS = """#version 330
in vec3 N; in vec3 P; in vec2 U; uniform sampler2D t; uniform float id; layout(location=0) out vec4 A; layout(location=1) out vec4 B;
void main(){ vec3 n=normalize(N); if(!gl_FrontFacing==(dot(n,vec3(0,0,1))>0.)&&n.z<0.) n=-n; if(n.z<0.) n=normalize(vec3(n.xy,-n.z*.3)); A=vec4(texture(t,U,-.3).rgb,(id+1.)/32.); B=vec4(n,P.z); }"""
QV = "#version 330\nin vec2 p; out vec2 v; void main(){ v=p*.5+.5; gl_Position=vec4(p,0,1); }"
# 붓칠처럼 면을 정리한다(쿠와하라). 사진 같은 잔무늬를 없애 공식 그림의 납작한 색면에 맞춘다.
KW = """#version 330
in vec2 v; uniform sampler2D a; uniform sampler2D b; uniform int r; uniform int rn; layout(location=0) out vec4 A; layout(location=1) out vec4 B;
vec4 kw(sampler2D s,int r,ivec2 c,float w){ vec4 best=texelFetch(s,c,0); if(r<1||w<=0.) return best; float bv=1e9; vec4 o=best; float id=texelFetch(a,c,0).a;
 for(int k=0;k<4;k++){ ivec2 sg=ivec2((k&1)*2-1,(k>>1)*2-1); vec3 m=vec3(0),q=vec3(0); float n=0.,z=0.;
  for(int y=0;y<=r;y++)for(int x=0;x<=r;x++){ ivec2 e=c+sg*ivec2(x,y); if(abs(texelFetch(a,e,0).a-id)>.004) continue; vec4 t=texelFetch(s,e,0); m+=t.rgb; q+=t.rgb*t.rgb; n+=1.; }
  if(n<3.) continue; m/=n; q=abs(q/n-m*m); float vr=q.r+q.g+q.b; if(vr<bv){bv=vr;o=vec4(m,best.a);} } return o; }
void main(){ ivec2 c=ivec2(gl_FragCoord.xy); float w=texelFetch(a,c,0).a; A=kw(a,r,c,w); B=kw(b,rn,c,w); if(w>0.) B.xyz=normalize(B.xyz); }"""
SH = """#version 330
in vec2 v; uniform sampler2D a; uniform sampler2D b; uniform int mode; uniform float g; uniform float gain; uniform float px; out vec4 o;
const vec3 W=vec3(.299,.587,.114);
vec4 T(ivec2 c){return texelFetch(b,c,0);} float M(ivec2 c){return texelFetch(a,c,0).a;}
float st(float e,float x,float w){return smoothstep(e-w,e+w,x);}
void main(){ ivec2 c=ivec2(gl_FragCoord.xy); vec4 A=texelFetch(a,c,0); if(A.a<=0.){o=vec4(0);return;} vec4 B=T(c); vec3 n=B.xyz; vec3 col=A.rgb;
 float l=max(dot(col,W),.012); float sat=(max(col.r,max(col.g,col.b))-min(col.r,min(col.g,col.b)))/max(max(col.r,max(col.g,col.b)),.02);
 float mx=max(max(col.r,max(col.g,col.b)),.01); col=clamp(col*min(pow(l,g)/l*gain,max(1.,.97/mx)),0.,1.); // 색이 바래지 않는 데까지만 밝힌다
 vec3 V=normalize(vec3(-(v-.5)*1.1,1.)); vec3 L=normalize(vec3(-.42,.62,.68)); vec3 Rr=reflect(-V,n);
 // 볼록 모서리·오목한 틈·앞뒤로 떨어진 경계
 int k=int(px*1.0+.5); float cv=0.,gap=0.; int kk=int(px*1.6+.5);
 for(int i=0;i<4;i++){ ivec2 d=ivec2(i==0?1:i==1?-1:0,i==2?1:i==3?-1:0); vec4 q=T(c+d*k); if(M(c+d*k)>0.&&abs(q.w-B.w)<.05) cv+=dot(q.xyz-n,vec3(d,0)); q=T(c+d*kk); if(M(c+d*kk)>0.) gap=max(gap,q.w-B.w); }
 float ao=0.; for(int i=0;i<12;i++){ float t=float(i)*2.4; float rr=px*(3.+float(i)*1.3); ivec2 e=c+ivec2(vec2(cos(t),sin(t))*rr); if(M(e)>0.) ao+=smoothstep(.01,.10,T(e).w-B.w)*(1.-smoothstep(.25,.6,T(e).w-B.w)); } ao/=12.;
 float d=dot(n,L)*.5+.5-ao*.35;
 if(mode==2){o=vec4(A.rgb,1.);return;} // 본래 색(노출 재기용)
 if(mode==0){ // 귀중품: 3단 셀 음영 + 각진 반사 + 밝은 모서리
  float s0=st(.46,d,.012), s1=st(.82,d,.012); vec3 dk=col*mix(vec3(.40,.40,.50),vec3(.52,.36,.40),step(col.b,col.r)); vec3 md=col*vec3(.80,.78,.84);
  vec3 r=mix(dk,md,s0); r=mix(r,min(col*min(1.12,1./mx)+.02,1.),s1);
  float q=Rr.x*.62+Rr.y*.78; float bd=st(.52,q,.008)*(1.-st(.66,q,.008))+.8*st(.72,q,.008)*(1.-st(.77,q,.008)); r+= (vec3(1.)-r)*bd*.24*s0*mix(vec3(1.),col/max(mx,.05)+.25,sat*.8);
  float sp=st(.984,dot(normalize(L+V),n),.002); r=mix(r,mix(col,vec3(1.,.985,.95),.72),sp*.8*(1.-ao));
  float rim=st(.62,Rr.x*.9-Rr.y*.35,.01)*st(.25,1.-n.z,.03)*(1.-s0); r+=col*vec3(.22,.26,.40)*rim+vec3(.02,.025,.05)*rim;
  float ce=st(.42,cv,.10); r=mix(r,mix(col,vec3(1.),mix(.5,.25,sat))*mix(.62,1.,s0),ce*.75); r*=1.-.45*st(.40,-cv,.12);
  r=mix(r,vec3(.063),st(.055,gap,.012)); o=vec4(clamp(r,0.,1.),1.); }
 else { // 보스 재료: 거친 2단 음영 + 날 선 흰 하이라이트, 무늬는 그대로
  float s0=st(.52,d,.03), s1=st(.80,d,.05); vec3 r=col*mix(vec3(.30,.29,.34),vec3(.74,.73,.76),s0); r=mix(r,col*min(1.12,1./max(mx,.01)),s1);
  float h=max(dot(normalize(L+V),n),0.); r+=mix(vec3(1.),col+.15,sat*.6)*(.55*st(.978,h,.006)+.14*pow(h,30.))*s0*(1.-ao);
  float q=Rr.x*.8-Rr.y*.2; r+=vec3(.20)*st(.70,q,.05)*(1.-s0); float ce=st(.42,cv,.12); r=mix(r,mix(col,vec3(1.),mix(.55,.25,sat))*mix(.45,1.05,s0),ce*.6); r*=1.-.5*st(.40,-cv,.14);
  r=mix(r,vec3(.02),.8*st(.07,gap,.02)); o=vec4(clamp(r,0.,1.),1.); } }"""


def rot(ax, deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a)
    return np.array({"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[ax], float)


class Part:
    """부품 하나. groups = [(삼각형 정점 (3n,8) = 위치·노멀·uv, 텍스처 RGB uint8)]. 좌표는 z가 위, 캐릭터 정면이 -y."""

    def __init__(s, groups, front=None, pair="auto", focus=None):
        """focus = 메시는 그대로 두고 카메라만 당길 곳: "major"(가장 큰 구간) 또는 {"z": [아래, 위], "x": [..], "y": [..], "major": true, "zoom": 1.05}"""
        s.g = [(np.asarray(v, "f4"), t) for v, t in groups if len(v)]
        if pair == "auto": s.one_side()
        elif pair == "one": s.one_side_whole()
        p = np.vstack([v[:, :3] for v, _ in s.g]).astype(float); t = p.reshape(-1, 3, 3)
        s.area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2
        s.p = p; s.f, keep, s.zoom = s.aim(focus); s.focus = bool(focus); s.c = (s.f.min(0) + s.f.max(0)) / 2     # p = 전부, f = 화면에 맞출 점
        a = s.area[keep]; m = t[keep].mean(1); w = a / a.sum(); mu = (m * w[:, None]).sum(0); C = ((m - mu) * w[:, None]).T @ (m - mu)
        e, U = np.linalg.eigh(C); s.axis = U[:, 2] * (1 if U[2, 2] >= 0 else -1)
        q = s.f - s.c; h = q @ s.axis; s.long = np.ptp(h) / max(2 * np.percentile(np.linalg.norm(q - h[:, None] * s.axis, axis=1), 98), 1e-9)
        s.front = None if front is None else float(front)     # None = Studio.load가 고른다

    def aim(s, focus):
        """(화면에 맞출 점, 긴 축을 잴 삼각형, 배율). 삼각형은 하나도 지우지 않는다."""
        if not focus: return s.p, slice(None), 1.
        q = {"major": True} if focus == "major" else focus
        if not isinstance(q, dict) or set(q) - {"x", "y", "z", "major", "zoom"} or not set(q) & {"x", "y", "z", "major"}: raise SystemExit(f'focus를 못 읽었다: {focus} ("major" 또는 {{"z": [아래, 위], "zoom": 1.05}})')
        m = np.ones(len(s.p), bool)
        if q.get("major"):
            n = np.array([len(v) for v, _ in s.g]); e = np.cumsum(n); a = [s.area[(j - k) // 3:j // 3].sum() for j, k in zip(e, n)]; i = int(np.argmax(a)); m[:] = False; m[e[i] - n[i]:e[i]] = True
        for k, ax in (("x", 0), ("y", 1), ("z", 2)):
            if k in q: m &= (s.p[:, ax] >= q[k][0]) & (s.p[:, ax] <= q[k][1])
        t = m.reshape(-1, 3).all(1)
        if m.sum() < 30 or not s.area[t].sum() > 0: raise SystemExit(f"focus {focus} 안에 메시가 거의 없다. 이 부품의 범위: " + ", ".join(f"{k} {a:.2f}~{b:.2f}" for k, a, b in zip("xyz", s.p.min(0), s.p.max(0))))
        return s.p[m], t, float(q.get("zoom", 1))

    def one_side_whole(s):
        """pair = "one": 이어진 덩어리째로 한쪽(x >= 0)만 남긴다. 가운데에 걸친 덩어리는 자르지 않고 통째로 둔다."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        p = np.vstack([v[:, :3] for v, _ in s.g]); _, i = np.unique(p.round(5), axis=0, return_inverse=True); i = i.reshape(-1, 3); n = i.max() + 1
        k, lb = connected_components(coo_matrix((np.ones(len(i) * 2), (np.r_[i[:, 0], i[:, 1]], np.r_[i[:, 1], i[:, 2]])), (n, n)), directed=False)
        hi = np.full(k, -np.inf); np.maximum.at(hi, lb[i[:, 0]], p[:, 0].reshape(-1, 3).max(1)); keep = (hi > .005)[lb[i[:, 0]]]
        if not keep.any(): return
        G = []; j = 0
        for v, t in s.g:
            c = len(v) // 3; w = v.reshape(-1, 3, v.shape[1])[keep[j:j + c]].reshape(-1, v.shape[1]); j += c
            if len(w): G.append((w, t))
        s.g = G

    def one_side(s):
        """좌우 한 쌍(신발·뿔·귀걸이)은 한쪽만. 가운데를 지나는 면이 없고 사이가 벌어져 있을 때만 쌍으로 본다."""
        x = np.concatenate([v[:, 0].reshape(-1, 3) for v, _ in s.g]); lo, hi = x.min(1), x.max(1); w = np.ptp(x)
        l, r = hi[hi <= 0], lo[lo >= 0]
        if len(l) + len(r) < len(x) or not len(l) or not len(r) or r.min() - l.max() < .08 * w: return
        s.g = [(v.reshape(-1, 3, v.shape[1])[v[:, 0].reshape(-1, 3).min(1) >= 0].reshape(-1, v.shape[1]), t) for v, t in s.g]; s.g = [q for q in s.g if len(q[0])]

    def base(s, style, upright=None):
        """눈 좌표(x 오른쪽, y 위, z 보는 사람)로 세우는 행렬."""
        a = np.radians(s.front); f = np.array([np.sin(a), -np.cos(a), 0]); r = np.array([np.cos(a), np.sin(a), 0]); B = np.stack([r, [0, 0, 1], f])
        lng = s.long > SPEC["boss"]["long_ratio"] and not upright
        if lng:                                        # 긴 물건은 긴 축을 세운다(뒤에서 46도로 눕힌다)
            q = B @ s.axis; q /= np.linalg.norm(q); y = np.array([0, 1., 0]); v = np.cross(q, y); c = q @ y
            if np.linalg.norm(v) > 1e-6:
                K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); B = (np.eye(3) + K + K @ K / (1 + c)) @ B
        return B, lng


class Studio:
    def __init__(s, size=256, ctx=None):
        import moderngl
        s.C = ctx or moderngl.create_standalone_context(); s.size = size; s.z = z = size * SS; C = s.C
        s.p = C.program(vertex_shader=VS, fragment_shader=FS); s.kw = C.program(vertex_shader=QV, fragment_shader=KW); s.sh = C.program(vertex_shader=QV, fragment_shader=SH)
        q = C.buffer(np.array([-1, -1, 3, -1, -1, 3], "f4").tobytes()); s.vk = C.vertex_array(s.kw, [(q, "2f", "p")]); s.vs = C.vertex_array(s.sh, [(q, "2f", "p")])
        t = lambda: C.texture((z, z), 4, dtype="f4")
        s.a, s.b, s.a2, s.b2, s.o = t(), t(), t(), t(), C.texture((z, z), 4); s.f1 = C.framebuffer([s.a, s.b], C.depth_renderbuffer((z, z))); s.f2 = C.framebuffer([s.a2, s.b2]); s.f3 = C.framebuffer([s.o])
        s.tx = {}; s.mini = Studio(64, s.C) if size > 64 else s     # 크기·노출을 재는 작은 판(빠르게)

    def load(s, part):
        if s.mini is not s: s.mini.load(part)
        s.part = part; s.va = []
        for v, t in part.g:
            k = id(t)
            if k not in s.tx:
                x = s.C.texture((t.shape[1], t.shape[0]), 3, np.ascontiguousarray(t[..., :3]).tobytes()); x.build_mipmaps(); x.anisotropy = 16; s.tx[k] = (x, t)
            s.va.append((s.C.vertex_array(s.p, [(s.C.buffer(v.tobytes()), "3f 3f 2f", "p", "n", "u")]), s.tx[k][0]))
        if part.front is None and s.mini is s: part.front = s.pick_front()

    def pick_front(s):
        """정면(도, 0 = 캐릭터 앞)을 15도마다 실제로 그려 보고 고른다: 넓게 보이고 + 무늬·장식이 많이 보이는 쪽. 비기면 캐릭터 앞쪽."""
        pt = s.part; sc = 1.7 / np.linalg.norm(np.ptp(pt.f, 0)); best = None; A = []
        for a in range(0, 360, 15):
            pt.front = float(a); x = s.raw(rot("x", 12) @ pt.base("t", True)[0], sc, (0, 0), 2, 1, 1)[::2, ::2]; m = x[..., 3] > .5; c = x[m][:, :3]
            q = np.unique((c * 5.99).astype(int) @ [36, 6, 1], return_counts=True)[1] / max(len(c), 1); A.append((m.sum(), -(q * np.log(q)).sum()))
        A = np.array(A, float); A /= A.max(0) + 1e-9; v = A[:, 0] * (.45 + .55 * A[:, 1]) * (1 + .04 * np.cos(np.radians(np.arange(0, 360, 15)))); pt.front = None
        return float(np.argmax(v.round(5)) * 15)

    def raw(s, R, sc, off, mode, g, gain):
        """한 장면을 SS배 크기 RGBA(0~1)로. sc = 모델 1단위가 화면 반쪽의 몇 배인가."""
        C = s.C; s.f1.use(); C.clear(0, 0, 0, 0); C.enable(C.DEPTH_TEST); C.disable(C.CULL_FACE | C.BLEND)
        s.p["R"].write(R.T.astype("f4").tobytes()); s.p["C"].value = tuple(s.part.c); s.p["S"].value = (sc, off[0], off[1], 0)
        for i, (va, t) in enumerate(s.va):
            t.use(0); s.p["id"].value = float(i % 30); va.render()
        C.disable(C.DEPTH_TEST); u = s.size / 256
        s.a.use(0); s.b.use(1); s.kw["a"].value = 0; s.kw["b"].value = 1; s.kw["r"].value = int(round((5 if mode == 0 else 2) * u)); s.kw["rn"].value = int(round((5 if mode == 0 else 1) * u)); s.f2.use(); s.vk.render()
        s.a2.use(0); s.b2.use(1); s.sh["a"].value = 0; s.sh["b"].value = 1; s.sh["mode"].value = mode; s.sh["g"].value = g; s.sh["gain"].value = gain; s.sh["px"].value = SS * u; s.f3.use(); s.vs.render()
        return np.frombuffer(s.o.read(), np.uint8).reshape(s.z, s.z, 4)[::-1].astype("f4") / 255

    # ---- 노출: 물건이 까맣든 희든 공식 명암 분포에 오도록 감마 하나를 정한다(장면 내내 고정)
    def expose(s, R, sc, mode):
        s = s.mini
        T = SPEC["treasure" if mode == 0 else "boss"]; best = None
        x = s.raw(R, sc, (0, 0), 2, 1, 1)[::2, ::2]; m = x[..., 3] > .5
        k = float(np.interp(np.median(x[m][:, :3].max(1)) if m.sum() > 50 else .5, [.10, .55], [0, 1])); want = np.array(T["tone_dark"]) * (1 - k) + np.array(T["tone"]) * k
        for g in np.arange(.35, 1.21, .1):
            for gain in ((.85, 1.0, 1.15, 1.35) if mode == 0 else (.7, .85, 1.0, 1.2)):
                x = s.raw(R, sc, (0, 0), mode, g, gain)[::2, ::2]; m = x[..., 3] > .5
                if m.sum() < 50: return 1., 1.
                q = np.percentile(x[m][:, :3].max(1) * 255, [2, 10, 25, 50, 75, 90]); w = np.array([.5, .8, 1, 1.4, 1, 1]); e = (np.abs(q - want) * w).sum() + 60 * abs(g - .85)
                if best is None or e < best[0]: best = (e, g, gain)
        return float(best[1]), float(best[2])


def down(x, n):
    return x.reshape(n, x.shape[0] // n, n, x.shape[1] // n, -1).mean((1, 3))


def bbox(P, c, R):
    q = (P - c) @ R.T; return q.min(0), q.max(0)


# ---------------------------------------------------------------- 보스 재료
def boss_bg(size, rank):
    B = SPEC["boss"]; t = (np.arange(size) + .5) / size; k = np.clip((t - B["bg_start"]) / (1 - B["bg_start"]), 0, 1)
    return np.repeat((k[:, None] * np.array(B["bg_end"][rank]) / 255)[:, None], size, 1)


def boss(st, part, rank="red", frames=None, upright=None, only=None):
    """120장 한 바퀴. 긴 물건은 46도로 눕혀 제 축으로 돌고 칸 밖으로 넘친다. 둥근 물건은 세로축으로 돈다."""
    B = SPEC["boss"]; n = frames or B["frames"]; M, lng = part.base("boss", upright); u = st.size / 256; tilt = rot("z", -(90 - B["axis_deg"])) if lng else rot("z", -8) @ rot("x", 14)
    q = (part.f - part.c) @ M.T; half = np.hypot(q[:, 0], q[:, 2]).max(); ln = np.ptp(q[:, 1])
    if lng: sc = min(2 * B["long_cells"] / (ln * .72 + 2 * half * .3), 1.5 / half / 2 * 1.35)
    else: sc = .88 / np.sqrt(half ** 2 * .6 + (ln / 2) ** 2 * .6)
    # 면적을 공식 중앙값에 맞춘다: 0·30·60·90도에서 재고 한 번 고친다
    def ar(sc): return np.mean([(st.mini.raw(tilt @ rot("y", a) @ M, sc, (0, 0), 2, 1, 1)[::2, ::2, 3] > .5).mean() for a in (0, 45, 90, 135)])
    for _ in range(0 if part.focus else 3): sc *= float(np.clip(np.sqrt(B["area"] / max(ar(sc), .02)), .7, 1.35))
    ln2 = [np.ptp(((part.f - part.c) @ (tilt @ rot("y", a) @ M).T)[:, :2], 0).max() for a in range(0, 180, 15)]
    top = 2 * (1.45 if lng and rank != "none" else .98) / (ln if lng else max(ln2)); sc = top * part.zoom if part.focus else min(sc, top)     # focus면 면적 대신 고른 곳을 칸에 꽉 채운다
    g, gain = st.expose(tilt @ M, sc, 1); clear = rank == "none"; bg = np.zeros((st.size,) * 2 + (3,)) if clear else boss_bg(st.size, rank); out = []
    for i in (range(n) if only is None else only):
        x = st.raw(tilt @ rot("y", i * 360 / n) @ M, sc, (0, 0), 1, g, gain); x2 = down(x, st.size * 2); a = x2[..., 3] > .5; dt = nd.distance_transform_edt(~a) / 2 / u if a.any() else np.full(a.shape, 99.)
        line = np.clip(B["outline_px"] + .5 - dt, 0, 1); sd = np.interp(dt - B["outline_px"], np.arange(6) * 1.6, B["shadow"], right=1.)
        c = np.repeat(np.repeat(bg, 2, 0), 2, 1) * sd[..., None] * (1 - line[..., None]); c = c * (1 - x2[..., 3:]) + x2[..., :3]
        o = np.ones((st.size, st.size, 4)); o[..., :3] = down(c, st.size)
        if clear:                                      # 바탕 없이(이미 바탕이 있는 UI 칸에 얹을 때): 선과 그림자는 검은 반투명으로
            o[..., 3] = down((1 - (1 - x2[..., 3]) * (1 - line) * sd)[..., None], st.size)[..., 0]; o[..., :3] /= np.maximum(o[..., 3:], 1e-6)
        out.append((np.clip(o, 0, 1) * 255 + .5).astype(np.uint8))
    return np.stack(out), dict(long=bool(lng), front=part.front, gamma=round(g, 2), gain=gain)


# ---------------------------------------------------------------- 베이글 귀중품
@lru_cache(256)
def disc(size, f, kind):
    """물건 뒤 원판. bag = 빨강 줄무늬가 위로 흐름, idle = 노랑·하늘 망점에 보라 고리가 퍼짐. 64장에 한 번 돈다."""
    T = SPEC["treasure"]; D = T["disc"]; n = size * 2; k = 256 / n; y, x = np.mgrid[:n, :n]; x = (x + .5) * k; y = (y + .5) * k; cx, cy = D["center"]; r = np.hypot(x - cx, y - cy); t = f / T["frames"]
    if kind == "bag":
        C = {q: np.array(v) / 255. for q, v in D["bag"].items()}; o = np.broadcast_to(C["base"], (n, n, 3)).copy()
        for key, H, bands in (("band", 128, ((8, 26), (58, 13), (96, 20))), ("light", 128, ((36, 15), (84, 9)))):
            for y0, h in bands:
                p = (y - 27 + t * H * (2 if key == "light" else 1) - y0 + 1.6 * np.sin((x - 20) / 46 + y0) + (x - 128) * .025) % H; o[p < h] = C[key]
    else:
        q = D["idle"]; v = np.clip((y - 27) / 201, 0, 1)[..., None]; o = np.array(q["top"]) / 255 * (1 - v) + np.array(q["bottom"]) / 255 * v
        gx, gy = x + t * 24, y; row = np.floor(gy / 14); dx = (gx + row * 12) % 24 - 12; dy = gy % 14 - 7; o[np.hypot(dx, dy) < 7] = np.array(q["dot"]) / 255
        for j in range(2):
            R = (t * 2 + j) % 2 * 62; m = (r > R) & (r < R + 19); o[m] = np.array(q["ring"]) / 255
    z = np.zeros((n, n, 4)); a = np.clip((D["r"] - r) / k + .5, 0, 1); z[..., :3] = o * a[..., None]; z[..., 3] = a
    return down(z, size)


@lru_cache(128)
def stars(size, f):
    T = SPEC["treasure"]; n = size * 4; k = 256 / n; a = np.zeros((n, n), bool); y, x = np.mgrid[:n, :n]; x = (x + .5) * k; y = (y + .5) * k
    for s in T["stars"]:
        i = f - s["start"]
        if 0 <= i < len(T["star_curve"]) and T["star_curve"][i] > 0:
            v = T["star_curve"][i]; a |= (np.abs(x - s["at"][0]) / (s["size"][0] * v)) ** .52 + (np.abs(y - s["at"][1]) / (s["size"][1] * v)) ** .52 < 1
    m = down(a[..., None].astype("f4"), size); return np.concatenate([m * np.array(T["star_rgb"]) / 255, m], 2)


def over(a, b):
    return a + b * (1 - a[..., 3:])


def treasure(st, part, disc_kind="bag", star=True, upright=None, only=None):
    """64장 왕복 흔들림. 3/4 시점, 5.5px 균일 외곽선, 긴 변 0.89칸. disc_kind = bag / idle / none"""
    T = SPEC["treasure"]; n = T["frames"]; M, lng = part.base("treasure", upright); u = st.size / 256; roll = -(90 - 52) if lng else -T["roll"]
    def R(f):
        c = np.cos(2 * np.pi * f / n); yaw = T["yaw"][0] * (.6 if lng else 1) - T["yaw"][1] * c; return rot("z", roll) @ rot("x", T["pitch"][0] - T["pitch"][1] * c) @ rot("y", yaw) @ M
    bb = [bbox(part.f, part.c, R(f)) for f in range(0, n, 8)]; big = max(max(h[0] - l[0], h[1] - l[1]) for l, h in bb); net = T["long_side"] - 2 * T["outline_px"] / 256; sc = 2 * net / big * part.zoom
    g, gain = st.expose(R(16), sc, 0); O = np.array(T["outline_rgb"]) / 255; out = []
    for f in (range(n) if only is None else only):
        l, h = bbox(part.f, part.c, R(f)); x = st.raw(R(f), sc, tuple(-(l + h)[:2] / 2 * sc), 0, g, gain); x2 = down(x, st.size * 2); a = x2[..., 3] > .5; dt = nd.distance_transform_edt(~a) / 2 / u if a.any() else np.full(a.shape, 99.)
        ln = np.clip((T["outline_px"] + .25 - dt) * 2 * u, 0, 1)[..., None]; c = over(x2, np.concatenate([O * ln, ln], 2)); c = down(c, st.size)
        if disc_kind != "none": c = over(c, disc(st.size, f, disc_kind))
        if star: c = over(stars(st.size, f), c)
        o = c.copy(); o[..., :3] = np.where(c[..., 3:] > 0, c[..., :3] / np.maximum(c[..., 3:], 1e-6), 0); out.append((np.clip(o, 0, 1) * 255 + .5).astype(np.uint8))
    return np.stack(out), dict(long=bool(lng), front=part.front, gamma=round(g, 2), gain=gain)
