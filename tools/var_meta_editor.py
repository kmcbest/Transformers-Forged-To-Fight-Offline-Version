"""
Reusable Variable Scaling Metadata (var_meta) Logic & Tkinter Editor Widget
===========================================================================
1:1 port of the `var_meta` system in kmcbest.github.io/tftfr/bots.html:
  - `const` (白·常量): fixed value (white text in game)
  - `rank`  (黄·升阶): scales with rank/level (yellow text in progression edition, non-signature)
  - `sig`   (金·觉醒): scales with signature level (gold text in progression edition, signature only)

UX design:
  - Mutually exclusive binary toggle per ability:
      * signature     -> 白·常量 / 金·觉醒
      * non-signature -> 白·常量 / 黄·升阶
  - Side-by-side layout: left = highlighted preview, right = scrollable token rows.
"""

import re
import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional


TOKEN_RE = re.compile(
    r"([+-]?\d+(?:\.\d+)?)\s*(%|％|秒|s(?![A-Za-z0-9_])|层|次|击|连击|格|名|个|点)?",
    re.IGNORECASE,
)


def classify_ability_number_heuristic(
    text: str, start: int, end: int, num_str: str, unit: str, category: str, desc_en: str = ""
) -> Optional[str]:
    unit_norm = (unit or "").strip().lower()
    if unit_norm == "％":
        unit_norm = "%"
    prefix_ctx = text[max(0, start - 10):start]
    suffix_ctx = text[end:min(len(text), end + 12)]
    try:
        val = float(num_str.lstrip("+"))
    except ValueError:
        return None

    if not unit_norm and re.search(r"(SP|S|L|M|MP-?|T|v)\s*$", prefix_ctx, re.IGNORECASE):
        return None
    if unit_norm in ("层", "次", "击", "连击", "格", "名", "个", "点"):
        return "const"
    if prefix_ctx.endswith("第"):
        return "const"
    if re.search(r"(生命值|血量|HP)[<>＜＞=低于高于超过不足]*$", prefix_ctx) or (
        unit_norm == "%" and re.match(r"^(以上|以下|生命)", suffix_ctx)
    ):
        return "const"
    if unit_norm == "%" and abs(val - 100.0) < 1e-6 and re.search(r"(概率|几率|必定|必然)", suffix_ctx + prefix_ctx):
        return "const"

    en_dur_var = bool(re.search(r"\bfor\s+\{\{var_\d+\}\}", desc_en or "", re.IGNORECASE))
    en_has_var = bool(re.search(r"\{\{var_\d+\}\}", desc_en or ""))
    if unit_norm in ("秒", "s"):
        if en_dur_var and category == "signature":
            return "sig"
        return "const"
    if category == "signature":
        return "sig" if (unit_norm == "%" or en_has_var) else "const"
    if unit_norm == "%" or en_has_var:
        return "rank"
    return "const"


def extract_ability_numeric_tokens(desc_zh: str, category: str = "passive", desc_en: str = "") -> list:
    text = desc_zh or ""
    if not text:
        return []
    tokens = []
    for m in TOKEN_RE.finditer(text):
        start = m.start()
        if start > 0 and re.match(r"[A-Za-z0-9_.]", text[start - 1]):
            continue
        line_start = text.rfind("\n", 0, start) + 1
        if re.search(r"(^|[^:])//", text[line_start:start]):
            continue
        num_str = m.group(1)
        unit = m.group(2) or ""
        raw_full = m.group(0)
        end = start + len(raw_full)
        kind = classify_ability_number_heuristic(text, start, end, num_str, unit, category, desc_en)
        if kind is None:
            continue
        tokens.append({
            "start": start,
            "end": end,
            "raw": raw_full,
            "num": num_str,
            "unit": unit,
            "kind": kind,
            "min": "",
            "curve": None,
            "curve_col": "",
        })
    return tokens


def get_effective_ability_tokens(ab: dict) -> list:
    if not ab:
        return []
    fresh = extract_ability_numeric_tokens(
        ab.get("desc_zh") or "",
        ab.get("category") or "passive",
        ab.get("desc_en") or "",
    )
    var_meta = ab.get("var_meta") or {}
    saved = var_meta.get("tokens") if isinstance(var_meta, dict) and isinstance(var_meta.get("tokens"), list) else []
    if not saved:
        return fresh

    matched_idx = [-1] * len(fresh)
    used_saved = set()

    # Pass 1: exact raw match (same slot first)
    for idx, tok in enumerate(fresh):
        if idx < len(saved) and idx not in used_saved and saved[idx].get("raw") == tok["raw"]:
            matched_idx[idx] = idx
            used_saved.add(idx)
    for idx, tok in enumerate(fresh):
        if matched_idx[idx] >= 0:
            continue
        for j, s in enumerate(saved):
            if j not in used_saved and s.get("raw") == tok["raw"]:
                matched_idx[idx] = j
                used_saved.add(j)
                break

    # Pass 2: curve match or same-slot unit fallback
    for idx, tok in enumerate(fresh):
        if matched_idx[idx] >= 0:
            continue
        try:
            tok_val = float(str(tok["num"]).lstrip("+"))
        except ValueError:
            tok_val = None
        if tok_val is not None:
            for j, s in enumerate(saved):
                if j in used_saved:
                    continue
                if (s.get("unit") or "") == (tok.get("unit") or "") and isinstance(s.get("curve"), dict):
                    if any(abs(float(v) - tok_val) <= 0.25 for v in s["curve"].values()):
                        matched_idx[idx] = j
                        used_saved.add(j)
                        break
        if matched_idx[idx] < 0 and idx < len(saved) and idx not in used_saved:
            s = saved[idx]
            if (s.get("unit") or "") == (tok.get("unit") or "") or len(saved) == len(fresh):
                matched_idx[idx] = idx
                used_saved.add(idx)

    merged = []
    for idx, tok in enumerate(fresh):
        j = matched_idx[idx]
        if j >= 0:
            s = saved[j]
            merged.append({
                **tok,
                "kind": s.get("kind") or tok["kind"],
                "min": "" if s.get("min") is None else str(s.get("min")),
                "curve": s.get("curve") if isinstance(s.get("curve"), dict) else None,
                "curve_col": s.get("curve_col") or "",
            })
        else:
            merged.append(tok)
    return merged


def serialize_var_tokens(toks: list) -> list:
    out = []
    for t in toks:
        try:
            max_val = float(str(t["num"]).lstrip("+"))
        except ValueError:
            max_val = None
        min_raw = str(t.get("min", "")).strip()
        try:
            min_val = float(min_raw) if min_raw != "" else None
        except ValueError:
            min_val = None
        obj = {
            "raw": t["raw"],
            "max": max_val,
            "unit": t.get("unit") or "",
            "kind": t.get("kind") or "const",
            "min": min_val,
        }
        if isinstance(t.get("curve"), dict):
            obj["curve"] = t["curve"]
        if t.get("curve_col"):
            obj["curve_col"] = t["curve_col"]
        out.append(obj)
    return out


def build_var_meta(toks: list, prev_meta: Optional[dict] = None, audited: Optional[bool] = None) -> dict:
    pm = prev_meta if isinstance(prev_meta, dict) else {}
    return {
        "version": 1,
        "audited": bool(pm.get("audited")) if audited is None else bool(audited),
        "fandom_synced": bool(pm.get("fandom_synced")),
        "tokens": serialize_var_tokens(toks),
    }


class VarMetaEditorFrame(ttk.LabelFrame):
    """Side-by-side compact Tkinter panel mirroring bots.html's var_meta editor.

    Signature abilities show only [白·常量 | 金·觉醒];
    All other abilities show only [白·常量 | 黄·升阶].
    """

    def __init__(
        self,
        parent,
        title="变量审校",
        on_change: Optional[Callable[[dict], None]] = None,
        preview_height: int = 4,
    ):
        super().__init__(parent, text=title, padding=5)
        self.on_change = on_change
        self._ab: Optional[dict] = None
        self._tokens: list = []
        self._loading = False
        self._min_vars: list = []
        self._is_sig = False

        # Top legend + audited toggle
        top = ttk.Frame(self)
        top.pack(fill=tk.X, pady=(0, 3))
        tk.Label(top, text="白·常量", bg="#e5e7eb", fg="#1f2937", padx=5, pady=1, font=("Microsoft YaHei", 8)).pack(side=tk.LEFT, padx=(0, 3))
        self.lbl_var_legend = tk.Label(
            top, text="黄·升阶(成长版黄字)", bg="#fef08a", fg="#713f12", padx=5, pady=1, font=("Microsoft YaHei", 8)
        )
        self.lbl_var_legend.pack(side=tk.LEFT, padx=3)
        ttk.Label(top, text="（点击左侧高亮数字可直接切换）", foreground="#64748b", font=("Microsoft YaHei", 8)).pack(side=tk.LEFT, padx=(6, 0))

        self.btn_audited = ttk.Button(top, text="标为已核对", command=self._toggle_audited, width=13)
        self.btn_audited.pack(side=tk.RIGHT)

        # Side-by-side body: left = preview, right = scrollable token controls
        body = ttk.Frame(self)
        body.pack(fill=tk.BOTH, expand=True)
        body.columnconfigure(0, weight=1, uniform="vme")
        body.columnconfigure(1, weight=1, uniform="vme")
        body.rowconfigure(0, weight=1)

        # Left: inline colored preview
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.preview = tk.Text(
            left, height=preview_height, wrap=tk.WORD, font=("Microsoft YaHei", 9),
            bg="#f8fafc", relief=tk.SOLID, borderwidth=1, cursor="arrow"
        )
        prev_sb = ttk.Scrollbar(left, orient=tk.VERTICAL, command=self.preview.yview)
        self.preview.configure(yscrollcommand=prev_sb.set)
        self.preview.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        prev_sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.preview.tag_configure("kind_const", background="#e5e7eb", foreground="#111827")
        self.preview.tag_configure("kind_rank", background="#fef08a", foreground="#713f12")
        self.preview.tag_configure("kind_sig", background="#fbbf24", foreground="#451a03", font=("Microsoft YaHei", 9, "bold"))
        self.preview.configure(state=tk.DISABLED)

        # Right: scrollable token controls
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        self._canvas = tk.Canvas(right, height=110, highlightthickness=0, borderwidth=0)
        self._vsb = ttk.Scrollbar(right, orient=tk.VERTICAL, command=self._canvas.yview)
        self.ctrl_container = ttk.Frame(self._canvas)
        self._ctrl_win = self._canvas.create_window((0, 0), window=self.ctrl_container, anchor="nw")
        self._canvas.configure(yscrollcommand=self._vsb.set)
        self._canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._vsb.pack(side=tk.RIGHT, fill=tk.Y)

        self.ctrl_container.bind(
            "<Configure>",
            lambda e: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )
        self._canvas.bind(
            "<Configure>",
            lambda e: self._canvas.itemconfigure(self._ctrl_win, width=e.width),
        )
        self._canvas.bind("<Enter>", lambda e: self._canvas.bind_all("<MouseWheel>", self._on_mousewheel))
        self._canvas.bind("<Leave>", lambda e: self._canvas.unbind_all("<MouseWheel>"))

    def _on_mousewheel(self, event):
        try:
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except tk.TclError:
            pass

    def _var_kind(self) -> str:
        return "sig" if self._is_sig else "rank"

    def _update_legend(self):
        if self._is_sig:
            self.lbl_var_legend.configure(
                text="金·觉醒(成长版金字)", bg="#fbbf24", fg="#451a03", font=("Microsoft YaHei", 8, "bold")
            )
        else:
            self.lbl_var_legend.configure(
                text="黄·升阶(成长版黄字)", bg="#fef08a", fg="#713f12", font=("Microsoft YaHei", 8)
            )

    def clear(self, msg: str = "（选择一条能力/招牌/SP效果后自动提取数值变量）"):
        self._ab = None
        self._tokens = []
        self._min_vars = []
        self.btn_audited.configure(text="标为已核对", state=tk.DISABLED)
        self._set_preview_text(msg)
        for w in self.ctrl_container.winfo_children():
            w.destroy()

    def load_item(self, desc_zh: str, category: str, var_meta: Optional[dict], desc_en: str = ""):
        self._loading = True
        try:
            cat = category or "passive"
            self._is_sig = (cat == "signature")
            self._update_legend()
            self._ab = {
                "desc_zh": desc_zh or "",
                "category": cat,
                "desc_en": desc_en or "",
                "var_meta": var_meta if isinstance(var_meta, dict) else None,
            }
            self._tokens = get_effective_ability_tokens(self._ab)
            is_aud = bool((self._ab.get("var_meta") or {}).get("audited"))
            self.btn_audited.configure(
                text="✓ 变量已核对" if is_aud else "标为已核对",
                state=tk.NORMAL,
            )
            self._render_preview()
            self._render_controls()
        finally:
            self._loading = False

    def _set_preview_text(self, text: str):
        self.preview.configure(state=tk.NORMAL)
        self.preview.delete("1.0", tk.END)
        self.preview.insert("1.0", text)
        self.preview.configure(state=tk.DISABLED)

    def _render_preview(self):
        text = (self._ab or {}).get("desc_zh") or ""
        self.preview.configure(state=tk.NORMAL)
        self.preview.delete("1.0", tk.END)
        if not text:
            self.preview.insert(tk.END, "暂无中文描述，填入后自动抽取数值变量")
            self.preview.configure(state=tk.DISABLED)
            return
        pos = 0
        for idx, tok in enumerate(self._tokens):
            if tok["start"] > pos:
                self.preview.insert(tk.END, text[pos:tok["start"]])
            label = tok["raw"]
            if tok["kind"] != "const" and tok.get("min", "") != "":
                label += f" ({tok['min']}→{tok['num']})"
            tag = f"kind_{tok['kind']}"
            click_tag = f"tok_{idx}"
            self.preview.insert(tk.END, label, (tag, click_tag))
            self.preview.tag_bind(click_tag, "<Button-1>", lambda e, i=idx: self._toggle_kind(i))
            pos = tok["end"]
        if pos < len(text):
            self.preview.insert(tk.END, text[pos:])
        self.preview.configure(state=tk.DISABLED)

    def _render_controls(self):
        for w in self.ctrl_container.winfo_children():
            w.destroy()
        self._min_vars = []
        if not self._tokens:
            ttk.Label(self.ctrl_container, text="未检测到可标注数值", foreground="#64748b").pack(anchor=tk.W, pady=4)
            return

        active_var_k = self._var_kind()
        if active_var_k == "sig":
            choices = (
                ("const", "白·常量", "#e5e7eb", "#111827"),
                ("sig", "金·觉醒", "#fbbf24", "#451a03"),
            )
        else:
            choices = (
                ("const", "白·常量", "#e5e7eb", "#111827"),
                ("rank", "黄·升阶", "#fef08a", "#713f12"),
            )

        for idx, tok in enumerate(self._tokens):
            block = ttk.Frame(self.ctrl_container)
            block.pack(fill=tk.X, pady=2)

            row = ttk.Frame(block)
            row.pack(fill=tk.X)

            tk.Label(row, text=tok["raw"], width=7, anchor="w", font=("Microsoft YaHei", 9, "bold")).pack(side=tk.LEFT)

            for k, lbl, active_bg, active_fg in choices:
                is_sel = (tok["kind"] == k) or (k != "const" and tok["kind"] != "const")
                btn = tk.Button(
                    row, text=lbl, font=("Microsoft YaHei", 8, "bold" if is_sel else "normal"),
                    bg=active_bg if is_sel else "#f1f5f9",
                    fg=active_fg if is_sel else "#475569",
                    relief=tk.SUNKEN if is_sel else tk.RAISED,
                    borderwidth=1, padx=6, pady=0,
                    command=lambda i=idx, kind=k: self._set_kind(i, kind),
                )
                btn.pack(side=tk.LEFT, padx=1)

            min_var = tk.StringVar(value=str(tok.get("min", "")))
            self._min_vars.append(min_var)
            if tok["kind"] != "const":
                ttk.Label(row, text="Min:").pack(side=tk.LEFT, padx=(6, 1))
                ent = ttk.Entry(row, textvariable=min_var, width=7)
                ent.pack(side=tk.LEFT)
                ent.bind("<FocusOut>", lambda e, i=idx, v=min_var: self._set_min(i, v.get()))
                ent.bind("<Return>", lambda e, i=idx, v=min_var: self._set_min(i, v.get()))
                ttk.Label(row, text=f"→{tok['num']}", foreground="#475569").pack(side=tk.LEFT, padx=(2, 0))

            # Put Fandom curve detail neatly on a compact sub-line so narrow right column never truncates!
            curve = tok.get("curve")
            if tok["kind"] != "const" and isinstance(curve, dict) and len(curve) >= 2:
                ks = sorted(curve.keys(), key=lambda x: float(x) if re.match(r"^-?\d+(\.\d+)?$", str(x)) else 0)
                prefix = "Lv" if active_var_k == "sig" else "R"
                tip = " · ".join(f"{prefix}{k}:{curve[k]}{tok.get('unit','')}" for k in ks)
                ttk.Label(
                    block,
                    text=f"    📈 Fandom {len(ks)}档: {tip}",
                    foreground="#0369a1",
                    font=("Microsoft YaHei", 8),
                ).pack(anchor=tk.W)

    def _emit(self):
        if self._loading or self._ab is None:
            return
        meta = build_var_meta(self._tokens, self._ab.get("var_meta"))
        self._ab["var_meta"] = meta
        if self.on_change:
            self.on_change(meta)

    def _toggle_kind(self, idx: int):
        if not (0 <= idx < len(self._tokens)):
            return
        cur = self._tokens[idx]["kind"]
        nxt = self._var_kind() if cur == "const" else "const"
        self._set_kind(idx, nxt)

    def _set_kind(self, idx: int, kind: str):
        if not (0 <= idx < len(self._tokens)):
            return
        self._tokens[idx]["kind"] = kind
        self._render_preview()
        self._render_controls()
        self._emit()

    def _set_min(self, idx: int, val: str):
        if not (0 <= idx < len(self._tokens)):
            return
        cleaned = (val or "").strip()
        if str(self._tokens[idx].get("min", "")) == cleaned:
            return
        self._tokens[idx]["min"] = cleaned
        self._render_preview()
        self._emit()

    def _toggle_audited(self):
        if self._ab is None:
            return
        cur_aud = bool((self._ab.get("var_meta") or {}).get("audited"))
        meta = build_var_meta(self._tokens, self._ab.get("var_meta"), audited=not cur_aud)
        self._ab["var_meta"] = meta
        self.btn_audited.configure(text="✓ 变量已核对" if meta["audited"] else "标为已核对")
        if self.on_change:
            self.on_change(meta)
