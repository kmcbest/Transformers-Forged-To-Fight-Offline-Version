#!/usr/bin/env python3
"""
Generate an offline, self-contained HTML audit tool for classifying all numeric
values in the 49 migrated bot abilities as:
  - const (fixed gameplay constant, white text)
  - rank  (scales with Bot Star / Rank, yellow text)
  - sig   (scales with Signature Level, yellow/gold text)

Reads:
  - d:/Agent/tftf/Server/tftf_database.db (characters + character_abilities)
  - d:/Agent/tftf-darabat/mono310/launcher/shell/Tftf/Skills/Bots/*.cs
  - d:/Agent/tftf-darabat/Server/data/stat_modifiers.json

Outputs:
  - d:/Agent/tftf-darabat/tools/ability_variable_audit.html
"""
import glob
import html
import json
import os
import re
import sqlite3
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

DB_PATH = r"d:\Agent\tftf\Server\tftf_database.db"
BOTS_CS_DIR = r"d:\Agent\tftf-darabat\mono310\launcher\shell\Tftf\Skills\Bots"
STAT_MODS_PATH = r"d:\Agent\tftf-darabat\Server\data\stat_modifiers.json"
OUT_HTML = r"d:\Agent\tftf-darabat\tools\ability_variable_audit.html"

CATEGORY_ORDER = {
    "signature": 0,
    "passive": 1,
    "basic": 2,
    "sp1": 3,
    "sp2": 4,
    "sp3": 5,
}
CATEGORY_ZH = {
    "signature": "觉醒技 (Signature)",
    "passive": "被动技 (Passive)",
    "basic": "基础特性 (Basic)",
    "sp1": "SP1",
    "sp2": "SP2",
    "sp3": "SP3",
}

# Match numeric tokens with optional leading +/- and optional unit.
# Avoids SP1/SP2/SP3, L1-L4, M1-M4, v1.2, 13号, T-齿轮 etc. via post-filtering.
NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_.])([+-]?\d+(?:\.\d+)?)\s*(%|％|秒|s\b|层|次|击|连击|格|名|个|点)?",
    re.IGNORECASE,
)


def load_cs_bots():
    bots = []
    for path in sorted(glob.glob(os.path.join(BOTS_CS_DIR, "*.cs"))):
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        m_pre = re.search(r'BotPrefix\s*\{\s*get\s*\{\s*return\s*"([^"]+)"', src)
        m_zh = re.search(r'DisplayNameZh\s*\{\s*get\s*\{\s*return\s*"([^"]+)"', src)
        m_cls = re.search(r"class\s+(\w+)\s*:", src)
        mods_used = sorted(set(re.findall(r'ApplyBuff\([^,]+,\s*"([^"]+)"', src)))
        floats_used = sorted(set(re.findall(r"\b(\d+\.\d+f|\d+f)\b", src)))
        bots.append({
            "cs_file": os.path.basename(path),
            "class_name": m_cls.group(1) if m_cls else os.path.basename(path),
            "prefix": m_pre.group(1) if m_pre else "",
            "name_zh": m_zh.group(1) if m_zh else "",
            "mods_used": [m for m in mods_used if not m.startswith("gp_")],
            "float_sample": floats_used[:18],
        })
    return bots


def load_stat_modifiers():
    with open(STAT_MODS_PATH, "r", encoding="utf-8", errors="replace") as fh:
        data = json.load(fh)
    return data


def classify_number(text, start, end, num_str, unit, category, desc_en):
    """Heuristic pre-classification to reduce manual clicking."""
    unit_norm = (unit or "").strip().lower()
    if unit_norm == "％":
        unit_norm = "%"

    prefix_ctx = text[max(0, start - 10):start]
    suffix_ctx = text[end:min(len(text), end + 12)]
    val = float(num_str.lstrip("+"))

    # Skip technical tokens like SP1, L4, M2, MP-13, 13号, v8.0
    if re.search(r"(SP|S|L|M|MP-?|T|v)\s*$", prefix_ctx, re.IGNORECASE) and not unit_norm:
        return None
    if prefix_ctx.endswith("第") and unit_norm in ("击", "次", "层", "格"):
        unit_norm = unit_norm  # e.g. 第1击 -> const

    en_has_var = bool(re.search(r"\{\{var_\d+\}\}", desc_en or ""))
    en_has_dur_var = bool(re.search(r"\bfor\s+\{\{var_\d+\}\}", desc_en or "", re.IGNORECASE))

    # Definite mechanical constants
    if unit_norm in ("层", "次", "击", "连击", "格", "名", "个", "点"):
        return ("const", "计数/段数/格数上限通常为固定机制常量")
    if prefix_ctx.endswith("第"):
        return ("const", "动作序号为固定常量")

    # HP / distance thresholds (usually constant triggers unless signature)
    if re.search(r"(生命值|血量|HP)[<>＜＞=低于高于超过不足]*$", prefix_ctx) or (
        unit_norm == "%" and re.search(r"^(以上|以下|生命)", suffix_ctx)
    ):
        return ("const", "血线阈值通常为机制常量")

    # 100% triggers are almost always guaranteed mechanic constants
    if unit_norm == "%" and abs(val - 100.0) < 1e-6 and re.search(r"(概率|几率|必定|必然)", suffix_ctx + prefix_ctx):
        return ("const", "100% 必中概率通常为机制常量")

    # Durations
    if unit_norm in ("秒", "s"):
        if en_has_dur_var and category == "signature":
            return ("sig", "英文原版持续时间含 {{var}} 且在觉醒技中")
        if en_has_dur_var:
            return ("const", "默认先标常量（注：英文原版含 for {{var}}，请核实）")
        return ("const", "持续秒数通常为固定常量")

    # Signature percentages / scaling numbers
    if category == "signature":
        if unit_norm == "%" or en_has_var:
            return ("sig", "觉醒技百分比数值默认随 Signature 等级缩放")
        return ("const", "无%非模板数值，先标常量请核实")

    # Basic / Passive / SP1-3 percentages or English {{var}}
    if unit_norm == "%":
        return ("rank", "主动/被动百分比默认随星阶(Rank/Star)缩放")
    if en_has_var:
        return ("rank", "英文原版含 {{var}}，建议核对是否随星阶缩放")
    return ("const", "无单位数值先标常量，请按需切换")


def extract_tokens(desc_zh, category, desc_en):
    tokens = []
    if not desc_zh:
        return tokens
    for m in NUM_RE.finditer(desc_zh):
        num_str = m.group(1)
        unit = m.group(2) or ""
        res = classify_number(desc_zh, m.start(), m.end(), num_str, unit, category, desc_en)
        if res is None:
            continue
        kind, reason = res
        tokens.append({
            "start": m.start(),
            "end": m.end(),
            "raw": m.group(0),
            "num": num_str,
            "unit": unit,
            "default_kind": kind,
            "reason": reason,
        })
    return tokens


def build_data():
    cs_bots = load_cs_bots()
    stat_mods = load_stat_modifiers()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    chars = cur.execute(
        "SELECT bot_id, name_zh, name_en, faction, class FROM characters"
    ).fetchall()

    payload_bots = []
    stats = {"bots": 0, "abilities": 0, "tokens": 0, "en_var_abilities": 0}

    for bot in cs_bots:
        pref = bot["prefix"].lower()
        matched_chars = [c for c in chars if pref and pref in c[0].lower()]
        char_row = matched_chars[0] if matched_chars else None
        bot_id = char_row[0] if char_row else bot["prefix"]
        name_zh = char_row[1] if char_row else bot["name_zh"]
        name_en = char_row[2] if char_row else bot["class_name"]
        faction = char_row[3] if char_row else ""
        cls_name = char_row[4] if char_row else ""

        rows = cur.execute(
            """
            SELECT id, category, title_zh, title_en, desc_zh, desc_en, sort_order
            FROM character_abilities
            WHERE bot_id = ? AND category != 'synergy'
            ORDER BY sort_order ASC, id ASC
            """,
            (bot_id,),
        ).fetchall()

        rows.sort(key=lambda r: (CATEGORY_ORDER.get(r[1], 99), r[6] or 0, r[0]))

        related_mods = []
        for mid, mobj in stat_mods.items():
            if pref and (pref in mid.lower() or mid.lower().startswith(pref)):
                related_mods.append({
                    "id": mid,
                    "t": mobj.get("t", ""),
                    "m": mobj.get("m", 0),
                    "d": mobj.get("d", 0),
                    "c": mobj.get("c", 1.0),
                    "st": mobj.get("st", 1),
                })

        abilities = []
        for r in rows:
            ab_id, cat, t_zh, t_en, d_zh, d_en, _ = r
            d_zh = (d_zh or "").strip()
            d_en = (d_en or "").strip()
            has_en_var = bool(re.search(r"\{\{var_\d+\}\}", d_en))
            tokens = extract_tokens(d_zh, cat, d_en)
            if has_en_var:
                stats["en_var_abilities"] += 1
            stats["abilities"] += 1
            stats["tokens"] += len(tokens)
            abilities.append({
                "ability_id": str(ab_id),
                "category": cat,
                "category_zh": CATEGORY_ZH.get(cat, cat),
                "title_zh": t_zh or "",
                "title_en": t_en or "",
                "desc_zh": d_zh,
                "desc_en": d_en,
                "has_en_var": has_en_var,
                "tokens": tokens,
            })

        stats["bots"] += 1
        payload_bots.append({
            "bot_id": bot_id,
            "prefix": bot["prefix"],
            "cs_file": bot["cs_file"],
            "class_name": bot["class_name"],
            "name_zh": name_zh,
            "name_en": name_en,
            "faction": faction,
            "bot_class": cls_name,
            "mods_used": bot["mods_used"],
            "stat_mods": related_mods,
            "float_sample": bot["float_sample"],
            "abilities": abilities,
        })

    conn.close()
    return payload_bots, stats


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>49 角色技能变量审核表 — 成长版数值还原工具</title>
<style>
  :root {
    --bg: #0f131a;
    --panel: #171d27;
    --panel2: #1e2634;
    --border: #2c374b;
    --text: #e5ebf5;
    --muted: #8b9bb4;
    --const: #cbd5e1;
    --const-bg: #263144;
    --rank: #facc15;
    --rank-bg: rgba(250, 204, 21, 0.14);
    --sig: #f97316;
    --sig-bg: rgba(249, 115, 22, 0.16);
    --ok: #22c55e;
    --accent: #38bdf8;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    line-height: 1.55;
  }
  header {
    position: sticky;
    top: 0;
    z-index: 50;
    background: rgba(15, 19, 26, 0.96);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--border);
    padding: 12px 20px;
  }
  .top-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
    justify-content: space-between;
  }
  .title-block h1 { margin: 0; font-size: 18px; }
  .title-block .sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }
  input[type="text"], select {
    background: var(--panel2);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 6px 10px;
    border-radius: 6px;
    font-size: 13px;
  }
  button {
    cursor: pointer;
    border: 1px solid var(--border);
    background: var(--panel2);
    color: var(--text);
    padding: 6px 12px;
    border-radius: 6px;
    font-size: 13px;
    transition: 0.15s;
  }
  button:hover { border-color: var(--accent); }
  button.primary { background: #0284c7; border-color: #0ea5e9; color: #fff; font-weight: 600; }
  button.primary:hover { background: #0369a1; }
  button.done-btn.is-done { background: rgba(34, 197, 94, 0.2); border-color: var(--ok); color: #86efac; }
  .stats-bar {
    margin-top: 8px;
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    font-size: 12px;
    color: var(--muted);
    align-items: center;
  }
  .pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--panel2);
    border: 1px solid var(--border);
  }
  .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  .dot.const { background: var(--const); }
  .dot.rank { background: var(--rank); }
  .dot.sig { background: var(--sig); }
  main {
    max-width: 1280px;
    margin: 16px auto 60px;
    padding: 0 16px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .bot-card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    overflow: hidden;
  }
  .bot-card.reviewed { border-color: rgba(34, 197, 94, 0.45); }
  .bot-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    padding: 12px 16px;
    background: var(--panel2);
    border-bottom: 1px solid var(--border);
    cursor: pointer;
  }
  .bot-title { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .bot-title strong { font-size: 16px; }
  .tag {
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 4px;
    background: #253042;
    color: #9fb2cc;
    font-family: Consolas, monospace;
  }
  .tag.en-var { background: rgba(250, 204, 21, 0.16); color: var(--rank); border: 1px solid rgba(250, 204, 21, 0.35); }
  .bot-body { padding: 12px 16px; display: flex; flex-direction: column; gap: 12px; }
  .bot-card.collapsed .bot-body { display: none; }
  .ab-row {
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px;
    background: rgba(15, 19, 26, 0.45);
  }
  .ab-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 8px;
  }
  .ab-cat {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 4px;
    background: #1d4ed8;
    color: #fff;
  }
  .ab-cat.signature { background: #c2410c; }
  .ab-cat.passive { background: #0f766e; }
  .ab-cat.basic { background: #475569; }
  .ab-cols {
    display: grid;
    grid-template-columns: 1.15fr 1fr;
    gap: 12px;
  }
  @media (max-width: 900px) { .ab-cols { grid-template-columns: 1fr; } }
  .preview-box {
    background: #10151e;
    border: 1px solid #242e40;
    border-radius: 6px;
    padding: 10px 12px;
    font-size: 14px;
    white-space: pre-wrap;
  }
  .en-box {
    margin-top: 6px;
    font-size: 12px;
    color: var(--muted);
    white-space: pre-wrap;
    background: #0d1118;
    padding: 6px 8px;
    border-radius: 4px;
    border-left: 2px solid #334155;
  }
  .en-var-hl { color: var(--rank); font-weight: 700; }
  .tok-white { color: #f8fafc; font-weight: 600; background: rgba(255,255,255,0.06); padding: 0 3px; border-radius: 3px; }
  .tok-rank { color: var(--rank); font-weight: 700; background: var(--rank-bg); padding: 0 4px; border-radius: 3px; border-bottom: 1px dashed var(--rank); }
  .tok-sig { color: #fb923c; font-weight: 700; background: var(--sig-bg); padding: 0 4px; border-radius: 3px; border-bottom: 1px dashed var(--sig); }
  .tokens-list { display: flex; flex-direction: column; gap: 6px; }
  .tok-ctrl {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    padding: 6px 8px;
    border-radius: 6px;
    background: var(--panel2);
    border: 1px solid var(--border);
    font-size: 12px;
  }
  .tok-raw {
    min-width: 62px;
    font-weight: 700;
    font-family: Consolas, monospace;
    font-size: 13px;
  }
  .seg-btns { display: inline-flex; border-radius: 5px; overflow: hidden; border: 1px solid var(--border); }
  .seg-btns button {
    border: none;
    border-right: 1px solid var(--border);
    border-radius: 0;
    padding: 4px 8px;
    font-size: 12px;
    background: #141923;
    color: var(--muted);
  }
  .seg-btns button:last-child { border-right: none; }
  .seg-btns button.active-const { background: #334155; color: #fff; font-weight: 600; }
  .seg-btns button.active-rank { background: #854d0e; color: #fef08a; font-weight: 700; }
  .seg-btns button.active-sig { background: #9a3412; color: #ffedd5; font-weight: 700; }
  .min-input {
    width: 78px;
    padding: 3px 6px !important;
    font-size: 12px !important;
    font-family: Consolas, monospace;
  }
  .min-wrap { display: inline-flex; align-items: center; gap: 4px; color: var(--muted); }
  .hint-txt { color: var(--muted); font-size: 11px; flex: 1; min-width: 140px; }
  .tech-box {
    margin-top: 4px;
    font-size: 11px;
    color: var(--muted);
    background: #11161f;
    border: 1px dashed #2b3648;
    border-radius: 6px;
    padding: 8px 10px;
  }
  .mod-chip {
    display: inline-block;
    margin: 2px 4px 2px 0;
    padding: 1px 6px;
    border-radius: 4px;
    background: #1f2937;
    color: #93c5fd;
    font-family: Consolas, monospace;
  }
</style>
</head>
<body>
<header>
  <div class="top-row">
    <div class="title-block">
      <h1>49 角色技能变量审核表（成长版变量化改造工单）</h1>
      <div class="sub">左看游戏内效果（白字=常量 / 黄字=变量）与英文 <code>{{var_X}}</code> 线索，右侧点选归类与起步 Min 值，自动保存至浏览器本地，审完一键导出 JSON。</div>
    </div>
    <div class="controls">
      <input type="text" id="searchBox" placeholder="搜角色名 / bot_id / 技能..." />
      <select id="filterMode">
        <option value="all">显示全部 (49)</option>
        <option value="unreviewed">仅看未审核</option>
        <option value="en_var">仅看含英文 {{var}} 提示</option>
      </select>
      <button onclick="expandAll(true)">全部展开</button>
      <button onclick="expandAll(false)">全部折叠</button>
      <button onclick="importJsonFile()">导入 JSON</button>
      <input type="file" id="importInput" accept=".json" style="display:none" />
      <button class="primary" onclick="exportSpec()">导出 ability_scaling_spec.json</button>
    </div>
  </div>
  <div class="stats-bar" id="statsBar"></div>
</header>

<main id="app"></main>

<script>
const AUDIT_DATA = __AUDIT_JSON__;
const STORAGE_KEY = "tftf_ability_var_audit_v1";

let state = loadState();

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch (e) {}
  return { reviewed: {}, decisions: {} };
}

function saveState() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch (e) {}
}

function tokenKey(botId, abId, idx) {
  return botId + "::" + abId + "::" + idx;
}

function getDecision(botId, abId, idx, tok) {
  const k = tokenKey(botId, abId, idx);
  if (state.decisions[k]) return state.decisions[k];
  return { kind: tok.default_kind, min: "", note: "" };
}

function setDecision(botId, abId, idx, tok, patch) {
  const k = tokenKey(botId, abId, idx);
  const cur = getDecision(botId, abId, idx, tok);
  state.decisions[k] = Object.assign({}, cur, patch);
  saveState();
  renderStats();
  refreshAbilityPreview(botId, abId);
}

function toggleReviewed(botId, ev) {
  if (ev) ev.stopPropagation();
  state.reviewed[botId] = !state.reviewed[botId];
  saveState();
  const card = document.getElementById("bot-" + botId);
  if (card) {
    card.classList.toggle("reviewed", !!state.reviewed[botId]);
    if (state.reviewed[botId]) card.classList.add("collapsed");
    const btn = card.querySelector(".done-btn");
    if (btn) {
      btn.classList.toggle("is-done", !!state.reviewed[botId]);
      btn.textContent = state.reviewed[botId] ? "✓ 已审完" : "标记已审";
    }
  }
  renderStats();
}

function esc(s) {
  return (s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function highlightZh(botId, ab) {
  const text = ab.desc_zh || "";
  if (!ab.tokens || ab.tokens.length === 0) return esc(text);
  let out = "";
  let pos = 0;
  ab.tokens.forEach((tok, idx) => {
    if (tok.start > pos) out += esc(text.slice(pos, tok.start));
    const dec = getDecision(botId, ab.ability_id, idx, tok);
    const cls = dec.kind === "rank" ? "tok-rank" : (dec.kind === "sig" ? "tok-sig" : "tok-white");
    const minHint = (dec.kind !== "const" && dec.min) ? `(${esc(dec.min)}→${esc(tok.num)})` : "";
    out += `<span class="${cls}" title="${esc(dec.kind)}">${esc(tok.raw)}${minHint}</span>`;
    pos = tok.end;
  });
  if (pos < text.length) out += esc(text.slice(pos));
  return out;
}

function highlightEn(enText) {
  return esc(enText || "").replace(/\{\{var_\d+\}\}/g, m => `<span class="en-var-hl">${m}</span>`);
}

function refreshAbilityPreview(botId, abId) {
  const bot = AUDIT_DATA.find(b => b.bot_id === botId);
  if (!bot) return;
  const ab = bot.abilities.find(a => a.ability_id === abId);
  if (!ab) return;
  const el = document.getElementById("prev-" + botId + "-" + abId);
  if (el) el.innerHTML = highlightZh(botId, ab);
}

function renderStats() {
  let revBots = 0, constCnt = 0, rankCnt = 0, sigCnt = 0, totalTok = 0;
  AUDIT_DATA.forEach(bot => {
    if (state.reviewed[bot.bot_id]) revBots++;
    bot.abilities.forEach(ab => {
      ab.tokens.forEach((tok, idx) => {
        totalTok++;
        const k = getDecision(bot.bot_id, ab.ability_id, idx, tok).kind;
        if (k === "rank") rankCnt++;
        else if (k === "sig") sigCnt++;
        else constCnt++;
      });
    });
  });
  document.getElementById("statsBar").innerHTML = `
    <span class="pill">角色进度：<strong>${revBots} / ${AUDIT_DATA.length}</strong></span>
    <span class="pill"><span class="dot const"></span> 固定常量：<strong>${constCnt}</strong></span>
    <span class="pill"><span class="dot rank"></span> 升阶变量(黄字)：<strong>${rankCnt}</strong></span>
    <span class="pill"><span class="dot sig"></span> 觉醒变量(金字)：<strong>${sigCnt}</strong></span>
    <span class="pill">总计抽取数字：<strong>${totalTok}</strong></span>
  `;
}

function expandAll(open) {
  document.querySelectorAll(".bot-card").forEach(el => {
    el.classList.toggle("collapsed", !open);
  });
}

function renderApp() {
  const q = (document.getElementById("searchBox").value || "").trim().toLowerCase();
  const mode = document.getElementById("filterMode").value;
  const app = document.getElementById("app");
  let htmlOut = "";

  AUDIT_DATA.forEach(bot => {
    const isRev = !!state.reviewed[bot.bot_id];
    if (mode === "unreviewed" && isRev) return;
    if (mode === "en_var" && !bot.abilities.some(a => a.has_en_var)) return;
    if (q) {
      const hay = [bot.name_zh, bot.name_en, bot.bot_id, bot.cs_file]
        .concat(bot.abilities.map(a => a.title_zh + " " + a.desc_zh))
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return;
    }

    const enVarCnt = bot.abilities.filter(a => a.has_en_var).length;
    htmlOut += `<section class="bot-card ${isRev ? "reviewed collapsed" : ""}" id="bot-${esc(bot.bot_id)}">`;
    htmlOut += `<div class="bot-head" onclick="this.parentElement.classList.toggle('collapsed')">
      <div class="bot-title">
        <strong>${esc(bot.name_zh)}</strong>
        <span class="tag">${esc(bot.bot_id)}</span>
        <span class="tag">${esc(bot.cs_file)}</span>
        <span class="tag">技能 ${bot.abilities.length} 条</span>
        ${enVarCnt > 0 ? `<span class="tag en-var">含英文 {{var}} 提示 ${enVarCnt} 条</span>` : ""}
      </div>
      <div>
        <button class="done-btn ${isRev ? "is-done" : ""}" onclick="toggleReviewed('${esc(bot.bot_id)}', event)">
          ${isRev ? "✓ 已审完" : "标记已审"}
        </button>
      </div>
    </div>`;

    htmlOut += `<div class="bot-body">`;
    if (bot.abilities.length === 0) {
      htmlOut += `<div class="ab-row">本地数据库无该角色独立技能条目（属于换皮复用角色）。请直接参考下方 C# 与 stat_modifiers 数值定义。</div>`;
    }

    bot.abilities.forEach(ab => {
      htmlOut += `<div class="ab-row">
        <div class="ab-head">
          <div>
            <span class="ab-cat ${esc(ab.category)}">${esc(ab.category_zh)}</span>
            <strong style="margin-left:8px">${esc(ab.title_zh)}</strong>
            <span style="color:var(--muted);font-size:12px;margin-left:6px">${esc(ab.title_en)}</span>
          </div>
          ${ab.has_en_var ? `<span class="tag en-var">EN 原版标有 {{var}}</span>` : ""}
        </div>
        <div class="ab-cols">
          <div>
            <div class="preview-box" id="prev-${esc(bot.bot_id)}-${esc(ab.ability_id)}">${highlightZh(bot.bot_id, ab)}</div>
            ${ab.desc_en ? `<div class="en-box">${highlightEn(ab.desc_en)}</div>` : ""}
          </div>
          <div class="tokens-list">`;

      if (ab.tokens.length === 0) {
        htmlOut += `<div style="color:var(--muted);font-size:12px;padding:6px;">该条描述未抽取到需调整的数字。</div>`;
      } else {
        ab.tokens.forEach((tok, idx) => {
          const dec = getDecision(bot.bot_id, ab.ability_id, idx, tok);
          const safeBot = esc(bot.bot_id);
          const safeAb = esc(ab.ability_id);
          htmlOut += `<div class="tok-ctrl" data-bot="${safeBot}" data-ab="${safeAb}" data-idx="${idx}">
            <span class="tok-raw">${esc(tok.raw)}</span>
            <span class="seg-btns">
              <button class="${dec.kind === "const" ? "active-const" : ""}" onclick="pickKind(this,'const')">常量</button>
              <button class="${dec.kind === "rank" ? "active-rank" : ""}" onclick="pickKind(this,'rank')">升阶变量</button>
              <button class="${dec.kind === "sig" ? "active-sig" : ""}" onclick="pickKind(this,'sig')">觉醒变量</button>
            </span>
            <span class="min-wrap" style="display:${dec.kind === "const" ? "none" : "inline-flex"}">
              <span>Min:</span>
              <input class="min-input" type="text" value="${esc(dec.min)}" placeholder="默认曲线" oninput="updateMin(this)" />
              <span>→ Max:${esc(tok.num)}</span>
            </span>
            <span class="hint-txt">${esc(tok.reason)}</span>
          </div>`;
        });
      }
      htmlOut += `</div></div></div>`;
    });

    const modBadges = (bot.stat_mods || []).map(m =>
      `<span class="mod-chip" title="t=${esc(m.t)} c=${m.c} m=${m.m} d=${m.d}">${esc(m.id)} (m=${m.m}, d=${m.d}, c=${m.c})</span>`
    ).join("");
    htmlOut += `<div class="tech-box">
      <div><strong>对应配表 (stat_modifiers.json)：</strong> ${modBadges || "无独立条目"}</div>
      <div style="margin-top:4px;"><strong>C# 源码浮点常量采样 (${esc(bot.cs_file)})：</strong> ${esc((bot.float_sample || []).join(", "))}</div>
    </div>`;

    htmlOut += `</div></section>`;
  });

  app.innerHTML = htmlOut;
  renderStats();
}

function findTok(botId, abId, idx) {
  const bot = AUDIT_DATA.find(b => b.bot_id === botId);
  const ab = bot && bot.abilities.find(a => a.ability_id === abId);
  return ab && ab.tokens[idx];
}

function pickKind(btn, kind) {
  const row = btn.closest(".tok-ctrl");
  const botId = row.dataset.bot;
  const abId = row.dataset.ab;
  const idx = parseInt(row.dataset.idx, 10);
  const tok = findTok(botId, abId, idx);
  if (!tok) return;

  setDecision(botId, abId, idx, tok, { kind });
  const btns = row.querySelectorAll(".seg-btns button");
  btns[0].className = kind === "const" ? "active-const" : "";
  btns[1].className = kind === "rank" ? "active-rank" : "";
  btns[2].className = kind === "sig" ? "active-sig" : "";
  row.querySelector(".min-wrap").style.display = kind === "const" ? "none" : "inline-flex";
}

function updateMin(input) {
  const row = input.closest(".tok-ctrl");
  const botId = row.dataset.bot;
  const abId = row.dataset.ab;
  const idx = parseInt(row.dataset.idx, 10);
  const tok = findTok(botId, abId, idx);
  if (!tok) return;
  setDecision(botId, abId, idx, tok, { min: input.value.trim() });
}

function exportSpec() {
  const out = {
    schema_version: 1,
    generated_at: new Date().toISOString(),
    bots: {}
  };
  AUDIT_DATA.forEach(bot => {
    const botEntry = {
      name_zh: bot.name_zh,
      cs_file: bot.cs_file,
      class_name: bot.class_name,
      reviewed: !!state.reviewed[bot.bot_id],
      abilities: []
    };
    bot.abilities.forEach(ab => {
      const vars = [];
      ab.tokens.forEach((tok, idx) => {
        const dec = getDecision(bot.bot_id, ab.ability_id, idx, tok);
        vars.push({
          index: idx,
          raw: tok.raw,
          max_value: parseFloat(tok.num),
          unit: tok.unit,
          kind: dec.kind, // "const" | "rank" | "sig"
          min_value: dec.min !== "" && !isNaN(parseFloat(dec.min)) ? parseFloat(dec.min) : null
        });
      });
      botEntry.abilities.push({
        ability_id: ab.ability_id,
        category: ab.category,
        title_zh: ab.title_zh,
        desc_zh: ab.desc_zh,
        tokens: vars
      });
    });
    out.bots[bot.bot_id] = botEntry;
  });

  const blob = new Blob([JSON.stringify(out, null, 2)], { type: "application/json;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "ability_scaling_spec.json";
  a.click();
  URL.revokeObjectURL(a.href);
}

function importJsonFile() {
  document.getElementById("importInput").click();
}

document.getElementById("importInput").addEventListener("change", function (e) {
  const f = e.target.files && e.target.files[0];
  if (!f) return;
  const r = new FileReader();
  r.onload = function () {
    try {
      const parsed = JSON.parse(r.result);
      if (parsed && parsed.bots) {
        Object.keys(parsed.bots).forEach(botId => {
          const b = parsed.bots[botId];
          state.reviewed[botId] = !!b.reviewed;
          (b.abilities || []).forEach(ab => {
            (ab.tokens || []).forEach(t => {
              state.decisions[tokenKey(botId, ab.ability_id, t.index)] = {
                kind: t.kind || "const",
                min: t.min_value !== null && t.min_value !== undefined ? String(t.min_value) : ""
              };
            });
          });
        });
        saveState();
        renderApp();
        alert("导入成功！");
      }
    } catch (err) {
      alert("JSON 解析失败: " + err.message);
    }
  };
  r.readAsText(f, "utf-8");
});

document.getElementById("searchBox").addEventListener("input", renderApp);
document.getElementById("filterMode").addEventListener("change", renderApp);

renderApp();
</script>
</body>
</html>
"""


def main():
    bots, stats = build_data()
    json_str = json.dumps(bots, ensure_ascii=False).replace("</", "<\\/")
    html_out = HTML_TEMPLATE.replace("__AUDIT_JSON__", json_str)
    with open(OUT_HTML, "w", encoding="utf-8", errors="ignore") as fh:
        fh.write(html_out)
    print(f"Generated: {OUT_HTML}")
    print(
        f"Bots={stats['bots']} | Non-synergy abilities={stats['abilities']} "
        f"| Extracted numeric tokens={stats['tokens']} | Abilities with EN {{var}} hint={stats['en_var_abilities']}"
    )


if __name__ == "__main__":
    main()
