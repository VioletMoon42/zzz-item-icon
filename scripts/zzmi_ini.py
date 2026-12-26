# -*- coding: utf-8 -*-
"""ZZMI mod .ini reader for preview rendering (pure Python, no bpy, read-only).

What it does
  - lists Buffer / texture Resources and their files
  - guesses mesh components (Position / Texcoord / Blend / IB resources that share a prefix)
  - EVALUATES the draw sections for a given toggle state: which drawindexed ranges are drawn,
    with which textures (Resource\\ZZMI\\Diffuse etc. or ps-tN named resources)
  - lists every range that can ever be drawn (all branches), used to build one object per range

Limits (by design): numeric variables only, no time/cursor logic, no CustomShader passes.
Unknown variables read as 0 and are reported in "unknown". Resource tests (@ResourceX) read as false.

CLI
  python -X utf8 zzmi_ini.py vars <ini>
  python -X utf8 zzmi_ini.py components <ini>
  python -X utf8 zzmi_ini.py draws <ini> [--set name=value ...] [--all]
"""
import argparse
import json
import os
import re
import sys

SLOTS = ("Diffuse", "NormalMap", "LightMap", "MaterialMap")
_SEC = re.compile(r"^\[(.+?)\]\s*$")
_VAR = re.compile(r"\$[\\\w.]+")
_IDENT = re.compile(r"(?<![\w\"'.\\])[A-Za-z_][A-Za-z_0-9]*(?![\w(\"'])")
_PY_WORDS = {"and", "or", "not", "V"}


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "cp949", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


class Ini:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.dir = os.path.dirname(self.path)
        self.namespace = None
        self.sections = {}      # lower name -> list of (line_no, text)
        self.names = {}         # lower name -> name as written
        self.order = []
        cur = None
        for no, line in enumerate(read_text(path).splitlines(), 1):
            s = line.strip()
            if not s or s.startswith(";"):
                continue
            m = _SEC.match(s)
            if m:
                cur = m.group(1).strip().lower()
                if cur not in self.sections:      # 3DMigoto keeps the first of duplicate sections
                    self.sections[cur] = []
                    self.names[cur] = m.group(1).strip()
                    self.order.append(cur)
                else:
                    cur = None
                continue
            if cur is None:
                if s.lower().startswith("namespace") and "=" in s and self.namespace is None and not self.order:
                    self.namespace = s.split("=", 1)[1].strip()
                continue
            self.sections[cur].append((no, s))

    # ---------------------------------------------------------------- resources
    def kv(self, sec):
        out = {}
        for _, s in self.sections.get(sec.lower(), []):
            if "=" in s:
                k, v = s.split("=", 1)
                out.setdefault(k.strip().lower(), v.strip())
        return out

    def resource_file(self, res):
        """Resource name (as written in a command) -> absolute file path or None."""
        key = norm_res(res)
        fn = self.kv(key).get("filename")
        if not fn:
            return None
        return os.path.normpath(os.path.join(self.dir, fn))

    def buffers(self):
        out = {}
        for sec in self.order:
            if not sec.startswith("resource"):
                continue
            kv = self.kv(sec)
            if kv.get("type", "").lower() != "buffer" or "filename" not in kv:
                continue
            out[self.names[sec]] = dict(file=os.path.normpath(os.path.join(self.dir, kv["filename"])),
                                        stride=int(kv["stride"]) if kv.get("stride", "").isdigit() else None,
                                        format=kv.get("format"))
        return out

    def textures(self):
        out = {}
        for sec in self.order:
            if not sec.startswith("resource"):
                continue
            kv = self.kv(sec)
            fn = kv.get("filename", "")
            if fn.lower().endswith((".dds", ".png", ".jpg", ".tga")) and kv.get("type", "").lower() != "buffer":
                out[self.names[sec]] = os.path.normpath(os.path.join(self.dir, fn))
        return out

    def components(self):
        """Guess: resources named <Prefix>Position/<Prefix>Texcoord/<Prefix>Blend + IB buffers whose name starts with <Prefix>."""
        bufs = self.buffers()
        comps = {}
        for name in bufs:
            if name.lower().endswith("position"):
                pre = name[:-len("position")]
                comps[pre] = dict(position=name, texcoord=None, blend=None, ib=[])
        for pre, c in comps.items():
            for name in bufs:
                low, p = name.lower(), pre.lower()
                if low == p + "texcoord":
                    c["texcoord"] = name
                elif low == p + "blend":
                    c["blend"] = name
        for name, b in bufs.items():
            if not (b["format"] or "").upper().startswith("DXGI_FORMAT_R"):
                continue
            best = None
            for pre in comps:
                if name.lower().startswith(pre.lower()) and (best is None or len(pre) > len(best)):
                    best = pre
            if best is not None:
                comps[best]["ib"].append(name)
        return {(pre[len("Resource"):] if pre.lower().startswith("resource") else pre) or "Main": c for pre, c in comps.items()}

    # ---------------------------------------------------------------- variables
    def defaults(self):
        out = {}
        for _, s in self.sections.get("constants", []):
            m = re.match(r"^(?:global\s+)?(?:persist\s+)?(?:global\s+)?(\$[\\\w.]+)\s*=\s*(.+)$", s, re.I)
            if m:
                try:
                    out[m.group(1)[1:].lower()] = float(m.group(2).split(";")[0])
                except ValueError:
                    pass
        return out

    def toggle_keys(self):
        """Key sections: variable -> list of values (cycle) with the key."""
        out = []
        for sec in self.order:
            if not sec.startswith("key"):
                continue
            kv = self.kv(sec)
            for _, s in self.sections[sec]:
                m = re.match(r"^(\$[\\\w.]+)\s*=\s*(.+)$", s)
                if m:
                    out.append(dict(section=self.names[sec], key=kv.get("key"), var=m.group(1)[1:],
                                    values=[v.strip() for v in m.group(2).split(",")], type=kv.get("type")))
        return out

    # ---------------------------------------------------------------- evaluation
    def draw_sections(self):
        """TextureOverride sections that (directly) set an index buffer or draw indexed."""
        out = []
        for sec in self.order:
            if not sec.startswith("textureoverride"):
                continue
            lines = [s.lower() for _, s in self.sections[sec]]
            if any(re.match(r"^(ib\s*=|drawindexed\s*=)", s) for s in lines):
                out.append(self.names[sec])
        return out

    def evaluate(self, state=None, sections=None, all_branches=False, draw_type=1):
        """Returns dict(draws=[...], unknown=[...], errors=[...], bound=[(slot, resource), ...] every texture assignment seen).
        state: {variable name without $: number}. Names are case-insensitive; '\\ns\\name' or plain name.
        all_branches=True takes every if/elif/else branch (the set of ranges that can ever be drawn)."""
        env = dict(self.defaults())
        for k, v in (state or {}).items():
            env[str(k).lstrip("$").lower()] = float(v)
        ctx = dict(env=env, unknown=set(), errors=[], draws=[], bound=set(), all=all_branches, draw_type=draw_type)
        for sec in (sections or self.draw_sections()):
            st = dict(ib=None, tex={}, section=sec, own=False, vb=None)
            self._run(sec.lower(), st, ctx, 0)
        return dict(draws=ctx["draws"], unknown=sorted(ctx["unknown"]), errors=ctx["errors"],
                    bound=sorted(ctx["bound"]))

    def _lookup(self, ctx, name):
        n = name.lower()
        env = ctx["env"]
        if n in env:
            return env[n]
        short = n.rsplit("\\", 1)[-1]
        if self.namespace and n.startswith("\\" + self.namespace.lower() + "\\") and short in env:
            return env[short]
        if n == "draw_type":
            return ctx["draw_type"]
        ctx["unknown"].add(name)
        return 0.0

    def _expr(self, ctx, text, line_no):
        src = text.split(";")[0]
        src = src.replace("&&", " and ").replace("||", " or ").replace("===", "==").replace("!==", "!=")
        src = re.sub(r"@[\w\-\[\]\\.]+", "0", src)      # resource tests (@ps-t1 == @ResourceX) count as false
        src = re.sub(r"!(?!=)", " not ", src)
        src = _VAR.sub(lambda m: 'V("%s")' % m.group(0)[1:].replace("\\", "\\\\"), src)
        src = _IDENT.sub(lambda m: m.group(0) if m.group(0) in _PY_WORDS else 'V("%s")' % m.group(0), src)
        try:
            return float(eval(src, {"__builtins__": {}}, {"V": lambda n: self._lookup(ctx, n)}))
        except Exception as e:   # noqa: BLE001 - any bad expression counts as false and is reported
            ctx["errors"].append("line %d: %s (%s)" % (line_no, text, e))
            return 0.0

    def _run(self, sec, st, ctx, depth):
        if depth > 12 or sec not in self.sections:
            return
        stack = []          # each: [parent_active, any_branch_taken, this_active]
        for no, s in self.sections[sec]:
            low = s.lower()
            active = all(f[2] for f in stack)
            m = re.match(r"^(if|elif|else\s+if)\s+(.*)$", low)
            if m:
                cond = s[len(s) - len(s.lstrip()) + len(m.group(1)):].strip()
                if m.group(1) == "if":
                    ok = ctx["all"] or (active and self._expr(ctx, cond, no) != 0)
                    stack.append([active, ok, ok])
                elif stack:
                    f = stack[-1]
                    ok = ctx["all"] or (f[0] and not f[1] and self._expr(ctx, cond, no) != 0)
                    f[2] = ok
                    f[1] = f[1] or ok
                continue
            if low == "else":
                if stack:
                    f = stack[-1]
                    f[2] = ctx["all"] or (f[0] and not f[1])
                    f[1] = True
                continue
            if low == "endif":
                if stack:
                    stack.pop()
                continue
            if not active or "=" not in s:
                continue
            k, v = [x.strip() for x in s.split("=", 1)]
            kl = k.lower()
            if kl == "ib":
                st["ib"] = None if v.lower() == "null" else strip_ref(v)
                st["own"] = depth == 0      # ib set in the section itself, not in a shared command list
            elif re.match(r"^vb\d+$", kl):
                st["vb"] = strip_ref(v)      # explicit buffer swap (deferred draws)
            elif kl == "run":
                tgt = v.lower()
                if tgt.startswith("commandlist"):
                    self._run(tgt, st, ctx, depth + 1)
            elif kl.startswith("resource\\zzmi\\"):
                st["tex"][k.split("\\")[-1]] = strip_ref(v)
                ctx["bound"].add((k.split("\\")[-1], strip_ref(v)))
            elif re.match(r"^ps-t(\d+|\[.*\])$", kl):
                r = strip_ref(v)
                hit = [x for x in SLOTS if x.lower() in kl] or [x for x in SLOTS if x.lower() in r.lower()]
                for slot in hit[:1]:      # slot from the filter name in the key first, else from the resource name
                    st["tex"][slot] = r
                    ctx["bound"].add((slot, r))
            elif kl == "drawindexed":
                if v.lower().startswith("auto"):
                    count, first = None, 0
                else:
                    p = [x.strip() for x in v.split(",")]
                    try:
                        count, first = int(p[0]), int(p[1]) if len(p) > 1 else 0
                    except ValueError:
                        ctx["errors"].append("line %d: %s" % (no, s))
                        continue
                ctx["draws"].append(dict(section=st["section"], ib=st["ib"], own=st["own"], vb=st["vb"], count=count, first=first, line=no,
                                         textures={t: r for t, r in st["tex"].items()}))
            elif k.startswith("$") or kl.startswith(("local $", "global $")):
                name = k.split("$", 1)[1].lower()
                if not ctx["all"]:
                    ctx["env"][name] = self._expr(ctx, v, no)


def strip_ref(v):
    v = v.split(";")[0].strip()
    for pre in ("ref ", "copy ", "reference "):
        if v.lower().startswith(pre):
            v = v[len(pre):].strip()
    return v


def norm_res(res):
    """'ResourceX' as written in a command -> section key (lower). Namespaced forms keep only the last part."""
    r = strip_ref(res)
    if "\\" in r:
        r = r.rsplit("\\", 1)[-1]
    return r.lower()


def range_key(d):
    return (str(d["ib"]).lower(), d["first"], d["count"])


def main():
    ap = argparse.ArgumentParser(description="Read a ZZMI mod ini for preview rendering (read-only)")
    ap.add_argument("cmd", choices=["vars", "components", "draws"])
    ap.add_argument("ini")
    ap.add_argument("--set", action="append", default=[], metavar="name=value", help="toggle value for 'draws'")
    ap.add_argument("--all", action="store_true", help="draws: take every branch (all ranges that can be drawn)")
    a = ap.parse_args()
    ini = Ini(a.ini)
    if a.cmd == "vars":
        out = dict(namespace=ini.namespace, defaults=ini.defaults(), keys=ini.toggle_keys())
    elif a.cmd == "components":
        out = dict(components=ini.components(), draw_sections=ini.draw_sections(), textures=ini.textures())
    else:
        st = {}
        for kv in a.set:
            k, v = kv.split("=", 1)
            st[k] = float(v)
        out = ini.evaluate(st, all_branches=a.all)
        for d in out["draws"]:
            d["files"] = {t: ini.resource_file(r) for t, r in d["textures"].items() if t in SLOTS}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
