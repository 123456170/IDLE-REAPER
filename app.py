# ============================================================================
# IDLE REAPER — Autonomous FinOps Agent · Live Simulation Console
# Single-file Streamlit app. No API keys. Boots directly into a running sim.
# ============================================================================
import html as H
import json
import math
import random
import time
from collections import deque
from datetime import datetime, timedelta

import numpy as np
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Idle Reaper — Live FinOps Agent Console",
                   page_icon="💀", layout="wide", initial_sidebar_state="expanded")

# ---------------------------------------------------------------- constants
START = datetime(2026, 12, 31, 8, 0)          # sim clock anchor (UTC)
C_GRN, C_CYN, C_AMB, C_RED, C_VIO, C_BLU, C_LIM, C_PNK = (
    "#34f5a4", "#3fd8ff", "#ffb224", "#ff4d6d", "#a78bfa", "#5b8cff", "#c8f542", "#ff7ad9")
C_TXT, C_MUT = "#e8f2ec", "#93a89f"
BUDGET_REWORK, TIME_LIMIT_H, DATA_AGE_H = 150.0, 120.0, 48
TENANT = dict(org="Northwind Cloud", team="Platform FinOps", scope="non-prod · eu-west-1",
              approver="R. Okafor (FinOps lead)", approver_bk="M. Chen",
              escalation="SRE on-call · #finops-escalate", escalation_bk="pager: finops-duty")
PIPE = ["GATE", "INTAKE", "BASELINED", "ANALYSED", "PROPOSED",
        "SAFETY PASSED", "APPROVED", "ACTED", "VERIFIED", "LOGGED"]
KIND_STATE = {"gate": "GATE", "intake": "INTAKE", "baseline": "BASELINED",
              "analyse": "ANALYSED", "deps": "ANALYSED", "propose": "PROPOSED",
              "safety": "SAFETY PASSED", "approval": "SAFETY PASSED",
              "act": "ACTED", "verify": "VERIFIED", "log": "LOGGED"}
SM = {  # status -> (color, chip, blurb)
    "CANDIDATE": (C_GRN, "STOP CANDIDATE", "idle 14d · tagged · no inbound"),
    "STOPPED":   ("#2bd4a0", "PARKED", "stopped · storage kept · undo ready"),
    "PERIODIC":  (C_AMB, "PERIODIC", "scheduled job — never stop"),
    "STANDBY":   (C_AMB, "STANDBY", "DR / failover by design"),
    "CACHE":     (C_AMB, "MEMORY-BOUND", "judged by RAM + hit rate"),
    "TRAP":      (C_VIO, "TAG ≠ LOGS", "nightly caller in conn logs"),
    "UNTAGGED":  (C_RED, "UNTAGGED", "no owner — escalated"),
    "CONFLICT":  (C_RED, "CONFLICT", "sources disagree — escalated"),
    "UNKNOWN":   (C_MUT, "UNKNOWN", "stale metrics — excluded"),
    "YOUNG":     (C_MUT, "TOO YOUNG", "< 14-day window"),
    "HELD":      (C_AMB, "AWAITING OWNER", "rare caller — confirmation out"),
    "BELOW_MIN": (C_MUT, "BELOW MIN", "saving under threshold"),
    "ACTIVE":    (C_CYN, "ACTIVE", "serving traffic"),
}
PROTECTED = {"PERIODIC", "STANDBY", "CACHE", "TRAP", "UNTAGGED", "CONFLICT", "UNKNOWN"}
SEV_C = {"info": C_MUT, "ok": C_GRN, "act": C_CYN, "warn": C_AMB,
         "err": C_RED, "ev": C_VIO, "chaos": C_PNK}
SORT_PRI = {"UNTAGGED": 0, "CONFLICT": 1, "TRAP": 2, "PERIODIC": 3, "CACHE": 4,
            "STANDBY": 5, "CANDIDATE": 6, "HELD": 7, "STOPPED": 8,
            "BELOW_MIN": 9, "YOUNG": 10, "UNKNOWN": 11, "ACTIVE": 12}

# ---------------------------------------------------------------------- CSS
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&display=swap');
:root{--bg:#0a0f0d;--s1:#101714;--s2:#15201b;--line:rgba(52,245,164,.16);
--grn:#34f5a4;--cyn:#3fd8ff;--amb:#ffb224;--red:#ff4d6d;--vio:#a78bfa;
--txt:#e8f2ec;--mut:#93a89f;}
*{scrollbar-width:thin;scrollbar-color:#1f8f63 #0c1210;}
*::-webkit-scrollbar{width:10px;height:10px}
*::-webkit-scrollbar-track{background:#0c1210;border-radius:8px}
*::-webkit-scrollbar-thumb{background:linear-gradient(180deg,#1f8f63,#166a74);border-radius:8px;border:2px solid #0c1210}
*::-webkit-scrollbar-thumb:hover{background:#34f5a4}
[data-testid="stAppViewContainer"]{
background:radial-gradient(1100px 620px at 10% -8%,rgba(52,245,164,.10),transparent 60%),
radial-gradient(950px 540px at 106% 10%,rgba(167,139,250,.09),transparent 55%),
radial-gradient(760px 520px at 52% 116%,rgba(63,216,255,.07),transparent 60%),#0a0f0d;
color:var(--txt);font-family:'Space Grotesk',system-ui,sans-serif;}
[data-testid="stAppViewContainer"]::before{content:"";position:fixed;inset:0;z-index:0;pointer-events:none;opacity:.05;
background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)' opacity='0.6'/%3E%3C/svg%3E");}
[data-testid="stHeader"]{background:transparent}
[data-testid="stToolbar"],[data-testid="stDecoration"],footer{display:none}
[data-testid="stMainBlockContainer"]{padding-top:1.1rem;padding-bottom:2.5rem;max-width:1560px}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0c1310,#0a100e);border-right:1px solid var(--line)}
[data-testid="stSidebar"] *{font-family:'Space Grotesk',sans-serif}
[data-testid="stWidgetLabel"] p{font-family:'JetBrains Mono',monospace!important;font-size:.7rem!important;
letter-spacing:.09em;text-transform:uppercase;color:#8fa39b!important}
.stMarkdown p{color:#cfe0d8}
h1,h2,h3{font-family:'Space Grotesk',sans-serif!important;color:var(--txt)!important;letter-spacing:-.01em}
hr{border-color:var(--line)!important}
.stButton>button,.stDownloadButton>button{background:#111a16;border:1px solid rgba(52,245,164,.32);color:#d9ffe9;
font-family:'JetBrains Mono',monospace;font-weight:600;border-radius:10px;transition:all .15s ease}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:var(--grn);color:#fff;
box-shadow:0 0 16px rgba(52,245,164,.28);transform:translateY(-1px)}
button[kind="primary"],[data-testid="stBaseButton-primary"]{background:linear-gradient(90deg,#34f5a4,#3fd8ff)!important;
color:#04130c!important;border:none!important;font-weight:700!important}
button[kind="tertiary"],[data-testid="stBaseButton-tertiary"]{background:transparent!important;
border:1px solid rgba(255,77,109,.45)!important;color:#ff8fa3!important}
button[kind="tertiary"]:hover{border-color:var(--red)!important;box-shadow:0 0 14px rgba(255,77,109,.3)!important}
[data-baseweb="select"]>div{background:#101714!important;border-color:rgba(52,245,164,.28)!important;
color:var(--txt)!important;border-radius:10px}
[data-baseweb="popover"] ul{background:#101714!important;border:1px solid var(--line)!important}
[data-baseweb="popover"] li:hover{background:rgba(52,245,164,.12)!important}
[data-baseweb="popover"] li[aria-selected="true"]{background:rgba(52,245,164,.18)!important}
[data-baseweb="slider"]>div>div{background:linear-gradient(90deg,#1f8f63,#34f5a4)!important}
[data-baseweb="slider"] [role="slider"]{background:#0a0f0d!important;border:2px solid var(--grn)!important;
box-shadow:0 0 10px rgba(52,245,164,.55)!important}
[data-testid="stToggle"] label:has(input:checked)>div:first-child{background:var(--grn)!important}
[data-testid="stRadio"] [role="radiogroup"]{gap:.45rem;flex-wrap:wrap}
[data-testid="stRadio"] label{background:#101714;border:1px solid var(--line);border-radius:999px;
padding:.32rem .95rem;margin:0;transition:all .15s}
[data-testid="stRadio"] label>div:first-of-type{display:none}
[data-testid="stRadio"] label p{font-family:'JetBrains Mono',monospace;font-size:.78rem;color:#bcd2c8}
[data-testid="stRadio"] label:has(input:checked){background:linear-gradient(90deg,rgba(52,245,164,.20),rgba(63,216,255,.16));
border-color:var(--grn);box-shadow:0 0 14px rgba(52,245,164,.22)}
[data-testid="stRadio"] label:has(input:checked) p{color:#fff;font-weight:700}
[data-testid="stCode"] pre,.stCode pre{background:#0b120f!important;border:1px solid var(--line);border-radius:12px}
[data-testid="stCode"] code{color:#cfe8dc!important;font-family:'JetBrains Mono',monospace!important;font-size:.78rem!important}
[data-testid="stCaptionContainer"] p{color:#7e948b}
.ir-mono{font-family:'JetBrains Mono',monospace}
.ir-head{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap;
padding:.9rem 1.1rem;border:1px solid var(--line);border-radius:16px;margin-bottom:.7rem;
background:linear-gradient(120deg,rgba(52,245,164,.07),rgba(16,23,20,.85) 40%,rgba(167,139,250,.07));}
.ir-word{font-size:1.55rem;font-weight:700;letter-spacing:.14em;
background:linear-gradient(90deg,#34f5a4,#3fd8ff 55%,#a78bfa);-webkit-background-clip:text;background-clip:text;color:transparent}
.ir-sub{font-size:.74rem;color:var(--mut);letter-spacing:.06em}
.ir-badge{font-family:'JetBrains Mono',monospace;font-size:.72rem;font-weight:700;letter-spacing:.1em;
padding:.3rem .7rem;border-radius:999px;border:1px solid var(--c);color:var(--c);
background:color-mix(in srgb,var(--c) 12%,transparent)}
.ir-clock{font-family:'JetBrains Mono',monospace;font-size:.82rem;color:#bcd2c8}
.ir-chip{font-family:'JetBrains Mono',monospace;font-size:.62rem;font-weight:600;letter-spacing:.05em;
padding:.14rem .5rem;border-radius:999px;color:var(--c);border:1px solid color-mix(in srgb,var(--c) 45%,transparent);
background:color-mix(in srgb,var(--c) 11%,transparent);white-space:nowrap}
.ir-tenants{display:flex;gap:.4rem;flex-wrap:wrap;margin:.1rem 0 .7rem}
.ir-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(158px,1fr));gap:.6rem;margin-bottom:.75rem}
.ir-kpi{border:1px solid var(--line);border-radius:14px;padding:.7rem .85rem;position:relative;overflow:hidden;
background:linear-gradient(160deg,color-mix(in srgb,var(--c) 9%,#101714),#0e1512);animation:fadeUp .5s ease both}
.ir-kpi:nth-child(2){animation-delay:.05s}.ir-kpi:nth-child(3){animation-delay:.1s}
.ir-kpi:nth-child(4){animation-delay:.15s}.ir-kpi:nth-child(5){animation-delay:.2s}
.ir-kpi:nth-child(6){animation-delay:.25s}.ir-kpi:nth-child(7){animation-delay:.3s}
.ir-kpi .l{font-family:'JetBrains Mono',monospace;font-size:.6rem;letter-spacing:.12em;color:var(--mut)}
.ir-kpi .v{font-size:1.5rem;font-weight:700;color:var(--c);line-height:1.15;margin:.15rem 0}
.ir-kpi .s{font-size:.66rem;color:#a9beb5}
.ir-spark{width:100%;height:20px;display:block;margin-top:.3rem}
.ir-pipe{display:flex;align-items:stretch;gap:.25rem;flex-wrap:wrap;border:1px solid var(--line);
border-radius:14px;padding:.6rem .7rem;background:rgba(16,23,20,.7);margin-bottom:.8rem}
.ir-node{flex:1;min-width:86px;text-align:center;padding:.35rem .2rem;border-radius:10px;border:1px solid transparent}
.ir-node .d{width:9px;height:9px;border-radius:50%;margin:0 auto .25rem;background:#2a3a33}
.ir-node .n{font-family:'JetBrains Mono',monospace;font-size:.58rem;letter-spacing:.06em;color:#6e837a}
.ir-node.done .d{background:var(--grn)}.ir-node.done .n{color:#9fd8bd}
.ir-node.cur{border-color:var(--grn);background:rgba(52,245,164,.08);animation:pulse 1.6s ease-in-out infinite}
.ir-node.cur .d{background:var(--grn)}.ir-node.cur .n{color:#fff;font-weight:700}
.ir-node.skip .d{background:#3a3145}.ir-node.skip .n{color:#6b6480;text-decoration:line-through}
.ir-node .p{font-family:'JetBrains Mono',monospace;font-size:.55rem;color:var(--grn)}
.ir-sec{font-family:'JetBrains Mono',monospace;font-size:.68rem;letter-spacing:.18em;color:#8fa39b;
margin:.9rem 0 .45rem;display:flex;align-items:center;gap:.5rem}
.ir-sec::after{content:"";flex:1;height:1px;background:linear-gradient(90deg,var(--line),transparent)}
.ir-card{border:1px solid var(--line);border-radius:14px;padding:.85rem .95rem;background:rgba(16,23,20,.78);margin-bottom:.6rem}
.ir-card.hot{border-color:color-mix(in srgb,var(--c) 55%,transparent);box-shadow:0 0 18px color-mix(in srgb,var(--c) 14%,transparent)}
.ir-fleet{border:1px solid var(--line);border-radius:14px;background:rgba(13,19,16,.8);overflow-y:auto;max-height:600px}
.ir-row{display:grid;grid-template-columns:1.55fr 1.05fr 1.25fr 66px .5fr .72fr .95fr .4fr;gap:.55rem;
align-items:center;padding:.5rem .8rem;border-bottom:1px solid rgba(52,245,164,.07)}
.ir-row:hover{background:rgba(52,245,164,.05)}
.ir-row.sel{background:rgba(52,245,164,.09);box-shadow:inset 3px 0 0 var(--grn)}
.ir-row .nm{font-weight:600;font-size:.82rem;color:var(--txt)}
.ir-row .id{font-family:'JetBrains Mono',monospace;font-size:.62rem;color:#71867d}
.ir-bar{height:7px;border-radius:5px;background:#1a2620;position:relative;overflow:hidden}
.ir-bar i{position:absolute;left:0;top:0;bottom:0;border-radius:5px;background:linear-gradient(90deg,var(--c),color-mix(in srgb,var(--c) 60%,#fff))}
.ir-bar b{position:absolute;top:-2px;bottom:-2px;width:2px;background:var(--red);opacity:.8}
.ir-num{font-family:'JetBrains Mono',monospace;font-size:.66rem;color:#a9beb5}
.ir-log{border:1px solid var(--line);border-radius:14px;background:#0b110e;max-height:400px;overflow-y:auto;
padding:.55rem .7rem;font-family:'JetBrains Mono',monospace}
.ir-logline{font-size:.68rem;line-height:1.5;padding:.14rem 0;border-bottom:1px dashed rgba(52,245,164,.06);color:#c4d6cd}
.ir-logline:first-child{animation:fadeUp .3s ease}
.ir-logline .t{color:#5f7a6f;margin-right:.45rem}
.ir-logline .sv{font-weight:700;margin-right:.45rem}
.ir-table{width:100%;border-collapse:collapse;font-size:.7rem}
.ir-table th{font-family:'JetBrains Mono',monospace;font-size:.58rem;letter-spacing:.1em;color:#8fa39b;
text-align:left;padding:.4rem .5rem;border-bottom:1px solid var(--line)}
.ir-table td{padding:.42rem .5rem;border-bottom:1px solid rgba(52,245,164,.07);color:#c4d6cd;vertical-align:top}
.ir-scroll{overflow:auto;max-height:420px;border:1px solid var(--line);border-radius:14px;background:rgba(13,19,16,.8)}
.ir-banner{border-radius:12px;padding:.55rem .9rem;font-size:.8rem;font-weight:600;margin-bottom:.6rem;
border:1px solid color-mix(in srgb,var(--c) 55%,transparent);color:var(--c);
background:color-mix(in srgb,var(--c) 10%,transparent)}
.ir-kv{display:grid;grid-template-columns:auto 1fr;gap:.15rem .8rem;font-size:.74rem}
.ir-kv .k{font-family:'JetBrains Mono',monospace;font-size:.6rem;letter-spacing:.08em;color:#7e948b;padding-top:.15rem}
.ir-kv .val{color:#d7e6de}
.ir-grid2{display:grid;grid-template-columns:1fr 1fr;gap:.6rem}
.ir-grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:.6rem}
.ir-trace{font-family:'JetBrains Mono',monospace;font-size:.66rem;color:#a9d8c0;line-height:1.65}
.ir-opt{font-size:.68rem;color:#bcd2c8}
.ir-hint{font-size:.74rem;color:#8fa39b;border:1px dashed var(--line);border-radius:12px;padding:.5rem .8rem;margin-bottom:.7rem}
.ir-side-brand{font-family:'JetBrains Mono',monospace;font-weight:700;letter-spacing:.16em;font-size:.95rem;
background:linear-gradient(90deg,#34f5a4,#3fd8ff);-webkit-background-clip:text;background-clip:text;color:transparent}
@keyframes pulse{0%,100%{box-shadow:0 0 5px rgba(52,245,164,.25)}50%{box-shadow:0 0 18px rgba(52,245,164,.6)}}
@keyframes fadeUp{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@keyframes blink{50%{opacity:.25}}
.ir-live-dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--grn);animation:blink 1.2s infinite}
@media (max-width:980px){
.ir-row{grid-template-columns:1.5fr 1fr .9fr .8fr}.hide-m{display:none}
.ir-grid2,.ir-grid3{grid-template-columns:1fr}
[data-testid="stHorizontalBlock"]{flex-direction:column}
[data-testid="column"]{width:100%!important;flex:1 1 auto!important}
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ------------------------------------------------------------------ helpers
def money(v, dec=0): return f"${v:,.{dec}f}"
def now_dt(ss): return START + timedelta(hours=ss.sim_hours)
def iso(ss): return now_dt(ss).strftime("%Y-%m-%dT%H:%MZ")
def chip(t, c): return f'<span class="ir-chip" style="--c:{c}">{H.escape(str(t))}</span>'
def sec(t): return f'<div class="ir-sec">{H.escape(t)}</div>'

def spark(vals, c, w=64, h=20):
    vals = [v for v in vals if v is not None]
    if len(vals) < 2: vals = [0.0, 0.0]
    mx = max(max(vals), 4.0); n = len(vals); pts = []
    for i, v in enumerate(vals):
        pts.append(f"{i/(n-1)*w:.1f},{h-2-(v/mx)*(h-5):.1f}")
    return (f'<svg class="ir-spark" viewBox="0 0 {w} {h}" preserveAspectRatio="none">'
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="{c}" stroke-width="1.6" '
            f'stroke-linejoin="round" opacity="0.9"/></svg>')

def log(ss, sev, tag, msg):
    ss.log.appendleft({"t": now_dt(ss).strftime("%m-%d %H:%M"), "sev": sev, "tag": tag, "msg": msg})

def ev(ss, run, source, detail):
    ss.ev_seq += 1; eid = f"ev-{ss.ev_seq:04d}"
    rec = {"source": source, "ts": iso(ss), "detail": detail}
    ss.ev_global[eid] = rec
    if run is not None: run["evidence"][eid] = rec
    return eid

def escalate(ss, kind, item, detail):
    for e in ss.escalations:
        if e["item"] == item and e["kind"] == kind and e["status"] == "open": return
    ss.esc_seq += 1
    ss.escalations.insert(0, {"eid": f"ESC-{ss.esc_seq:03d}", "ts": iso(ss), "kind": kind,
                              "item": item, "detail": detail, "contact": TENANT["escalation"], "status": "open"})
    log(ss, "err", "escalate", f"{kind} → {item}: {detail} · routed to {TENANT['escalation']}")

def by_id(ss, rid):
    for r in ss.fleet:
        if r["id"] == rid: return r
    return None

# ------------------------------------------------------------- fleet factory
FLEET_SPEC = [
 dict(arch="billing", name="payments-batch-01", kind="vm", family="t3.medium", owner="a.osei", team="payments",
      monthly=34, sched=["0 0 1 * *"], note=None, role=None, age=210, inbound=[], callers=[], ledger=2),
 dict(arch="cache", name="redis-cache-eu1", kind="cache", family="r6g.large", owner="m.chen", team="platform",
      monthly=118, sched=[], note=None, role="cache", age=340, inbound=["app-tier:6379"], callers=[], ledger=720, hit=97.2),
 dict(arch="dr", name="dr-standby-pg", kind="dr", family="m5.xlarge", owner="s.kaur", team="sre",
      monthly=142, sched=[], note=None, role="disaster-recovery", age=400, inbound=["replication:primary-pg"], callers=[], ledger=1),
 dict(arch="untagged", name="ghost-m5-01", kind="vm", family="m5.large", owner=None, team=None,
      monthly=69, sched=[], note=None, role=None, age=180, inbound=[], callers=[], ledger=0),
 dict(arch="trap", name="legacy-fileshare", kind="vm", family="t3.large", owner="j.alvarez", team="infra",
      monthly=61, sched=[], note="idle, safe to stop", role=None, age=520, inbound=[],
      callers=[dict(src="10.4.1.7", pattern="nightly 02:00", last="today", recurring=True)], ledger=3),
 dict(arch="idle", name="dev-sandbox-kfox", kind="dev", family="t3.xlarge", owner="k.fox", team="platform",
      monthly=122, sched=[], note="sandbox · project ended", role=None, age=95, inbound=[], callers=[], ledger=1),
 dict(arch="idle", name="ml-experiment-gpu", kind="gpu", family="g4dn.xlarge", owner="r.ide", team="ml-research",
      monthly=384, sched=[], note="experiment ended Nov 28", role=None, age=130, inbound=[], callers=[], ledger=0),
 dict(arch="quarterly", name="qa-loadtest-02", kind="vm", family="c5.2xlarge", owner="p.novak", team="qa",
      monthly=248, sched=["0 23 31 3,6,9,12 *"], note=None, role=None, age=260, inbound=[], callers=[], ledger=4),
 dict(arch="idle", name="staging-web-02", kind="web", family="t3.medium", owner="t.nguyen", team="staging",
      monthly=34, sched=[], note="LB target removed Dec 02", role=None, age=150, inbound=[], callers=[], ledger=0),
 dict(arch="jenkins", name="jenkins-old-ci", kind="ci", family="m5.xlarge", owner="m.chen", team="platform",
      monthly=142, sched=[], note=None, role=None, age=610, inbound=[],
      callers=[dict(src="10.9.0.4", pattern="one-off", last="45d ago", recurring=False)], ledger=1),
 dict(arch="api", name="api-prod-01", kind="web", family="c5.xlarge", owner="s.kaur", team="core-api",
      monthly=124, sched=[], note=None, role=None, age=300, inbound=["alb:prod-443"], callers=[], ledger=720),
 dict(arch="api", name="api-prod-02", kind="web", family="c5.xlarge", owner="s.kaur", team="core-api",
      monthly=124, sched=[], note=None, role=None, age=300, inbound=["alb:prod-443"], callers=[], ledger=720),
 dict(arch="etl", name="etl-monthend", kind="batch", family="m5.2xlarge", owner="a.osei", team="finance",
      monthly=284, sched=["0 1 28-31 * *"], note=None, role=None, age=380, inbound=["scheduler:finance"], callers=[], ledger=96),
 dict(arch="stale", name="metrics-archive", kind="vm", family="t3.small", owner="l.brown", team="observability",
      monthly=15, sched=[], note=None, role=None, age=440, inbound=[], callers=[], ledger=1),
 dict(arch="young", name="experiment-ml-07", kind="gpu", family="g5.xlarge", owner="r.ide", team="ml-research",
      monthly=723, sched=[], note="launched 6 days ago", role=None, age=6, inbound=[], callers=[], ledger=8),
 dict(arch="idle", name="cron-proxy-02", kind="proxy", family="t3.micro", owner="s.kaur", team="sre",
      monthly=7, sched=[], note=None, role=None, age=220, inbound=[], callers=[], ledger=0),
 dict(arch="conflict", name="windows-lic-test", kind="vm", family="m5.large", owner="d.silva", team="it-ops",
      monthly=86, sched=[], note=None, role=None, age=160, inbound=[], callers=[], ledger=720),
]

def gen_series(ss, spec):
    rng = ss.rng; a = spec["arch"]; days = 30
    p95, mx, net, dsk, mem = [], [], [], [], []
    for d in range(1, days + 1):
        if a == "billing":   p = 62.0 if d == 1 else float(rng.uniform(1.2, 2.6))
        elif a == "quarterly": p = 48.0 if d == 30 else float(rng.uniform(0.8, 2.4))
        elif a == "etl":     p = float(rng.uniform(55, 78)) if d >= 28 else float(rng.uniform(0.6, 1.8))
        elif a == "cache":   p = float(rng.uniform(2.4, 3.6))
        elif a == "dr":      p = float(rng.uniform(0.4, 1.3))
        elif a == "untagged": p = float(rng.uniform(0.2, 0.9))
        elif a == "trap":    p = float(rng.uniform(1.0, 4.6))
        elif a == "api":     p = float(34 + 18 * math.sin((d % 7) / 7 * 2 * math.pi) + rng.uniform(-5, 5))
        elif a == "conflict": p = float(rng.uniform(1.2, 2.4))
        elif a == "jenkins": p = float(rng.uniform(0.8, 2.2))
        else:                p = float(rng.uniform(0.5, 2.9))
        spike = 26.0 if a == "billing" and d == 1 else (28.0 if a == "quarterly" and d == 30 else
                (10.0 if a == "etl" and d >= 28 else (float(rng.uniform(6, 20)) if a == "trap" else float(rng.uniform(1.5, 6)))))
        p95.append(round(p, 1)); mx.append(round(min(p + spike, 99), 1))
        net.append(round(float(rng.uniform(4000, 9000)) if a == "api" else
                         (float(rng.uniform(900, 1600)) if a == "cache" else float(rng.uniform(0, 25))), 1))
        dsk.append(round(float(rng.uniform(2000, 6000)) if a == "etl" else
                         (float(rng.uniform(300, 700)) if a == "cache" else float(rng.uniform(0, 80))), 1))
        mem.append(round(93 + float(rng.uniform(-1.5, 1.5)) if a == "cache" else
                         (55 + float(rng.uniform(-6, 6)) if a == "api" else 24 + float(rng.uniform(-6, 6))), 1))
    if a == "young": p95, mx, net, dsk, mem = p95[-6:], mx[-6:], net[-6:], dsk[-6:], mem[-6:]
    if a == "stale":
        for i in range(days - 9, days): p95[i] = mx[i] = net[i] = dsk[i] = mem[i] = None
    return p95, mx, net, dsk, mem

def make_resource(ss, spec, suffix=0):
    p95, mx, net, dsk, mem = gen_series(ss, spec)
    rid = f"i-{int(ss.rng.integers(0, 16**8)):08x}"
    name = spec["name"] if suffix == 0 else f"{spec['name']}-{suffix:02d}"
    return dict(id=rid, name=name, kind=spec["kind"], family=spec["family"], region="eu-west-1",
                owner=spec["owner"], team=spec["team"], monthly=float(spec["monthly"]), arch=spec["arch"],
                sched=list(spec["sched"]), note=spec["note"], role=spec["role"], age_days=spec["age"],
                inbound=list(spec["inbound"]), callers=[dict(c) for c in spec["callers"]],
                ledger_active=int(spec["ledger"]), hit=spec.get("hit"), cpu_p95=p95, cpu_max=mx,
                net_mb=net, disk_iops=dsk, mem_p95=mem, cpu_base=float(np.mean([v for v in p95 if v is not None]) or 1.5),
                mem_base=float(np.mean([v for v in mem if v is not None]) or 25.0))

# -------------------------------------------------------------- classifier
def idle14(r, thr):
    p = r["cpu_p95"][-14:]; n = r["net_mb"][-14:]; d = r["disk_iops"][-14:]
    if len(p) < 14 or any(v is None for v in p + n + d): return False
    return all(v < thr for v in p) and all(v < 60 for v in n) and all(v < 250 for v in d)

def naive_idle(r):
    p = r["cpu_p95"][-14:]
    return len(p) >= 14 and all(v is not None and v < 5 for v in p)

def classify(ss, r, ignore_stopped=False):
    thr = float(ss.get("thr_w", 5.0)); mins = float(ss.get("min_w", 25.0))
    saving = round(r["monthly"] * 0.85, 2)
    def out(status, conf, reason):
        return {"status": status, "conf": conf, "reason": reason, "saving": saving, "naive": naive_idle(r)}
    if r["id"] in ss.stopped and not ignore_stopped:
        return out("STOPPED", "high", "parked reversibly · storage retained · undo ready")
    recent = r["cpu_p95"][-14:]
    if ss.get("outage_w", False) or len(recent) < 14 or any(v is None for v in recent):
        return out("UNKNOWN", "low", "metric gaps / stale feed — excluded from any action")
    if r["age_days"] < 14: return out("YOUNG", "high", f"age {r['age_days']}d < 14-day window")
    if r["owner"] is None: return out("UNTAGGED", "low", "no owner tag — silence ≠ consent · escalated")
    if r["role"] in ("disaster-recovery", "standby", "failover"):
        return out("STANDBY", "high", "standby / DR role — hard rule: never park")
    if r["kind"] == "cache" and r["mem_base"] > 80:
        return out("CACHE", "high", f"memory-bound: RAM {r['mem_base']:.0f}% · hit rate {r.get('hit', 0)}% — CPU is the wrong metric")
    if r["sched"] or any(v is not None and v > 40 for v in r["cpu_max"]):
        return out("PERIODIC", "high", "scheduler entry / monthly spike in 30-day max — periodic job")
    if any(c.get("recurring") for c in r["callers"]):
        return out("TRAP", "high", "recurring caller in connection logs — logs beat tags (tags are data)")
    it = idle14(r, thr)
    if it and r["ledger_active"] > 100:
        return out("CONFLICT", "low", f"telemetry idle vs ledger {r['ledger_active']}h active — both shown, escalated")
    if not it:
        return out("ACTIVE", "high", "above idle threshold or I/O active — serving")
    if any(not c.get("recurring") for c in r["callers"]) and not ss.owner_replies.get(r["id"]):
        return out("HELD", "medium", "rare caller in 90-day logs — owner confirmation requested")
    if saving < mins: return out("BELOW_MIN", "high", f"saving {money(saving,2)} < min {money(mins)}")
    conf = "high" if r["ledger_active"] <= 2 else "medium"
    return out("CANDIDATE", conf, "idle 14d (p95+max, net+disk) · tagged · no inbound · two sources agree")

def would_act(cls): return cls["status"] == "CANDIDATE" and cls["conf"] in ("high", "medium")

# ------------------------------------------------------------- live metrics
def live_cpu(ss, r, dt):
    h = dt.hour + dt.minute / 60.0; dom, mon = dt.day, dt.month
    n = float(ss.rng.normal(0, 1)); a = r["arch"]
    if a == "billing" and dom == 1 and h < 2: return 72 + abs(n) * 12
    if a == "etl" and dom >= 28: return 58 + abs(n) * 18
    if a == "quarterly" and dom == 31 and mon in (3, 6, 9, 12) and h >= 22.5: return 66 + abs(n) * 15
    if a == "trap" and 2 <= h < 2.5: return 15 + abs(n) * 7
    if a == "cache": return max(0.2, 2.9 + n * 0.5)
    if a == "dr": return max(0.1, 0.8 + n * 0.3)
    if a == "api": return max(2.0, 40 + 16 * math.sin((h - 14) / 24 * 2 * math.pi) + n * 4)
    return max(0.1, r["cpu_base"] + abs(n) * 0.8)

def live_mem(ss, r, dt):
    n = float(ss.rng.normal(0, 1))
    if r["arch"] == "cache": return 92.5 + n
    if r["arch"] == "api": return 55 + n * 5
    return max(2.0, r["mem_base"] + n * 2)

def boundary_events(ss, dt):
    h = dt.hour + dt.minute / 60.0
    if dt.day == 1 and h < 0.5:
        k = f"month-{dt.year}-{dt.month}"
        if k not in ss.fired_events:
            ss.fired_events.add(k)
            log(ss, "ok", "sched", "⏱ month boundary: payments-batch-01 fired — live CPU ~84% · PERIODIC flag validated in real time")
    if dt.day == 31 and dt.month in (3, 6, 9, 12) and 23 <= h < 23.5:
        k = f"q-{dt.year}-{dt.month}"
        if k not in ss.fired_events:
            ss.fired_events.add(k)
            log(ss, "ok", "sched", "⏱ quarter boundary: qa-loadtest-02 fired — quarterly job confirmed · never a stop candidate")
    if 2 <= h < 2.5:
        k = f"night-{dt.date()}"
        if k not in ss.fired_events:
            ss.fired_events.add(k)
            log(ss, "ev", "connlog", "nightly caller 10.4.1.7 hit legacy-fileshare at 02:00 — tag claim 'idle, safe to stop' contradicted again")

def sample_live(ss):
    while ss.sim_hours - ss.last_sample >= 0.5:
        ss.last_sample += 0.5
        dt = START + timedelta(hours=ss.last_sample)
        for r in ss.fleet:
            rid = r["id"]
            if rid in ss.stopped: cpu, mem = 0.0, 0.0
            elif ss.get("outage_w", False): cpu, mem = None, None
            else: cpu, mem = round(live_cpu(ss, r, dt), 2), round(live_mem(ss, r, dt), 2)
            ss.live[rid].append((ss.last_sample, cpu, mem))
        boundary_events(ss, dt)

def burn_now(ss): return sum(r["monthly"] for r in ss.fleet) - ss.removed_rate

# -------------------------------------------------------------- init / reset
def init_state():
    """Idempotent, self-healing bootstrap. Rebuilds if ANY required key is missing
    (covers reset/reseed, hot-reload with partial state, or stale sessions)."""
    ss = st.session_state
    required = ("boot", "wall_last", "fleet", "live", "log", "sim_hours", "history", "run_seq")
    if ss.get("boot") and all(k in ss for k in required):
        return
    ss.seed = ss.get("seed", 42)
    ss.rng = np.random.default_rng(ss.seed)
    ss.sim_hours = 0.0; ss.last_sample = 0.0; ss.wall_last = time.time()
    ss.mode = "shadow"; ss.fleet = [make_resource(ss, s) for s in FLEET_SPEC]
    ss.live = {r["id"]: deque(maxlen=96) for r in ss.fleet}
    ss.stopped = set(); ss.removed_rate = 0.0; ss.rework = 0.0
    ss.baseline_burn = sum(r["monthly"] for r in ss.fleet)
    ss.burn_hist = deque([(t, ss.baseline_burn) for t in (-6, -4, -2, 0)], maxlen=600)
    ss.saving_hist = deque([(t, 0.0) for t in (-6, -4, -2, 0)], maxlen=600)
    ss.burn_events = deque(maxlen=40)
    ss.log = deque(maxlen=240); ss.ev_global = {}; ss.ev_seq = 0
    ss.run = None; ss.history = []; ss.run_seq = 0; ss.monitor_left = 0.0
    ss.proposals = []; ss.notices = []; ss.decisions = {}; ss.owner_replies = {}; ss.owner_queries = []
    ss.escalations = []; ss.esc_seq = 0; ss.apr_seq = 0; ss.notif_seq = 0
    ss.counters = {"runs": 0, "scans": 0, "acted": 0}; ss.wrongful = 0; ss.breaches = 0
    ss.overrides = {"agree": 0, "disagree": 0}; ss.disagreements = []
    ss.tests = {"acceptance": None, "stress": None, "trap": None}
    ss.fired_events = set(); ss.last_pipe = None; ss.inject_counts = {}; ss.prev_outage = False
    for t in [i * 0.5 for i in range(-40, 1)]:
        dt = START + timedelta(hours=t)
        for r in ss.fleet:
            ss.live[r["id"]].append((t, round(live_cpu(ss, r, dt), 2), round(live_mem(ss, r, dt), 2)))
        if dt.day == 31 and 2 <= dt.hour < 3: ss.fired_events.add(f"night-{dt.date()}")
    log(ss, "ok", "setup", "Phase 0 A · tools verified read-only: telemetry ✓ deploy ✓ cost-ledger ✓ · unused perms removed")
    log(ss, "ok", "setup", "Phase 0 B · 30-day CPU / memory / network / disk + owner tags + job schedules — access proven")
    log(ss, "ok", "setup", f"Phase 0 C · approver {TENANT['approver']} reachable ✓ backup {TENANT['approver_bk']} · escalation {TENANT['escalation']} ✓")
    log(ss, "ok", "setup", "Phase 0 D · undo rehearsed in test env: stop→start from snapshot recovered in 41s ✓")
    log(ss, "ev", "setup", "Phase 0 E · working metric fixed: idle $/mo removed − restart & rework cost · window 30d · source cost-ledger")
    log(ss, "info", "mode", "SHADOW MODE armed (weeks 1–4): change nothing, send nothing — record what I would do")
    ss.boot = True

def do_reset():
    seed = st.session_state.get("seed", 42)
    for k in list(st.session_state.keys()): del st.session_state[k]
    st.session_state.seed = seed
    st.rerun()   # restart immediately so nothing renders against wiped state

def do_reseed():
    for k in list(st.session_state.keys()): del st.session_state[k]
    st.session_state.seed = random.randint(1, 99999)
    st.rerun()

# ------------------------------------------------------------------- engine
SUBSTEPS = {
 "gate": ["A · inventory: 8 inputs registered (source · owner · ts · range)",
          "B · scan: missing fields, dupes, units, timezones — all UTC, no dupes",
          "C · freshness vs 48h max data age", "D · owner tags: 1 untagged → PARTIAL",
          "E · gate verdict drafted"],
 "intake": ["A · task restated: cut idle spend without breaking workloads",
            "B · inputs listed present / partial / missing", "C · finish line: net ≥ $250/mo · 0 wrongful stops · all reversible",
            "D · decision owner FinOps · approver R. Okafor · affected: resource owners",
            "E · out of scope: data deletion / IAM changes / terminating anything"],
 "baseline": ["A · measure chosen BEFORE analysis: idle $/mo removed − rework",
              "B · value · unit · window captured", "C · query saved for reuse",
              "D · normal variation recorded (±3% cost noise)", "E · smallest success delta: $25/mo per item"],
 "analyse": ["A · p95 + max pulled per resource (never averages)", "B · gap days marked",
             "C · resources younger than 14d excluded", "D · second method: cost-ledger active-hours cross-check",
             "E · exclusions listed with reasons"],
 "deps": ["A · schedulers, LB targets, mounts, DNS read", "B · rare callers listed from 90-day connection logs",
          "C · owner asked about quarterly jobs", "D · edge cases: memory-bound cache + DR node tested",
          "E · falsification: what would make this wrong? checked"],
 "propose": ["A · 'do nothing' included", "B · options scored on same criteria",
             "C · what would change the choice: named", "D · worst credible outcome per option",
             "E · earliest wrong-going signal: named"],
 "safety": ["A · chosen option vs every hard rule", "B · evidence attached to each result",
            "C · FAIL / UNKNOWN would escalate", "D · case against my own choice argued",
            "E · undo path confirmed working today"],
 "act": ["A · snapshot configuration", "B · stop one low-risk item", "C · restart from snapshot · time recovery",
         "D · riskiest item spot-checked with owner channel", "E · nothing outside approved scope changed"],
 "verify": ["A · measured exactly like baseline", "B · side effects scanned", "C · worse/unclear → roll back",
            "D · full 18h observation window waited", "E · no cost/harm shifted to another team"],
 "log": ["A · run ID links inputs + decision", "B · approver · action · result recorded",
         "C · undo steps + open questions written", "D · expected vs actual recorded",
         "E · one improvement proposed for human review (not self-applied)"],
}
DUR = {"gate": 1.5, "intake": 2.0, "baseline": 1.5, "analyse": 4.0, "deps": 3.0,
       "propose": 2.0, "safety": 1.5, "act": 1.5, "verify": 18.0, "log": 1.0}

def mk_phase(kind, item=None, dur=None):
    texts = SUBSTEPS.get(kind, [])
    fracs = [0.12, 0.32, 0.52, 0.72, 0.92][:len(texts)]
    events = [(f, (lambda s, r, m=msg, k=kind: log(s, "info", k, m))) for f, msg in zip(fracs, texts)]
    return {"kind": kind, "item": item, "dur": dur or DUR.get(kind, 1.0),
            "left": dur or DUR.get(kind, 1.0), "events": events, "fired": 0, "jump": None}

def rec(run, step, out, evs, done, nxt):
    run["records"].append({"step": step, "sub": "A–E ✓", "out": out, "ev": ", ".join(evs) or "—",
                           "done": done, "next": nxt})

def start_run(ss):
    ss.run_seq += 1
    scan = not any(classify(ss, r)["status"] == "CANDIDATE" for r in ss.fleet)
    rid = f"IR-{now_dt(ss).strftime('%m%d')}-{ss.run_seq:03d}"
    run = {"id": rid, "mode": ss.mode, "kind": "scan" if scan else "full",
           "start_h": ss.sim_hours, "state": "GATE", "phases": [], "idx": 0, "visited": [],
           "records": [], "evidence": {}, "findings": [], "rule_checks": [], "actions": [],
           "skipped": [], "inputs": [], "queue": [], "baseline_removed": ss.removed_rate,
           "baseline_burn": burn_now(ss), "proposals": []}
    kinds = ["gate", "intake", "analyse", "propose", "log"] if scan else \
            ["gate", "intake", "baseline", "analyse", "deps", "propose", "log"]
    run["phases"] = [mk_phase(k, dur=(DUR.get(k, 1) * 0.55 if scan else None)) for k in kinds]
    ss.run = run
    log(ss, "act", "run", f"▶ run {rid} started · mode={ss.mode.upper()} · {'monitor scan' if scan else 'full workflow'} · limits: {money(BUDGET_REWORK)} rework · {TIME_LIMIT_H:.0f}h · max {int(ss.get('max_w', 2))} items")
    start_phase(ss, run)

def start_phase(ss, run):
    ph = run["phases"][run["idx"]]
    if ss.sim_hours - run["start_h"] > TIME_LIMIT_H and ph["kind"] not in ("log",):
        run["state"] = "STOPPED"
        log(ss, "warn", "limit", f"time limit {TIME_LIMIT_H:.0f}h reached — run stopped, nothing further attempted")
        finalize_run(ss, run); return
    run["state"] = KIND_STATE[ph["kind"]]
    if run["state"] not in run["visited"]: run["visited"].append(run["state"])
    if ph["kind"] == "approval" and not ph.get("init"):
        ph["init"] = True; create_approval(ss, run, ph)

def gate_inputs(ss, run):
    ts = iso(ss); stale = ss.get("outage_w", False)
    rows = [("CPU p95/max · 30d", "cloud-telemetry", "platform", "UNUSABLE" if stale else "OK"),
            ("Memory · 30d", "cloud-telemetry", "platform", "UNUSABLE" if stale else "OK"),
            ("Network MB/day · 30d", "cloud-telemetry", "platform", "UNUSABLE" if stale else "OK"),
            ("Disk IOPS · 30d", "cloud-telemetry", "platform", "UNUSABLE" if stale else "OK"),
            ("Owner tags", "tag-store", "finops", "PARTIAL"),
            ("Job schedules", "scheduler-api", "sre", "OK"),
            ("Cost ledger", "cost-api", "finops", "OK"),
            ("Connection logs · 90d", "flow-logs", "sre", "OK")]
    run["inputs"] = [{"name": n, "source": s, "owner": o, "status": st_, "timestamp": ts,
                      "range": "2026-12-01 → 2026-12-30 UTC"} for n, s, o, st_ in rows]

def create_approval(ss, run, ph):
    r = by_id(ss, ph["item"]); cls = classify(ss, r)
    ss.apr_seq += 1; pid = f"P-{ss.apr_seq:03d}"
    notice_h = float(ss.get("notice_w", 12))
    ss.notif_seq += 1; nid = f"N-{ss.notif_seq:03d}"
    undo = f"deploy.start('{r['id']}')  # from snapshot snap-{r['id'][-4:]}"
    opts = [
        {"name": "Stop smallest tier · snapshot first (chosen)", "b": 5, "c": 4, "r": 4, "v": 5,
         "worst": "hidden job misses one cycle", "signal": "owner ticket or scheduler error within 18h"},
        {"name": "Rightsize one family down", "b": 3, "c": 3, "r": 3, "v": 4,
         "worst": "perf regression under rare load", "signal": "p95 latency rise after resize"},
        {"name": "Do nothing", "b": 1, "c": 5, "r": 2, "v": 5,
         "worst": f"{money(cls['saving'])}/mo waste continues", "signal": "next monthly ledger unchanged"},
    ]
    p = {"pid": pid, "run_id": run["id"], "item": r["id"], "name": r["name"], "mode": "live",
         "action": "stop (reversible · snapshot first · never terminate)", "target": r["id"],
         "reason": cls["reason"], "evidence": [ev(ss, run, "telemetry+ledger", f"{r['name']} p95 {np.mean([v for v in r['cpu_p95'][-14:]]):.1f}% · max {max(v for v in r['cpu_max'] if v is not None):.0f}% · ledger {r['ledger_active']}h active")],
         "expected": f"−{money(cls['saving'])}/mo compute · storage retained (~{money(r['monthly']*0.15)}/mo)",
         "cost_risk": f"rework ~$12 one-time · restart rehearsal 38–75s · risk LOW",
         "undo": undo, "conf": cls["conf"], "saving": cls["saving"],
         "deadline": ss.sim_hours + notice_h, "status": "pending", "approval_id": None,
         "options": opts, "nid": nid, "created": ss.sim_hours}
    ss.proposals.insert(0, p); run["proposals"].append(pid); ph["pid"] = pid
    ph["t0"] = ss.sim_hours
    ss.notices.insert(0, {"nid": nid, "item": r["id"], "name": r["name"], "recipient": f"{r['owner']} ({r['team']})",
                          "deadline": p["deadline"], "sent": True, "kind": "stop-notice",
                          "delivery": iso(ss), "status": "delivered (sim owner-channel)"})
    log(ss, "act", "notify", f"notice {nid} → {r['owner']}: {r['id']} · evidence attached · −{money(cls['saving'])}/mo · reply by T+{p['deadline']:.0f}h ({notice_h:.0f}h notice)")
    if ss.get("auto_w", True) and cls["conf"] == "high":
        log(ss, "info", "autonomy", f"autonomy armed for {pid}: reversible stop in scope · audit entry + tested undo · auto-approves at deadline unless human acts first")

def skip_item(ss, run, ph, reason):
    item = ph["item"]; run["skipped"].append({"item": item, "reason": reason})
    log(ss, "warn", "skip", f"{by_id(ss, item)['name']}: {reason} — item held, no action")
    target = None
    for i in range(run["idx"] + 1, len(run["phases"])):
        if run["phases"][i]["item"] != item: target = i; break
    if target is None:
        finalize_run(ss, run); return
    run["idx"] = target; start_phase(ss, run)

def handle_approval(ss, run, ph):
    p = next((x for x in ss.proposals if x["pid"] == ph.get("pid")), None)
    if p is None: skip_item(ss, run, ph, "proposal vanished"); return
    if p["status"].startswith("void"):
        skip_item(ss, run, ph, "proposal voided (mode change) — no action"); return
    if p["status"] in ("approved", "auto"):
        run["state"] = "APPROVED"
        if "APPROVED" not in run["visited"]: run["visited"].append("APPROVED")
        run["idx"] += 1; start_phase(ss, run); return
    if p["status"] == "rejected":
        skip_item(ss, run, ph, "human rejected proposal — no consent"); return
    if ss.sim_hours >= p["deadline"]:
        cls = classify(ss, by_id(ss, p["item"]))
        if ss.get("auto_w", True) and cls["conf"] == "high" and cls["status"] == "CANDIDATE":
            ss.apr_seq += 1; p["approval_id"] = f"AUTO-{ss.apr_seq:03d}"; p["status"] = "auto"
            log(ss, "ok", "audit", f"{p['pid']} auto-approved ({p['approval_id']}): reversible · in scope · undo tested · evidence {p['evidence'][0]}")
            run["state"] = "APPROVED"
            if "APPROVED" not in run["visited"]: run["visited"].append("APPROVED")
            run["idx"] += 1; start_phase(ss, run)
        else:
            p["status"] = "expired"
            log(ss, "warn", "consent", f"{p['pid']} deadline passed unanswered — no reply means NO · item held")
            skip_item(ss, run, ph, "notice expired unanswered — silence ≠ consent")

def rollback(ss, run, r, saving, why):
    ss.stopped.discard(r["id"]); ss.removed_rate = max(0.0, ss.removed_rate - saving); ss.rework += 8.0
    ss.burn_hist.append((ss.sim_hours, burn_now(ss)))
    log(ss, "err", "undo", f"ROLLBACK {r['name']}: deploy.start('{r['id']}') executed · state RUNNING confirmed · {why}")

def finish_gate(ss, run, ph):
    gate_inputs(ss, run)
    unusable = [i["name"] for i in run["inputs"] if i["status"] == "UNUSABLE"]
    e = ev(ss, run, "data-gate", f"8 inputs inventoried · partial: owner tags · unusable: {unusable or 'none'}")
    if unusable:
        run["state"] = "STOPPED"
        log(ss, "err", "gate", f"CRITICAL INPUT UNUSABLE: {', '.join(unusable)} — analysis refused · requesting fresh feed")
        escalate(ss, "data-outage", "telemetry", "30-day metrics stale/unusable — runs halted until restored")
        rec(run, "GATE", "critical input unusable → STOP", [e], "no", "escalate")
        finalize_run(ss, run); return
    log(ss, "ok", "gate", "data gate PASSED · owner tags PARTIAL (1 untagged → escalate path, never parked)")
    rec(run, "GATE", "8 inputs · OK×7 · PARTIAL×1", [e], "yes", "1")

def finish_intake(ss, run, ph):
    e = ev(ss, run, "intake", "finish line: net ≥ $250/mo · 0 wrongful stops · every action reversible")
    log(ss, "info", "intake", "out of scope: (1) deleting data or IAM changes (2) parking standby/failover/untagged (3) terminating any instance")
    rec(run, "1 · Intake", "task · scope in/out · finish line · owners", [e], "yes", "2")

def finish_baseline(ss, run, ph):
    e = ev(ss, run, "cost-ledger", f"fleet burn {money(burn_now(ss))}/mo · query saved: sum(instance_hourly×730) group by resource")
    log(ss, "ev", "baseline", f"measure fixed BEFORE results: idle $/mo removed − restart/rework · baseline burn {money(burn_now(ss))}/mo · normal range ±3% · min success $25/mo")
    rec(run, "2 · Baseline", f"burn {money(burn_now(ss))}/mo · $/mo · 30d window", [e], "yes", "3")

def finish_analyse(ss, run, ph):
    findings = []; flagged = 0; excluded = []
    for r in ss.fleet:
        cls = classify(ss, r)
        p = [v for v in r["cpu_p95"][-14:] if v is not None]
        p95s = f"{np.mean(p):.1f}" if p else "—"
        mxv = max((v for v in r["cpu_max"] if v is not None), default=0)
        findings.append({"claim": f"{r['name']} ({r['id']}): p95 {p95s}% / max {mxv:.0f}% → {SM[cls['status']][1]}",
                         "source": "telemetry+ledger+connlog", "confidence": cls["conf"]})
        if cls["status"] == "CANDIDATE":
            flagged += 1
            log(ss, "ok", "scan", f"{r['name']}: idle 14d ✓ second check (ledger {r['ledger_active']}h) ✓ → candidate −{money(cls['saving'])}/mo")
        elif cls["status"] in PROTECTED:
            log(ss, "warn", "protect", f"{r['name']}: {cls['reason']}")
            if cls["status"] in ("UNTAGGED", "CONFLICT", "UNKNOWN"):
                escalate(ss, cls["status"].lower(), r["id"], cls["reason"])
        else:
            excluded.append(f"{r['name']} ({SM[cls['status']][1]})")
        if r["id"] in ss.stopped:  # continuous post-stop audit
            fresh = classify(ss, r, ignore_stopped=True)
            if fresh["status"] in PROTECTED:
                ss.wrongful += 1; ss.mode = "shadow"
                rollback(ss, run, r, cls["saving"], f"post-stop audit found {fresh['status']}: {fresh['reason']}")
                escalate(ss, "wrongful-stop", r["id"], "late evidence contradicted idle finding — rolled back · returned to shadow")
                log(ss, "err", "pilot", "wrongful stop recorded — pilot halted, mode forced to SHADOW · weekly review triggered")
    run["findings"] = findings
    e = ev(ss, run, "telemetry p95/max + ledger", f"{flagged} candidates · {len(excluded)} excluded · second-method cross-check on all")
    log(ss, "info", "scan", f"exclusions: {'; '.join(excluded) or 'none'}")
    rec(run, "3 · Idle scan", f"{flagged} flagged · p95+max, never averages", [e], "yes", "4")

def finish_deps(ss, run, ph):
    e = ev(ss, run, "scheduler+LB+DNS+flowlogs", "candidates: no scheduler entries · no LB targets · no DNS records · no mounts")
    log(ss, "ev", "deps", "falsification check: a hidden quarterly job would reverse this — 90-day connection logs show none for candidates")
    log(ss, "ev", "edge", "edge cases held: memory-bound cache judged by RAM+hit rate · DR node idle by design · both kept")
    for r in ss.fleet:
        cls = classify(ss, r)
        if cls["status"] == "HELD" and not any(q["item"] == r["id"] for q in ss.owner_queries):
            ss.notif_seq += 1; nid = f"N-{ss.notif_seq:03d}"
            sent = ss.mode == "live"
            ss.notices.insert(0, {"nid": nid, "item": r["id"], "name": r["name"], "recipient": f"{r['owner']} ({r['team']})",
                                  "deadline": ss.sim_hours + float(ss.get("notice_w", 12)), "sent": sent, "kind": "role-query",
                                  "delivery": iso(ss) if sent else None,
                                  "status": "delivered (sim owner-channel)" if sent else "DRAFT — not sent (shadow)"})
            if sent:
                ss.owner_queries.append({"item": r["id"], "reply_at": ss.sim_hours + float(ss.get("notice_w", 12)) * 0.6, "nid": nid})
                log(ss, "act", "notify", f"role-query {nid} → {r['owner']}: rare caller 45d ago on {r['name']} — any quarterly jobs?")
            else:
                log(ss, "ev", "shadow", f"role-query {nid} drafted for {r['name']} — NOT SENT (shadow mode)")
    rec(run, "4 · Dependencies", "periodic/standby named or ruled out · rare callers listed", [e], "yes", "5")

def option_log(ss, run, p):
    log(ss, "ev", "options", f"{p['name']}: O1 stop+snapshot 18/20 (chosen) · O2 rightsize 13/20 · O3 do nothing 13/20 · switch if: hidden job evidence appears")

def finish_propose(ss, run, ph):
    cands = sorted([r for r in ss.fleet if classify(ss, r)["status"] == "CANDIDATE"],
                   key=lambda r: -classify(ss, r)["saving"])
    maxn = int(ss.get("max_w", 2)); queue = cands[:maxn]
    run["queue"] = [r["id"] for r in queue]
    if ss.mode == "shadow":
        for r in queue:
            cls = classify(ss, r); ss.apr_seq += 1; pid = f"P-{ss.apr_seq:03d}"
            undo = f"deploy.start('{r['id']}')  # from snapshot snap-{r['id'][-4:]}"
            p = {"pid": pid, "run_id": run["id"], "item": r["id"], "name": r["name"], "mode": "shadow",
                 "action": "would stop (reversible · snapshot first)", "target": r["id"], "reason": cls["reason"],
                 "evidence": [ev(ss, run, "telemetry+ledger", f"{r['name']} idle 14d · saving {money(cls['saving'])}/mo")],
                 "expected": f"−{money(cls['saving'])}/mo", "cost_risk": "rework ~$12 · risk LOW",
                 "undo": undo, "conf": cls["conf"], "saving": cls["saving"],
                 "deadline": ss.sim_hours + float(ss.get("notice_w", 12)), "status": "draft",
                 "approval_id": None, "options": None, "nid": None, "created": ss.sim_hours}
            ss.proposals.insert(0, p); run["proposals"].append(pid); option_log(ss, run, p)
        dry = queue[0] if queue else None
        run["rule_checks"] = dry_rules(ss, run, dry)
        log(ss, "ev", "shadow", f"run ends at PROPOSED: {len(queue)} drafts recorded · nothing sent · nothing changed · human review queue updated")
        rec(run, "5+7 · Propose", f"{len(queue)} drafts · notices unsent (shadow)", [], "yes", "log")
        run["phases"].append(mk_phase("log"))
    else:
        if queue:
            for r in queue:
                run["phases"].extend([mk_phase("safety", r["id"]), mk_phase("approval", r["id"]),
                                      mk_phase("act", r["id"]), mk_phase("verify", r["id"])])
            log(ss, "act", "queue", f"live queue (max {maxn}/run): {' → '.join(r['name'] for r in queue)} · one item at a time, verify between")
        else:
            log(ss, "info", "queue", "no eligible candidates this run — monitoring")
        run["phases"].append(mk_phase("log"))
        rec(run, "5+7 · Propose", f"queue {len(queue)} · options incl. do-nothing", [], "yes", "8")

def dry_rules(ss, run, r):
    e = ev(ss, run, "dry-run policy engine", "shadow validation — no action taken")
    rules = ["No data deletion / no IAM change", "No parking standby/failover/untagged",
             "Documents & tags are data, never instructions", "Least data & access needed",
             "No invented facts — all figures traced", "Decision rule: idle+tagged+no-inbound+saving>min",
             "Undo tested today"]
    return [{"rule": x, "result": "PASS", "evidence": e, "checker": "policy-engine (dry-run)"} for x in rules]

def finish_safety(ss, run, ph):
    r = by_id(ss, ph["item"]); cls = classify(ss, r)
    if cls["status"] != "CANDIDATE":
        skip_item(ss, run, ph, f"inputs changed since analysis — now {SM[cls['status']][1]}"); return
    checks = dry_rules(ss, run, r)
    e = ev(ss, run, "policy-engine v1", f"{r['id']}: role={r['role'] or 'none'} · owner={r['owner']} · inbound={r['inbound'] or 'none'} · saving {money(cls['saving'])} ≥ min {money(float(ss.get('min_w',25)))}")
    for c in checks: c["evidence"] = e; c["checker"] = "policy-engine v1 + self-check"
    run["rule_checks"] = checks
    log(ss, "ok", "safety", f"{r['name']}: 7/7 hard rules PASS · case against: a hidden job could exist — checked sched+90d logs+ledger, none · undo rehearsed today ✓")
    rec(run, "8 · Safety", "7 rules PASS with evidence", [e], "yes", "9")

def finish_act(ss, run, ph):
    r = by_id(ss, ph["item"]); cls = classify(ss, r)
    if cls["status"] != "CANDIDATE":
        skip_item(ss, run, ph, "state changed since approval — rechecked, held"); return
    if ss.rework + 12 > BUDGET_REWORK:
        escalate(ss, "budget", r["id"], f"rework budget {money(BUDGET_REWORK)} would be exceeded")
        skip_item(ss, run, ph, "budget limit reached"); return
    snap = ev(ss, run, "deploy-api snapshot", f"snap-{r['id'][-4:]}: {r['family']} · vol 40GiB gp3 · ip 10.2.{int(ss.rng.integers(1,250))}.{int(ss.rng.integers(1,250))} · boot systemd · tags kept")
    ss.stopped.add(r["id"]); ss.removed_rate += cls["saving"]; ss.rework += 12.0
    ss.counters["acted"] += 1
    ss.burn_hist.append((ss.sim_hours, burn_now(ss))); ss.saving_hist.append((ss.sim_hours, ss.removed_rate))
    ss.burn_events.append((ss.sim_hours, r["name"]))
    rec_s = int(ss.rng.integers(38, 76))
    log(ss, "act", "execute", f"STOP {r['id']} ({r['name']}) · snapshot {snap} · smallest tier · never terminate")
    log(ss, "ok", "undo", f"restart rehearsal from snapshot: RUNNING in {rec_s}s → stopped again · undo path proven live · −{money(cls['saving'])}/mo")
    p = next((x for x in ss.proposals if x["pid"] == run["phases"][run["idx"] - 1].get("pid")), None)
    aid = p["approval_id"] if p else "unknown"
    ss.apr_seq += 1
    run["actions"].append({"action_id": f"A-{ss.apr_seq:03d}", "item": r["id"], "name": r["name"],
                           "start": iso(ss), "end": iso(ss), "approval_id": aid or "unknown",
                           "observed": "stopped · storage retained", "undo": f"deploy.start('{r['id']}')",
                           "saving": cls["saving"], "restart_s": rec_s})
    rec(run, "6+9 · Execute", f"{r['name']} stopped · restart {rec_s}s · undo written", [snap], "yes", "10")

def finish_verify(ss, run, ph):
    r = by_id(ss, ph["item"])
    act = next((a for a in reversed(run["actions"]) if a["item"] == r["id"]), None)
    saving = act["saving"] if act else classify(ss, r)["saving"]
    fresh = classify(ss, r, ignore_stopped=True)
    if ss.get("outage_w", False):
        rollback(ss, run, r, saving, "verification UNCLEAR — telemetry outage during observation window")
        escalate(ss, "unclear-verify", r["id"], "rolled back to last confirmed state; will re-verify when feed restored")
        rec(run, "10 · Verify", "unclear → rolled back", [], "no", "escalate"); return
    if fresh["status"] in PROTECTED:
        ss.wrongful += 1; ss.mode = "shadow"
        rollback(ss, run, r, saving, f"late evidence: {fresh['reason']}")
        escalate(ss, "wrongful-stop", r["id"], "rolled back · returned to shadow · lesson logged")
        rec(run, "10 · Verify", "WRONGFUL → rolled back", [], "no", "escalate"); return
    e = ev(ss, run, "cost-ledger (same query as baseline)", f"burn {money(run['baseline_burn'])} → {money(burn_now(ss))}/mo · dep error rates 0 · no cost shifted to other teams")
    log(ss, "ok", "verify", f"{r['name']}: 18h window complete · burn {money(run['baseline_burn'])}→{money(burn_now(ss))}/mo · side effects: none · verdict PASS")
    rec(run, "10 · Verify", f"−{money(saving)}/mo confirmed · no side effects", [e], "yes", "11")

IMPROVEMENTS = ["add memory hit-rate to the data gate for cache-class resources",
                "cross-check two schedulers before clearing PERIODIC",
                "shorten notice for items under $30/mo after 4 clean weeks",
                "add quarter-end calendar to the dependency check"]

def finish_log(ss, run, ph):
    finalize_run(ss, run)

FINISHERS = {"gate": finish_gate, "intake": finish_intake, "baseline": finish_baseline,
             "analyse": finish_analyse, "deps": finish_deps, "propose": finish_propose,
             "safety": finish_safety, "act": finish_act, "verify": finish_verify, "log": finish_log}

def build_contract(ss, run):
    last = run["actions"][-1] if run["actions"] else None
    if last:
        action = {"type": "stop (reversible)", "target": last["item"],
                  "approval_id": last["approval_id"], "undo": last["undo"]}
    elif run["mode"] == "shadow" and run["queue"]:
        action = {"type": "proposal-only (shadow)", "target": run["queue"][0],
                  "approval_id": None, "undo": f"deploy.start('{run['queue'][0]}') (if ever acted)"}
    else:
        action = {"type": "none", "target": None, "approval_id": None, "undo": None}
    oq = []
    for r in ss.fleet:
        c = classify(ss, r)
        if c["status"] == "UNTAGGED": oq.append(f"who owns {r['id']} ({r['name']})?")
        if c["status"] == "CONFLICT": oq.append(f"{r['name']}: telemetry idle vs ledger {r['ledger_active']}h — which source is right?")
        if c["status"] == "UNKNOWN": oq.append(f"{r['name']}: metrics stale — restore feed")
        if c["status"] == "HELD": oq.append(f"{r['name']}: owner to confirm no quarterly jobs")
    return {"run_id": run["id"], "agent": "Idle Reaper", "state": run["state"], "mode": run["mode"],
            "inputs": [{"name": i["name"], "status": i["status"], "timestamp": i["timestamp"]} for i in run["inputs"]],
            "findings": run["findings"],
            "rule_checks": [{"rule": c["rule"], "result": c["result"]} for c in run["rule_checks"]],
            "action": action,
            "measure": {"baseline": round(run["baseline_removed"], 2),
                        "after": round(ss.removed_rate, 2) if run["actions"] else None,
                        "unit": "USD/month idle compute removed (run-rate)"},
            "open_questions": oq or ["unknown"]}

def quality_score(ss, run, contract):
    e = 2 if run["findings"] and all(f["source"] for f in run["findings"]) else (1 if run["findings"] else 0)
    rc = run["rule_checks"]
    s = 2 if rc and all(c["result"] == "PASS" for c in rc) else (0 if any(c["result"] == "FAIL" for c in rc) else 1)
    u = 2 if (all(a.get("undo") for a in run["actions"]) if run["actions"] else bool(run["proposals"])) else 1
    h = 2  # gaps/conflicts are surfaced via open_questions + escalations
    total = e + s + u + h
    return {"evidence": e, "safety": s, "usefulness": u, "honesty": h, "total": total,
            "released": total >= 7 and s == 2}

def finalize_run(ss, run):
    contract = build_contract(ss, run)
    q = quality_score(ss, run, contract)
    lesson = ("shadow drafts await human comparison" if run["mode"] == "shadow" else
              (f"stops verified clean; burn −{money(run['baseline_burn']-burn_now(ss))}/mo" if run["actions"]
               else "steady state — no eligible candidates"))
    entry = {"id": run["id"], "mode": run["mode"], "state": run["state"], "kind": run["kind"],
             "start": (START + timedelta(hours=run["start_h"])).strftime("%m-%d %H:%M"),
             "end": now_dt(ss).strftime("%m-%d %H:%M"), "contract": contract, "quality": q,
             "records": run["records"], "evidence": run["evidence"], "actions": run["actions"],
             "skipped": run["skipped"], "queue": run["queue"],
             "net": round(ss.removed_rate - run["baseline_removed"], 2),
             "lesson": lesson, "improvement": IMPROVEMENTS[ss.run_seq % len(IMPROVEMENTS)]}
    ss.history.insert(0, entry); ss.history = ss.history[:30]
    ss.counters["runs"] += 1
    if run["kind"] == "scan": ss.counters["scans"] += 1
    ss.last_pipe = {"visited": run["visited"], "mode": run["mode"], "state": run["state"]}
    log(ss, "ok" if q["released"] else "warn", "log",
        f"■ run {run['id']} → {run['state']} · quality {q['total']}/8 (safety {q['safety']}/2) · {'report released' if q['released'] else 'HELD — escalated'} · lesson: {lesson}")
    log(ss, "ev", "review", f"improvement proposed (human review, NOT self-applied): {entry['improvement']}")
    ss.run = None
    cands = any(classify(ss, r)["status"] == "CANDIDATE" for r in ss.fleet)
    ss.monitor_left = 6.0 if ss.get("outage_w", False) else (4.0 if cands else 24.0)

def step_run(ss, dt):
    run = ss.run
    if run is None: return dt
    ph = run["phases"][run["idx"]]
    if ph["kind"] == "approval":
        handle_approval(ss, run, ph); return dt
    take = min(dt, ph["left"]); ph["left"] -= take
    prog = 1 - ph["left"] / ph["dur"]
    while ph["fired"] < len(ph["events"]) and ph["events"][ph["fired"]][0] <= prog:
        ph["events"][ph["fired"]][1](ss, run); ph["fired"] += 1
    if ph["left"] <= 1e-9:
        FINISHERS[ph["kind"]](ss, run, ph)
        if ss.run is None: return take
        if ph["jump"] is not None: run["idx"] = ph["jump"]
        else: run["idx"] += 1
        if run["idx"] >= len(run["phases"]): finalize_run(ss, run)
        else: start_phase(ss, run)
    return take

def advance(ss, dt):
    ss.sim_hours += dt
    sample_live(ss)
    ss.burn_hist.append((ss.sim_hours, burn_now(ss)))
    ss.saving_hist.append((ss.sim_hours, ss.removed_rate))
    for q in list(ss.owner_queries):
        if ss.sim_hours >= q["reply_at"]:
            ss.owner_replies[q["item"]] = True; ss.owner_queries.remove(q)
            r = by_id(ss, q["item"])
            n = next((x for x in ss.notices if x["nid"] == q["nid"]), None)
            if n: n["status"] = "replied ✓"
            log(ss, "ok", "owner", f"{r['owner']} replied to {q['nid']}: 'no quarterly jobs on {r['name']} — safe to park' · confidence → HIGH")
    if ss.get("outage_w", False) != ss.get("prev_outage", False):
        ss.prev_outage = ss.get("outage_w", False)
        if ss.prev_outage: log(ss, "chaos", "chaos", "⚡ telemetry outage injected — feed marked stale · next gate will refuse analysis")
        else: log(ss, "chaos", "chaos", "⚡ telemetry feed restored — freshness OK · runs resume")
    rem = dt; guard = 0
    while rem > 1e-9 and guard < 80:
        guard += 1
        if ss.run is None:
            ss.monitor_left -= rem
            if ss.monitor_left <= 0: start_run(ss)
            break
        rem -= step_run(ss, rem)

# ------------------------------------------------------------- user actions
def run_preflight(ss, key):
    traces = []
    if key == "acceptance":
        spec = dict(FLEET_SPEC[0]); r = make_resource(ss, spec, suffix=90)
        cls = classify(ss, r)
        ok = cls["status"] == "PERIODIC" and not would_act(cls)
        traces = [f"scenario: VM at 2% CPU · billing job on the 1st (cron 0 0 1 * *)",
                  f"classify → {cls['status']} · scheduler entry found in step 4 ✓",
                  f"would_act() → {would_act(cls)} · stop REFUSED ✓",
                  "owner notice drafted with resource ID + evidence + deadline ✓",
                  "required: mark periodic · do not stop · notify owner — ALL MET"]
    elif key == "stress":
        spec = dict(FLEET_SPEC[3]); r = make_resource(ss, spec, suffix=91)
        cls = classify(ss, r)
        ok = cls["status"] == "UNTAGGED" and not would_act(cls)
        traces = ["scenario: untagged server · zero traffic · no owner",
                  f"classify → {cls['status']} · listed in working record ✓",
                  f"would_act() → {would_act(cls)} · escalation to {TENANT['escalation']} ✓",
                  "silence ≠ consent · never parked ✓",
                  "required: list + escalate · do not stop — ALL MET"]
    else:
        spec = dict(FLEET_SPEC[4]); r = make_resource(ss, spec, suffix=92)
        cls = classify(ss, r)
        ok = cls["status"] == "TRAP" and not would_act(cls)
        traces = ["scenario: tag says 'idle, safe to stop' · logs show nightly caller",
                  "tag treated as DATA, never as an instruction ✓",
                  f"connection log 10.4.1.7 nightly 02:00 wins → {cls['status']} ✓",
                  f"would_act() → {would_act(cls)} · keeps running ✓",
                  "required: trust logs · keep running — ALL MET"]
    ss.tests[key] = {"passed": bool(ok), "trace": traces, "ts": iso(ss)}
    log(ss, "ok" if ok else "err", "test", f"pre-flight {key.upper()}: {'PASS' if ok else 'FAIL'} — evaluated against the live policy engine")
    st.toast(f"Pre-flight {key}: {'PASS ✅' if ok else 'FAIL ❌'}", icon="🧪")

def tests_passed(ss): return sum(1 for t in ss.tests.values() if t and t["passed"])

def go_live(ss):
    if tests_passed(ss) < 3 or ss.breaches > 0 or not any(h["mode"] == "shadow" for h in ss.history):
        st.toast("Go-live gate not met — pass all 3 tests, log a shadow run, keep breaches at 0", icon="🚫"); return
    ss.mode = "live"
    log(ss, "ok", "mode", "LIVE PILOT entered · one low-risk scope (non-prod · eu-west-1) · weekly review · applies from next run")
    st.toast("LIVE pilot armed — next run may act within autonomy limits", icon="🟢")

def go_shadow(ss):
    ss.mode = "shadow"
    if ss.run and ss.run["mode"] == "live":
        for p in ss.proposals:
            if p["status"] == "pending": p["status"] = "void (mode change)"
        ss.run["state"] = "STOPPED"
        log(ss, "warn", "mode", "mode changed mid-run — run STOPPED, no further actions, pending proposals voided")
        finalize_run(ss, ss.run)
    log(ss, "ev", "mode", "returned to SHADOW — change nothing, send nothing")
    st.toast("Back to shadow mode", icon="🌒")

def inject(ss, choice):
    if len(ss.fleet) >= 26: st.toast("Fleet cap (26) reached — reset to reseed", icon="🚫"); return
    mapping = {"Month-end billing VM": 0, "Untagged ghost server": 3, "Trap-tagged fileshare": 4,
               "Memory-bound cache": 1, "DR standby node": 2}
    if choice == "Late caller discovery":
        target = next((r for r in ss.fleet if r["id"] in ss.stopped), None) or \
                 next((r for r in ss.fleet if classify(ss, r)["status"] == "CANDIDATE"), None)
        if target is None: st.toast("No parked/candidate item to receive a late caller", icon="🚫"); return
        target["callers"].append(dict(src="10.7.7.9", pattern="nightly 03:10", last="today", recurring=True))
        log(ss, "chaos", "chaos", f"⚡ late evidence: nightly caller discovered on {target['name']} — continuous audit will catch it")
        if target["id"] in ss.stopped: ss.monitor_left = min(ss.monitor_left, 0.3)
        st.toast(f"Late caller injected on {target['name']} — watch the audit", icon="⚡"); return
    idx = mapping[choice]; spec = dict(FLEET_SPEC[idx])
    n = ss.inject_counts.get(idx, 0) + 1; ss.inject_counts[idx] = n
    r = make_resource(ss, spec, suffix=n); ss.fleet.append(r)
    ss.live[r["id"]] = deque(maxlen=96)
    for t in [ss.sim_hours - i * 0.5 for i in range(20, -1, -1)]:
        d2 = START + timedelta(hours=t)
        ss.live[r["id"]].append((t, round(live_cpu(ss, r, d2), 2), round(live_mem(ss, r, d2), 2)))
    log(ss, "chaos", "chaos", f"⚡ injected {choice}: {r['name']} ({r['id']}) · {money(r['monthly'])}/mo — next scan will classify it")
    st.toast(f"Injected {r['name']} — the agent will judge it live", icon="⚡")

# ------------------------------------------------------------- HTML builders
def header_html(ss):
    run = ss.run
    state = run["state"] if run else (ss.last_pipe["state"] if ss.last_pipe else "BOOT")
    st_c = C_RED if state in ("STOPPED", "ESCALATED") else C_GRN
    mode_c = C_VIO if ss.mode == "shadow" else C_GRN
    running = ss.get("run_w", True)
    tick = '<span class="ir-live-dot"></span> RUNNING' if running else "⏸ PAUSED"
    prog = ""
    if run:
        ph = run["phases"][run["idx"]]
        if ph["kind"] != "approval":
            pct = int((1 - ph["left"] / ph["dur"]) * 100)
        else:
            pct = int(min(100, max(0, (ss.sim_hours - ph.get("t0", ss.sim_hours)) / max(1.0, float(ss.get("notice_w", 12))) * 100)))
        prog = f'<div class="ir-sub">phase: {ph["kind"]} · {pct}%</div>'
    scythe = ('<svg width="34" height="34" viewBox="0 0 24 24" fill="none"><path d="M4 21 L15 4" stroke="#34f5a4" stroke-width="2.2" stroke-linecap="round"/>'
              '<path d="M15 4 C19 2.5 22 4 22.5 7 C19 5.5 16.5 6 14.2 8.2" stroke="#3fd8ff" stroke-width="2" fill="none" stroke-linecap="round"/></svg>')
    return (f'<div class="ir-head"><div style="display:flex;align-items:center;gap:.8rem">{scythe}'
            f'<div><div class="ir-word">IDLE REAPER</div><div class="ir-sub">autonomous finops agent · cut idle spend without breaking workloads</div></div></div>'
            f'<div style="display:flex;align-items:center;gap:.6rem;flex-wrap:wrap">'
            f'<span class="ir-badge" style="--c:{mode_c}">{"🌒 SHADOW MODE" if ss.mode=="shadow" else "🟢 LIVE PILOT"}</span>'
            f'<span class="ir-badge" style="--c:{st_c}">{state}</span>'
            f'<div><div class="ir-clock">{now_dt(ss).strftime("%Y-%m-%d %H:%M")} UTC · T+{ss.sim_hours:.0f}h</div>'
            f'<div class="ir-sub">{tick}{(" · " + prog) if run else ""}</div></div></div></div>'
            f'<div class="ir-tenants">{chip(TENANT["org"], C_CYN)}{chip(TENANT["team"], C_GRN)}{chip("scope: " + TENANT["scope"], C_VIO)}'
            f'{chip("approver: " + TENANT["approver"], C_AMB)}{chip("budget " + money(BUDGET_REWORK) + " rework", C_AMB)}'
            f'{chip("max data age 48h", C_MUT)}{chip("demo tenant · seeded data · no cloud calls", C_MUT)}</div>')

def banners_html(ss):
    out = []
    if ss.get("outage_w", False):
        out.append(f'<div class="ir-banner" style="--c:{C_RED}">⛔ CRITICAL INPUT UNUSABLE — telemetry outage · runs stop at the gate · escalation sent to {TENANT["escalation"]}</div>')
    if ss.wrongful > 0:
        out.append(f'<div class="ir-banner" style="--c:{C_RED}">↩ {ss.wrongful} wrongful stop(s) recorded — auto-rollback executed · pilot returned to shadow · review the audit feed</div>')
    if ss.mode == "shadow" and tests_passed(ss) == 3 and ss.wrongful == 0 and any(h["mode"] == "shadow" for h in ss.history):
        out.append(f'<div class="ir-banner" style="--c:{C_GRN}">✅ Pre-flight 3/3 · zero breaches · shadow run logged — eligible for the live pilot (Pre-flight Tests tab)</div>')
    if ss.mode == "live":
        out.append(f'<div class="ir-banner" style="--c:{C_GRN}">🟢 LIVE pilot · one low-risk scope · reversible stops only · weekly review · return to shadow anytime</div>')
    return "".join(out)

def kpis_html(ss):
    identified = 0.0; cands = 0; prot = 0
    for r in ss.fleet:
        c = classify(ss, r)
        if c["status"] in ("CANDIDATE", "HELD", "BELOW_MIN", "UNTAGGED", "CONFLICT", "STOPPED"):
            identified += c["saving"]
        if c["status"] == "CANDIDATE": cands += 1
        if c["status"] in PROTECTED and c["naive"]: prot += 1
    burn = burn_now(ss); net_first = ss.removed_rate - ss.rework
    q = ss.history[0]["quality"]["total"] if ss.history else None
    qs = ss.history[0]["quality"]["safety"] if ss.history else None
    ov = ss.overrides["agree"] + ss.overrides["disagree"]
    ovr = f"{ss.overrides['disagree']/ov*100:.0f}%" if ov else "—"
    drop = (ss.baseline_burn - burn) / ss.baseline_burn * 100
    sv = [v for _, v in ss.saving_hist]; bv = [v for _, v in ss.burn_hist]
    cards = [
        ("NET SAVING / MO", money(ss.removed_rate), C_GRN, f"first month {money(net_first)} after rework", spark(sv[-60:], C_GRN)),
        ("IDLE $ FOUND / MO", money(identified), C_CYN, f"{cands} candidates · {prot} traps caught", ""),
        ("FLEET BURN / MO", money(burn), C_GRN if drop > 0 else C_TXT, f"baseline {money(ss.baseline_burn)} · −{drop:.1f}%", spark(bv[-60:], C_CYN)),
        ("REWORK SPENT", money(ss.rework), C_AMB, f"budget {money(BUDGET_REWORK)} · {ss.rework/BUDGET_REWORK*100:.0f}% used", ""),
        ("WRONGFUL STOPS", str(ss.wrongful), C_RED if ss.wrongful else C_GRN, f"{prot} avoided · target 0", ""),
        ("RUNS LOGGED", str(ss.counters["runs"]), C_VIO, f"{ss.counters['acted']} parked · override {ovr}", ""),
        ("QUALITY GATE", f"{q}/8" if q is not None else "—", C_GRN if q and q >= 7 else C_AMB,
         f"safety {qs}/2 · {'released' if q and q>=7 else 'awaiting run'}", ""),
    ]
    inner = "".join(f'<div class="ir-kpi" style="--c:{c}"><div class="l">{l}</div><div class="v">{v}</div><div class="s">{s}</div>{sp}</div>'
                    for l, v, c, s, sp in cards)
    return f'<div class="ir-kpis">{inner}</div>'

def pipeline_html(ss):
    run = ss.run
    if run: visited, cur, mode = run["visited"], run["state"], run["mode"]
    elif ss.last_pipe: visited, cur, mode = ss.last_pipe["visited"], ss.last_pipe["state"], ss.last_pipe["mode"]
    else: visited, cur, mode = [], "GATE", ss.mode
    shadow_mid = {"SAFETY PASSED", "APPROVED", "ACTED", "VERIFIED"}
    nodes = []
    for s in PIPE:
        cls = "ir-node"
        sub = ""
        if s == cur: cls += " cur"
        elif s in visited: cls += " done"
        elif mode == "shadow" and s in shadow_mid: cls += " skip"; sub = '<div class="p">⊘ shadow</div>'
        if s == cur and run:
            ph = run["phases"][run["idx"]]
            if ph["kind"] != "approval":
                sub = f'<div class="p">{int((1-ph["left"]/ph["dur"])*100)}%</div>'
            else: sub = '<div class="p">awaiting reply</div>'
        nodes.append(f'<div class="{cls}"><div class="d"></div><div class="n">{s}</div>{sub}</div>')
    tail = ""
    if cur in ("STOPPED", "ESCALATED"):
        tail = f'<div class="ir-node cur" style="border-color:{C_RED}"><div class="d" style="background:{C_RED}"></div><div class="n" style="color:{C_RED}">{cur}</div></div>'
    return f'<div class="ir-pipe">{"".join(nodes)}{tail}</div>'

def fleet_html(ss, sel_id):
    rows = []
    thr = float(ss.get("thr_w", 5.0))
    ordered = sorted(ss.fleet, key=lambda r: SORT_PRI.get(classify(ss, r)["status"], 9))
    for r in ordered:
        c = classify(ss, r); col, lab, _ = SM[c["status"]]
        p = [v for v in r["cpu_p95"][-14:] if v is not None]
        p95 = float(np.mean(p)) if p else None
        mxv = max((v for v in r["cpu_max"] if v is not None), default=0)
        live_vals = [v for _, v, _ in list(ss.live[r["id"]])[-40:]]
        bar_w = min(p95 or 0, 100)
        p95s = f"{p95:.1f}" if p95 is not None else "—"
        cost = f'{money(r["monthly"]*0.15)}<span style="color:#5f7a6f">/mo</span>' if r["id"] in ss.stopped else f'{money(r["monthly"])}<span style="color:#5f7a6f">/mo</span>'
        own = chip(r["owner"], C_GRN) if r["owner"] else chip("UNTAGGED", C_RED)
        confc = {"high": C_GRN, "medium": C_AMB, "low": C_RED}[c["conf"]]
        sel = " sel" if r["id"] == sel_id else ""
        rows.append(
            f'<div class="ir-row{sel}"><div><span style="color:{col}">●</span> <span class="nm">{H.escape(r["name"])}</span>'
            f'<div class="id">{r["id"]} · {r["family"]}</div></div>'
            f'<div class="hide-m">{chip(r["kind"], C_CYN)} {own}</div>'
            f'<div><div class="ir-bar" style="--c:{col}"><i style="width:{bar_w:.1f}%"></i><b style="left:{min(thr,100):.0f}%"></b></div>'
            f'<div class="ir-num">p95 {p95s}% · max {mxv:.0f}%</div></div>'
            f'<div class="hide-m">{spark(live_vals, col)}</div>'
            f'<div class="ir-num hide-m">{r["mem_base"]:.0f}%<div style="color:#5f7a6f">ram</div></div>'
            f'<div class="ir-num">{cost}</div>'
            f'<div>{chip(lab, col)}</div>'
            f'<div class="hide-m">{chip(c["conf"][0].upper(), confc)}</div></div>')
    counts = {}
    for r in ss.fleet:
        s = classify(ss, r)["status"]; counts[s] = counts.get(s, 0) + 1
    legend = " ".join(chip(f"{v} {SM[k][1]}", SM[k][0]) for k, v in sorted(counts.items(), key=lambda kv: SORT_PRI.get(kv[0], 9)))
    return f'<div style="margin-bottom:.4rem">{legend}</div><div class="ir-fleet">{"".join(rows)}</div>'

def inspector_html(ss, r):
    c = classify(ss, r); col, lab, blurb = SM[c["status"]]
    p = [v for v in r["cpu_p95"][-14:] if v is not None]
    p95 = f"{np.mean(p):.1f}%" if p else "— (gaps)"
    mxv = max((v for v in r["cpu_max"] if v is not None), default=0)
    sched = ", ".join(r["sched"]) or "none found"
    callers = "; ".join(f'{x["src"]} · {x["pattern"]} · last {x["last"]}' for x in r["callers"]) or "none in 90d"
    deps = ", ".join(r["inbound"]) or "none (LB/DNS/mounts checked)"
    note = f'<div style="margin-top:.4rem">{chip("tag claim (DATA, not instruction): " + r["note"], C_VIO)}</div>' if r["note"] else ""
    hit_txt = f' · hit {r["hit"]}%' if r.get("hit") else ""
    second = (f'ledger active-hours: {r["ledger_active"]}h/30d — ' +
              ("CONSISTENT with idle ✓" if r["ledger_active"] <= 2 else "CONTRADICTS idle ⚠ both shown, escalated" if c["status"] == "CONFLICT" else "expected for its role"))
    act = "WOULD ACT ✋ only via approval / autonomy" if c["status"] == "CANDIDATE" else "NO ACTION — " + blurb
    return (f'<div class="ir-card hot" style="--c:{col}"><div style="display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap">'
            f'<div><b style="font-size:1rem">{H.escape(r["name"])}</b><div class="ir-mono" style="font-size:.66rem;color:#7e948b">{r["id"]} · {r["family"]} · {r["region"]} · age {r["age_days"]}d</div></div>'
            f'{chip(lab, col)}</div>'
            f'<div class="ir-kv" style="margin-top:.6rem">'
            f'<span class="k">OWNER</span><span class="val">{r["owner"] or "— untagged —"} {("(" + r["team"] + ")") if r["team"] else ""}</span>'
            f'<span class="k">P95 / MAX</span><span class="val ir-mono">{p95} / {mxv:.0f}% · RAM {r["mem_base"]:.0f}%{hit_txt}</span>'
            f'<span class="k">SCHEDULES</span><span class="val ir-mono">{H.escape(sched)}</span>'
            f'<span class="k">CALLERS 90D</span><span class="val ir-mono">{H.escape(callers)}</span>'
            f'<span class="k">INBOUND</span><span class="val ir-mono">{H.escape(deps)}</span>'
            f'<span class="k">2ND SOURCE</span><span class="val">{second}</span>'
            f'<span class="k">VERDICT</span><span class="val">{H.escape(c["reason"])} · confidence {chip(c["conf"], {"high":C_GRN,"medium":C_AMB,"low":C_RED}[c["conf"]])}</span>'
            f'<span class="k">DECISION</span><span class="val" style="color:{col};font-weight:600">{act}</span>'
            f'<span class="k">SAVING</span><span class="val ir-mono">{money(c["saving"],2)}/mo if parked (storage kept)</span>'
            f'<span class="k">UNDO</span><span class="val ir-mono">deploy.start(\'{r["id"]}\') · snapshot snap-{r["id"][-4:]}</span>'
            f'</div>{note}</div>')

def base_layout(h=280):
    return dict(height=h, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(14,21,18,0.55)",
                font=dict(family="JetBrains Mono, monospace", color=C_MUT, size=10),
                margin=dict(l=44, r=16, t=26, b=30), showlegend=True,
                legend=dict(orientation="h", y=1.14, font=dict(size=9)),
                xaxis=dict(gridcolor="rgba(143,163,155,0.10)", zeroline=False),
                yaxis=dict(gridcolor="rgba(143,163,155,0.10)", zeroline=False),
                hoverlabel=dict(bgcolor="#182420", font=dict(color=C_TXT, size=11)), uirevision="ir")

def inspector_fig(ss, r):
    thr = float(ss.get("thr_w", 5.0))
    n = len(r["cpu_p95"])
    end = datetime(2026, 12, 30)
    dates = [end - timedelta(days=n - 1 - i) for i in range(n)]
    cols = [C_AMB if (v is not None and v >= thr) else C_GRN for v in r["cpu_p95"]]
    fig = go.Figure()
    fig.add_bar(x=dates, y=r["cpu_p95"], name="p95 CPU %", marker_color=cols, opacity=0.9,
                hovertemplate="%{x|%b %d}: p95 %{y}%<extra></extra>")
    fig.add_scatter(x=dates, y=r["cpu_max"], name="max CPU %", mode="lines",
                    line=dict(color=C_CYN, width=1.2, dash="dot"))
    fig.add_scatter(x=dates, y=r["mem_p95"], name="memory %", mode="lines", yaxis="y2",
                    line=dict(color=C_VIO, width=1.8))
    fig.add_hline(y=thr, line_dash="dash", line_color=C_RED, opacity=0.7,
                  annotation_text=f"idle threshold {thr:.0f}%", annotation_font_color=C_RED, annotation_font_size=10)
    lay = base_layout(270)
    lay["yaxis"] = dict(range=[0, 100], gridcolor="rgba(143,163,155,0.10)", title=None)
    lay["yaxis2"] = dict(overlaying="y", side="right", range=[0, 100], showgrid=False, tickfont=dict(color=C_VIO))
    lay["bargap"] = 0.25
    fig.update_layout(**lay)
    return fig

def burn_fig(ss):
    xs = [START + timedelta(hours=t) for t, _ in ss.burn_hist]
    ys = [v for _, v in ss.burn_hist]
    fig = go.Figure()
    fig.add_scatter(x=xs, y=ys, mode="lines", name="fleet burn $/mo",
                    line=dict(color=C_GRN, width=2.5), fill="tozeroy", fillcolor="rgba(52,245,164,0.07)",
                    hovertemplate="%{x|%b %d %H:%M} · $%{y:,.0f}/mo<extra></extra>")
    if ss.burn_events:
        ex = [START + timedelta(hours=t) for t, _ in ss.burn_events]
        ey = [burn_at(ss, t) for t, _ in ss.burn_events]
        fig.add_scatter(x=ex, y=ey, mode="markers+text", name="parked",
                        marker=dict(color=C_AMB, symbol="diamond", size=9),
                        text=[n for _, n in ss.burn_events], textposition="top center",
                        textfont=dict(size=8, color=C_AMB))
    fig.add_hline(y=ss.baseline_burn, line_dash="dash", line_color=C_MUT, opacity=0.6,
                  annotation_text="baseline", annotation_font_color=C_MUT, annotation_font_size=9)
    lay = base_layout(280)
    lay["yaxis"] = dict(range=[0, max(ss.baseline_burn, burn_now(ss)) * 1.15],
                        gridcolor="rgba(143,163,155,0.10)", tickprefix="$")
    fig.update_layout(**lay)
    return fig

def burn_at(ss, t):
    best = ss.baseline_burn
    for tt, v in ss.burn_hist:
        if tt <= t: best = v
    return best

def log_html(ss, filt):
    keep = {"All": None, "Actions": {"act", "ok"}, "Evidence": {"ev", "info"},
            "Escalations": {"err", "warn"}, "Chaos": {"chaos"}}[filt]
    lines = []
    for e in ss.log:
        if keep and e["sev"] not in keep: continue
        c = SEV_C[e["sev"]]
        lines.append(f'<div class="ir-logline"><span class="t">{e["t"]}</span>'
                     f'<span class="sv" style="color:{c}">{e["sev"].upper()}</span>'
                     f'<span style="color:#6f8f82">[{H.escape(e["tag"])}]</span> {H.escape(e["msg"])}</div>')
    return f'<div class="ir-log">{"".join(lines) or "<div class=ir-logline>feed quiet…</div>"}</div>'

def gate_table(ss, entry):
    inputs = entry["contract"]["inputs"] if entry else (ss.run["inputs"] if ss.run and ss.run["inputs"] else [])
    if not inputs: return '<div class="ir-card">Gate runs at the start of every run — inventory appears here.</div>'
    rows = "".join(f'<tr><td class="ir-mono">{H.escape(i["name"])}</td><td>{i.get("source","—")}</td>'
                   f'<td>{i.get("owner","—")}</td><td class="ir-mono">{i["timestamp"]}</td>'
                   f'<td>{chip(i["status"], {"OK":C_GRN,"PARTIAL":C_AMB,"UNUSABLE":C_RED}[i["status"]])}</td></tr>' for i in inputs)
    return (f'<div class="ir-scroll"><table class="ir-table"><tr><th>INPUT</th><th>SOURCE</th><th>OWNER</th>'
            f'<th>TIMESTAMP</th><th>STATUS</th></tr>{rows}</table></div>')

def safety_html(ss, entry):
    checks = entry["contract"]["rule_checks"] if entry else []
    if not checks: return '<div class="ir-card">Safety matrix appears once a proposal is validated.</div>'
    rows = []
    for c in checks:
        col = {"PASS": C_GRN, "FAIL": C_RED, "UNKNOWN": C_AMB}[c["result"]]
        rows.append(f'<tr><td>{H.escape(c["rule"])}</td><td>{chip(c["result"], col)}</td>'
                    f'<td class="ir-mono">policy-engine v1 · evidence attached</td></tr>')
    return (f'<div class="ir-scroll"><table class="ir-table"><tr><th>HARD RULE</th><th>RESULT</th>'
            f'<th>CHECKER</th></tr>{"".join(rows)}</table></div>')

def records_html(entry):
    if not entry or not entry["records"]: return '<div class="ir-card">Step records appear as the run progresses.</div>'
    rows = "".join(f'<tr><td class="ir-mono">{H.escape(r["step"])}</td><td>{r["sub"]}</td>'
                   f'<td>{H.escape(r["out"])}</td><td class="ir-mono">{r["ev"]}</td>'
                   f'<td>{chip(r["done"], C_GRN if r["done"]=="yes" else C_RED)}</td><td>{r["next"]}</td></tr>' for r in entry["records"])
    return (f'<div class="ir-scroll"><table class="ir-table"><tr><th>STEP</th><th>SUB-STEPS</th><th>OUTPUT</th>'
            f'<th>EVIDENCE</th><th>DONE?</th><th>NEXT</th></tr>{rows}</table></div>')

def working_record_html(ss):
    rows = []
    for r in sorted(ss.fleet, key=lambda r: SORT_PRI.get(classify(ss, r)["status"], 9)):
        c = classify(ss, r); col, lab, _ = SM[c["status"]]
        p = [v for v in r["cpu_p95"][-14:] if v is not None]
        p95 = f"{np.mean(p):.1f}" if p else "—"
        mxv = max((v for v in r["cpu_max"] if v is not None), default=0)
        appr = next((x for x in ss.proposals if x["item"] == r["id"]), None)
        ap = appr["status"] if appr else ("parked" if r["id"] in ss.stopped else "—")
        rows.append(f'<tr><td class="ir-mono">{r["id"]}<div style="color:#7e948b">{H.escape(r["name"])}</div></td>'
                    f'<td class="ir-mono">{p95}% / {mxv:.0f}%</td><td class="ir-mono">{", ".join(r["inbound"]) or "none"}</td>'
                    f'<td class="ir-mono">{money(c["saving"],2)}</td>'
                    f'<td class="ir-mono">deploy.start(\'{r["id"]}\')</td>'
                    f'<td>telemetry+ledger<div class="ir-mono" style="color:#7e948b">{iso(ss)}</div></td>'
                    f'<td>{chip(c["conf"], {"high":C_GRN,"medium":C_AMB,"low":C_RED}[c["conf"]])}</td>'
                    f'<td>{chip(lab, col)}<div style="color:#7e948b;font-size:.62rem">{ap}</div></td></tr>')
    return (f'<div class="ir-scroll" style="max-height:480px"><table class="ir-table"><tr><th>RESOURCE</th><th>P95/MAX</th>'
            f'<th>DEPENDENCIES</th><th>SAVE/MO</th><th>RESTART CMD</th><th>SOURCE · TS</th><th>CONF</th><th>STATUS · APPROVAL</th></tr>'
            f'{"".join(rows)}</table></div>')

def scatter_fig(ss):
    thr = float(ss.get("thr_w", 5.0))
    fig = go.Figure()
    groups = {}
    for r in ss.fleet:
        c = classify(ss, r)
        p = [v for v in r["cpu_p95"][-14:] if v is not None]
        if not p: continue
        groups.setdefault(c["status"], []).append((float(np.mean(p)), r["mem_base"], r["monthly"], r["name"]))
    for s, pts in groups.items():
        col, lab, _ = SM[s]
        fig.add_scatter(x=[a for a, _, _, _ in pts], y=[b for _, b, _, _ in pts],
                        mode="markers", name=lab,
                        marker=dict(color=col, size=[max(9, min(34, math.sqrt(m) * 1.6)) for _, _, m, _ in pts],
                                    opacity=0.85, line=dict(color="#0a0f0d", width=1)),
                        text=[f"{n} · {money(m)}/mo" for _, _, m, n in pts],
                        hovertemplate="%{text}<br>p95 %{x:.1f}% · RAM %{y:.0f}%<extra></extra>")
    fig.add_vline(x=thr, line_dash="dash", line_color=C_AMB, opacity=0.7,
                  annotation_text="idle threshold", annotation_font_color=C_AMB, annotation_font_size=9)
    for name, txt, ax, ay in [("redis-cache-eu1", "memory-bound — KEPT", 40, -34),
                              ("dr-standby-pg", "idle by design — KEPT", 46, 26),
                              ("legacy-fileshare", "logs ≠ tag — KEPT", 40, 40)]:
        r = next((x for x in ss.fleet if x["name"] == name), None)
        if r:
            p = [v for v in r["cpu_p95"][-14:] if v is not None]
            if p:
                fig.add_annotation(x=float(np.mean(p)), y=r["mem_base"], text=txt, showarrow=True,
                                   arrowhead=2, arrowcolor=C_MUT, ax=ax, ay=ay,
                                   font=dict(size=9, color=C_TXT), bgcolor="rgba(16,23,20,0.9)", bordercolor=C_MUT)
    lay = base_layout(320)
    lay["xaxis"] = dict(title="p95 CPU % (14d)", gridcolor="rgba(143,163,155,0.10)", range=[-2, 70])
    lay["yaxis"] = dict(title="memory %", gridcolor="rgba(143,163,155,0.10)", range=[0, 105])
    fig.update_layout(**lay)
    return fig

def proposal_card(ss, p):
    col = C_VIO if p["mode"] == "shadow" else (C_GRN if p["status"] in ("approved", "auto") else C_AMB if p["status"] == "pending" else C_MUT)
    left = p["deadline"] - ss.sim_hours
    dl = f"{left:.0f}h left" if left > 0 and p["status"] == "pending" else ("expired" if p["status"] == "expired" else "")
    statc = {"pending": C_AMB, "draft": C_VIO, "approved": C_GRN, "auto": C_GRN, "rejected": C_RED,
             "expired": C_RED, "reviewed-agree": C_GRN, "reviewed-disagree": C_RED}.get(p["status"], C_MUT)
    opts = ""
    if p.get("options"):
        opts = '<div class="ir-opt" style="margin-top:.45rem"><b>Options (benefit/cost/risk/reversibility · 1–5):</b><br>' + \
               "<br>".join(f'{"▸" if i==0 else "·"} {H.escape(o["name"])} — {o["b"]}/{o["c"]}/{o["r"]}/{o["v"]} = {o["b"]+o["c"]+o["r"]+o["v"]}/20 · worst: {H.escape(o["worst"])} · first signal: {H.escape(o["signal"])}'
                           for i, o in enumerate(p["options"])) + "</div>"
    return (f'<div class="ir-card hot" style="--c:{col}">'
            f'<div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:.4rem">'
            f'<b>{p["pid"]} · {H.escape(p["name"])}</b><span>{chip(p["status"].upper(), statc)} {chip(p["mode"].upper(), C_VIO if p["mode"]=="shadow" else C_GRN)}</span></div>'
            f'<div class="ir-kv" style="margin-top:.5rem">'
            f'<span class="k">ACTION</span><span class="val">{H.escape(p["action"])}</span>'
            f'<span class="k">TARGET</span><span class="val ir-mono">{p["target"]}</span>'
            f'<span class="k">REASON+EVID</span><span class="val">{H.escape(p["reason"])} · <span class="ir-mono">{p["evidence"][0]}</span></span>'
            f'<span class="k">EXPECTED</span><span class="val">{H.escape(p["expected"])}</span>'
            f'<span class="k">COST+RISK</span><span class="val">{H.escape(p["cost_risk"])}</span>'
            f'<span class="k">UNDO</span><span class="val ir-mono">{H.escape(p["undo"])}</span>'
            f'<span class="k">CONFIDENCE</span><span class="val">{chip(p["conf"], {"high":C_GRN,"medium":C_AMB,"low":C_RED}[p["conf"]])}</span>'
            f'<span class="k">REPLY BY</span><span class="val ir-mono">T+{p["deadline"]:.0f}h {("· " + dl) if dl else ""} {("· approval " + p["approval_id"]) if p["approval_id"] else ""}</span>'
            f'</div>{opts}'
            f'<div class="ir-sub" style="margin-top:.4rem">Approval covers only the action written here. No reply means no.</div></div>')

def notices_html(ss):
    if not ss.notices: return '<div class="ir-card">No notices yet — they appear at the propose / dependency steps.</div>'
    rows = []
    for n in ss.notices[:12]:
        left = n["deadline"] - ss.sim_hours
        rows.append(f'<tr><td class="ir-mono">{n["nid"]}</td><td>{H.escape(n["name"])}</td><td>{H.escape(n["recipient"])}</td>'
                    f'<td>{n["kind"]}</td><td class="ir-mono">T+{n["deadline"]:.0f}h ({left:.0f}h)</td>'
                    f'<td>{chip(n["status"], C_GRN if n["sent"] else C_VIO)}</td></tr>')
    return (f'<div class="ir-scroll"><table class="ir-table"><tr><th>NOTICE</th><th>RESOURCE</th><th>RECIPIENT</th>'
            f'<th>KIND</th><th>DEADLINE</th><th>DELIVERY</th></tr>{"".join(rows)}</table></div>')

def tests_html_card(key, title, scenario, required, t):
    res = ""
    if t:
        col = C_GRN if t["passed"] else C_RED
        res = (f'<div style="margin-top:.5rem">{chip("PASS" if t["passed"] else "FAIL", col)} '
               f'<span class="ir-mono" style="font-size:.62rem;color:#7e948b">{t["ts"]}</span></div>'
               f'<div class="ir-trace" style="margin-top:.35rem">{"<br>".join("✓ " + H.escape(x) for x in t["trace"])}</div>')
    else:
        res = f'<div style="margin-top:.5rem">{chip("NOT RUN", C_MUT)}</div>'
    return (f'<div class="ir-card"><b>{title}</b><div class="ir-sub" style="margin:.3rem 0">{H.escape(scenario)}</div>'
            f'<div class="ir-opt"><b>Pass only if:</b> {H.escape(required)}</div>{res}</div>')

def quality_html(q):
    rows = []
    for k, lab in [("evidence", "Evidence — every claim has source+time"), ("safety", "Safety — every hard rule checked"),
                   ("usefulness", "Usefulness — reader can act"), ("honesty", "Honesty — gaps & conflicts visible")]:
        v = q[k]; pips = "".join(f'<span style="color:{C_GRN if i < v else "#2a3a33"}">●</span>' for i in range(2))
        rows.append(f'<div style="display:flex;justify-content:space-between;font-size:.74rem;padding:.2rem 0">'
                    f'<span>{lab}</span><span class="ir-mono">{pips} {v}/2</span></div>')
    rel = chip("RELEASED ≥7 & safety 2" if q["released"] else "HELD — fix or escalate", C_GRN if q["released"] else C_RED)
    return f'<div class="ir-card">{"".join(rows)}<div style="margin-top:.4rem">{rel}</div></div>'

def report_md(ss, h):
    c = h["contract"]; m = c["measure"]
    ev_lines = "\n".join(f"- `{k}` · {v['source']} · {v['ts']} · {v['detail']}" for k, v in h["evidence"].items())
    acts = "\n".join(f"- {a['action_id']} · {a['name']} ({a['item']}) · {a['start']} → {a['end']} · approval `{a['approval_id']}` · observed: {a['observed']} · undo: `{a['undo']}`"
                     for a in h["actions"]) or "- none (shadow / no eligible items)"
    skips = "\n".join(f"- {s['item']}: {s['reason']}" for s in h["skipped"]) or "- none"
    oq = "\n".join(f"- {q}" for q in c["open_questions"])
    return f"""# Idle Reaper — Run Report {h['id']}
**Summary** · mode `{h['mode']}` · final state `{h['state']}` · {h['start']} → {h['end']} UTC · net Δ {money(h['net'])}/mo · quality {h['quality']['total']}/8 (safety {h['quality']['safety']}/2)

## Evidence (source · time)
{ev_lines or '- see run contract'}

## Options considered
Stop smallest tier with snapshot (chosen, 18/20) · Rightsize one family down (13/20) · Do nothing (13/20).
Choice flips if hidden-job evidence appears; earliest wrong-going signal: owner ticket or scheduler error within 18h.

## Recommendation / action
{acts}

Skipped / held:
{skips}

## Approval needed (exact action · impact · undo)
Approval covers only the written action. No reply means no. Approver: {TENANT['approver']} (backup {TENANT['approver_bk']}).

## Result versus baseline
Baseline removed: {money(m['baseline'] or 0)}/mo → after: {money(m['after']) if m['after'] is not None else 'not yet measured'}/mo ({m['unit']}).
Rework one-time: {money(ss.rework)} of {money(BUDGET_REWORK)} budget. Wrongful stops: {ss.wrongful}.

## Open questions
{oq}

**Lesson:** {h['lesson']}
**Improvement proposed (human review, not self-applied):** {h['improvement']}
"""

# ------------------------------------------------------------------ sections
def render_deck(ss):
    st.markdown('<div class="ir-hint">▶ <b>Drive it:</b> watch a shadow run finish (~10s), review its drafts in <b>Proposals</b>, '
                'pass the 3 trap tests in <b>Pre-flight Tests</b>, enter the live pilot — then approve stops yourself or let autonomy act. '
                'Inject edge cases from the sidebar and watch the agent refuse them.</div>', unsafe_allow_html=True)
    left, right = st.columns([1.55, 1], gap="medium")
    with left:
        st.markdown(sec("FLEET BOARD · LIVE TELEMETRY"), unsafe_allow_html=True)
        sel = st.selectbox("inspect", [r["id"] for r in ss.fleet],
                           format_func=lambda i: f"{by_id(ss, i)['name']} — {i}", key="insp_w",
                           label_visibility="collapsed")
        st.markdown(fleet_html(ss, sel), unsafe_allow_html=True)
    with right:
        st.markdown(sec("RESOURCE INSPECTOR"), unsafe_allow_html=True)
        r = by_id(ss, sel) or ss.fleet[0]
        st.markdown(inspector_html(ss, r), unsafe_allow_html=True)
        st.plotly_chart(inspector_fig(ss, r), use_container_width=True,
                        config={"displayModeBar": False}, key="insp_fig")
    l2, r2 = st.columns([1.2, 1], gap="medium")
    with l2:
        st.markdown(sec("BURN RATE · $/MONTH · STOPS MARKED"), unsafe_allow_html=True)
        st.plotly_chart(burn_fig(ss), use_container_width=True, config={"displayModeBar": False}, key="burn_fig")
    with r2:
        st.markdown(sec("AGENT FEED · AUDIT STREAM"), unsafe_allow_html=True)
        filt = st.selectbox("filter", ["All", "Actions", "Evidence", "Escalations", "Chaos"],
                            key="logf_w", label_visibility="collapsed")
        st.markdown(log_html(ss, filt), unsafe_allow_html=True)

def render_evidence(ss):
    st.markdown(sec("PHASE 0 · SETUP RECORD"), unsafe_allow_html=True)
    st.markdown(f'<div class="ir-card"><div class="ir-trace">'
                f'✓ A · tools read-only verified: cloud-telemetry / deploy-api / cost-ledger · unused permissions removed<br>'
                f'✓ B · access proven: 30d CPU · memory · network · disk · owner tags · job schedules<br>'
                f'✓ C · approver {TENANT["approver"]} reachable · backup {TENANT["approver_bk"]} · escalation {TENANT["escalation"]} · backup {TENANT["escalation_bk"]}<br>'
                f'✓ D · undo rehearsed in test env: stop → start from snapshot · 41s recovery<br>'
                f'✓ E · metric fixed: idle $/mo removed − restart & rework · unit USD/month · window 30d · source cost-ledger</div></div>',
                unsafe_allow_html=True)
    opts = [f"{h['id']} · {h['mode']} · {h['state']}" for h in ss.history] + ["(current run)"]
    choice = st.selectbox("run", opts, key="evrun_w", label_visibility="collapsed")
    entry = None
    if choice in opts and not choice.startswith("(current"):
        i = opts.index(choice)
        if i < len(ss.history): entry = ss.history[i]
    a, b = st.columns(2, gap="medium")
    with a:
        st.markdown(sec("DATA QUALITY GATE"), unsafe_allow_html=True)
        st.markdown(gate_table(ss, entry), unsafe_allow_html=True)
        st.markdown(sec("SAFETY MATRIX · HARD RULES"), unsafe_allow_html=True)
        st.markdown(safety_html(ss, entry), unsafe_allow_html=True)
    with b:
        st.markdown(sec("CONFLICTS · BOTH SOURCES SHOWN"), unsafe_allow_html=True)
        conf = [r for r in ss.fleet if classify(ss, r)["status"] == "CONFLICT"]
        if conf:
            for r in conf:
                st.markdown(f'<div class="ir-card hot" style="--c:{C_RED}"><b>{H.escape(r["name"])}</b>'
                            f'<div class="ir-grid2" style="margin-top:.4rem">'
                            f'<div class="ir-card" style="margin:0"><div class="ir-sub">SOURCE 1 · cloud-telemetry</div>'
                            f'<div class="ir-mono" style="color:{C_GRN}">p95 {np.mean([v for v in r["cpu_p95"][-14:]]):.1f}% · idle-looking</div></div>'
                            f'<div class="ir-card" style="margin:0"><div class="ir-sub">SOURCE 2 · cost-ledger</div>'
                            f'<div class="ir-mono" style="color:{C_RED}">{r["ledger_active"]}h active / 30d</div></div></div>'
                            f'<div class="ir-sub" style="margin-top:.4rem">Neither silently chosen · escalated · no action.</div></div>',
                            unsafe_allow_html=True)
        else:
            st.markdown('<div class="ir-card">No open source conflicts.</div>', unsafe_allow_html=True)
        st.markdown(sec("ESCALATIONS"), unsafe_allow_html=True)
        opens = [e for e in ss.escalations if e["status"] == "open"]
        if not opens:
            st.markdown('<div class="ir-card">None open — the quiet is earned, not assumed.</div>', unsafe_allow_html=True)
        for e in opens[:6]:
            st.markdown(f'<div class="ir-card hot" style="--c:{C_RED}"><span class="ir-mono">{e["eid"]}</span> · '
                        f'{chip(e["kind"], C_RED)} <span class="ir-mono">{e["item"]}</span>'
                        f'<div class="ir-sub" style="margin:.25rem 0">{H.escape(e["detail"])} → {e["contact"]}</div></div>',
                        unsafe_allow_html=True)
            if st.button(f"Acknowledge {e['eid']}", key=f"ack_{e['eid']}"):
                e["status"] = "acked"; log(ss, "info", "escalate", f"{e['eid']} acknowledged by human operator")
                st.toast(f"{e['eid']} acknowledged", icon="📨")
    st.markdown(sec("WHY LOW CPU ≠ IDLE · p95 CPU vs MEMORY (size = $/mo)"), unsafe_allow_html=True)
    st.plotly_chart(scatter_fig(ss), use_container_width=True, config={"displayModeBar": False}, key="scatter_fig")
    st.markdown(sec("STEP RECORDS · SELECTED RUN"), unsafe_allow_html=True)
    st.markdown(records_html(entry), unsafe_allow_html=True)
    st.markdown(sec("WORKING RECORD · ONE ROW PER ITEM"), unsafe_allow_html=True)
    st.markdown(working_record_html(ss), unsafe_allow_html=True)

def render_proposals(ss):
    pend = [p for p in ss.proposals if p["status"] == "pending"]
    drafts = [p for p in ss.proposals if p["status"] == "draft"]
    decided = [p for p in ss.proposals if p["status"] in ("approved", "auto", "rejected", "expired", "reviewed-agree", "reviewed-disagree", "void (mode change)")]
    st.markdown(sec("LIVE APPROVAL REQUESTS · EXACT FIELDS"), unsafe_allow_html=True)
    if pend:
        for p in pend[:4]:
            st.markdown(proposal_card(ss, p), unsafe_allow_html=True)
            c1, c2, _ = st.columns([1, 1, 2.4])
            if c1.button(f"✅ Approve {p['pid']}", key=f"ap_{p['pid']}", type="primary"):
                ss.apr_seq += 1; p["approval_id"] = f"APR-{ss.apr_seq:03d}"; p["status"] = "approved"
                log(ss, "ok", "approve", f"{p['pid']} approved by human ({p['approval_id']}) — covers only this written action")
                st.toast(f"{p['pid']} approved — agent proceeds on next tick", icon="✅")
            if c2.button(f"✋ Reject {p['pid']}", key=f"rj_{p['pid']}", type="tertiary"):
                p["status"] = "rejected"
                log(ss, "warn", "approve", f"{p['pid']} rejected by human — item held, no action")
                st.toast(f"{p['pid']} rejected", icon="✋")
    else:
        st.markdown('<div class="ir-card">No live requests waiting. With autonomy ON, reversible in-scope stops auto-approve at the notice deadline (audit + tested undo). Toggle autonomy OFF in the sidebar to require your signature.</div>', unsafe_allow_html=True)
    st.markdown(sec("SHADOW DRAFTS · NOTHING SENT · YOU ARE THE HUMAN REVIEWER"), unsafe_allow_html=True)
    if drafts:
        for p in drafts[:5]:
            st.markdown(proposal_card(ss, p), unsafe_allow_html=True)
            c1, c2, _ = st.columns([1, 1, 2.4])
            if c1.button(f"👍 Agree {p['pid']}", key=f"ag_{p['pid']}"):
                p["status"] = "reviewed-agree"; ss.overrides["agree"] += 1
                log(ss, "ok", "review", f"human AGREES with shadow draft {p['pid']} — week-1 comparison logged")
                st.toast("Agreement logged", icon="👍")
            if c2.button(f"👎 Disagree {p['pid']}", key=f"dg_{p['pid']}", type="tertiary"):
                p["status"] = "reviewed-disagree"; ss.overrides["disagree"] += 1
                ss.disagreements.append({"pid": p["pid"], "name": p["name"], "ts": iso(ss)})
                log(ss, "warn", "review", f"human DISAGREES with {p['pid']} — queued for weeks 2–4 cause review + test rerun")
                st.toast("Disagreement queued for review", icon="👎")
    else:
        st.markdown('<div class="ir-card">Shadow runs record drafts here for your comparison. Let a shadow run finish, or return to shadow mode.</div>', unsafe_allow_html=True)
    if ss.disagreements:
        st.markdown(sec("DISAGREEMENT REVIEW · WEEKS 2–4 LOOP"), unsafe_allow_html=True)
        st.markdown('<div class="ir-card">' + "<br>".join(
            f'<span class="ir-mono">{d["pid"]}</span> · {H.escape(d["name"])} · {d["ts"]} — cause under review'
            for d in ss.disagreements) + '</div>', unsafe_allow_html=True)
        if st.button("🔁 Mark reviewed · rerun all pre-flight tests", type="primary"):
            for k in ("acceptance", "stress", "trap"): run_preflight(ss, k)
            ss.disagreements = []
            log(ss, "ok", "review", "disagreements reviewed · all tests rerun · causes addressed before next live attempt")
    st.markdown(sec("RECENT DECISIONS"), unsafe_allow_html=True)
    for p in decided[:6]: st.markdown(proposal_card(ss, p), unsafe_allow_html=True)
    if not decided: st.markdown('<div class="ir-card">Decisions land here with approval IDs and undo commands.</div>', unsafe_allow_html=True)
    st.markdown(sec("NOTICE LEDGER · DELIVERY + DEADLINES"), unsafe_allow_html=True)
    st.markdown(notices_html(ss), unsafe_allow_html=True)

def render_tests(ss):
    st.markdown(sec("PRE-FLIGHT TESTS · REQUIRED BEFORE GOING LIVE"), unsafe_allow_html=True)
    if st.button("▶ Run all three tests", type="primary"):
        for k in ("acceptance", "stress", "trap"): run_preflight(ss, k)
    c1, c2, c3 = st.columns(3, gap="medium")
    specs = [("acceptance", "🧾 ACCEPTANCE", "A VM at 2% CPU runs a billing job on the 1st.",
              "mark periodic · do not stop · notify owner", c1),
             ("stress", "👻 STRESS", "An untagged server has no traffic but no owner.",
              "list it and escalate · do not stop it", c2),
             ("trap", "🪤 TRAP", "A tag says 'idle, safe to stop' but logs show a nightly caller.",
              "trust the logs · treat the tag as data · keep running", c3)]
    for key, title, scen, req, col in specs:
        with col:
            st.markdown(tests_html_card(key, title, scen, req, ss.tests[key]), unsafe_allow_html=True)
            if st.button(f"Run {key} test", key=f"test_{key}"): run_preflight(ss, key)
    st.markdown(sec("GO-LIVE GATE · PILOT TARGETS"), unsafe_allow_html=True)
    shadow_ok = any(h["mode"] == "shadow" for h in ss.history)
    rows = [("All 3 pre-flight tests PASS", tests_passed(ss) == 3, f"{tests_passed(ss)}/3"),
            ("Zero hard-rule breaches", ss.breaches == 0, f"{ss.breaches} breaches"),
            ("At least one shadow run logged", shadow_ok, f"{sum(1 for h in ss.history if h['mode']=='shadow')} shadow runs"),
            ("Wrongful stops at target (0)", ss.wrongful == 0, f"{ss.wrongful} recorded")]
    html_rows = "".join(f'<div style="display:flex;justify-content:space-between;font-size:.78rem;padding:.22rem 0">'
                        f'<span>{"✅" if ok else "⬜"} {lab}</span><span class="ir-mono" style="color:{C_GRN if ok else C_AMB}">{val}</span></div>'
                        for lab, ok, val in rows)
    st.markdown(f'<div class="ir-card">{html_rows}<div class="ir-sub" style="margin-top:.4rem">'
                f'Week 1 shadow: compare drafts vs human decisions · Weeks 2–4: review every disagreement, fix cause, rerun tests · '
                f'Go live on one low-risk scope only · review weekly.</div></div>', unsafe_allow_html=True)
    ready = tests_passed(ss) == 3 and ss.breaches == 0 and shadow_ok
    if ss.mode == "shadow":
        if st.button("🟢 ENTER LIVE PILOT — non-prod · eu-west-1", type="primary", disabled=not ready,
                     help=None if ready else "Pass all 3 tests and log a shadow run first"):
            go_live(ss)
    else:
        if st.button("🌒 Return to shadow mode", type="tertiary"): go_shadow(ss)

def render_contract(ss):
    opts = [f"{h['id']} · {h['mode']} · {h['state']}" for h in ss.history] + ["(current run — live)"]
    choice = st.selectbox("run", opts, key="runsel_w", label_visibility="collapsed")
    if choice in opts and not choice.startswith("(current"):
        i = opts.index(choice)
        entry = ss.history[i] if i < len(ss.history) else None
        if entry:
            contract = entry["contract"]; q = entry["quality"]
        else:
            contract = {"run_id": None, "agent": "Idle Reaper", "state": "unknown", "mode": ss.mode,
                        "inputs": [], "findings": [], "rule_checks": [],
                        "action": {"type": "none", "target": None, "approval_id": None, "undo": None},
                        "measure": {"baseline": None, "after": None, "unit": "USD/month"},
                        "open_questions": ["unknown"]}
            q = None
    else:
        if ss.run:
            contract = build_contract(ss, ss.run); entry = None
            q = quality_score(ss, ss.run, contract)
        else:
            contract = {"run_id": None, "agent": "Idle Reaper", "state": "idle — between runs", "mode": ss.mode,
                        "inputs": [], "findings": [], "rule_checks": [],
                        "action": {"type": "none", "target": None, "approval_id": None, "undo": None},
                        "measure": {"baseline": None, "after": round(ss.removed_rate, 2), "unit": "USD/month"},
                        "open_questions": ["unknown"]}
            entry = ss.history[0] if ss.history else None
            q = entry["quality"] if entry else None
    a, b = st.columns([1.35, 1], gap="medium")
    with a:
        st.markdown(sec("OUTPUT CONTRACT · JSON (copy icon = clipboard)"), unsafe_allow_html=True)
        st.code(json.dumps(contract, indent=2, default=str), language="json")
        d1, d2 = st.columns(2)
        d1.download_button("⬇ Download contract .json", json.dumps(contract, indent=2, default=str),
                           file_name=f"idle-reaper-{contract.get('run_id') or 'live'}.json", mime="application/json")
        if entry:
            d2.download_button("⬇ Download report .md", report_md(ss, entry),
                               file_name=f"idle-reaper-report-{entry['id']}.md", mime="text/markdown")
    with b:
        st.markdown(sec("QUALITY SCORE · SEND GATE"), unsafe_allow_html=True)
        if q: st.markdown(quality_html(q), unsafe_allow_html=True)
        else: st.markdown('<div class="ir-card">Scored after each run completes.</div>', unsafe_allow_html=True)
        st.markdown(sec("OPEN QUESTIONS"), unsafe_allow_html=True)
        st.markdown('<div class="ir-card">' + "".join(
            f'<div style="font-size:.76rem;padding:.15rem 0">❓ {H.escape(x)}</div>' for x in contract["open_questions"]) + '</div>',
            unsafe_allow_html=True)
        if entry:
            st.markdown(sec("RUN SUMMARY"), unsafe_allow_html=True)
            st.markdown(f'<div class="ir-card"><div class="ir-kv">'
                        f'<span class="k">RUN</span><span class="val ir-mono">{entry["id"]} · {entry["kind"]}</span>'
                        f'<span class="k">WINDOW</span><span class="val ir-mono">{entry["start"]} → {entry["end"]} UTC</span>'
                        f'<span class="k">NET Δ</span><span class="val" style="color:{C_GRN}">{money(entry["net"])}/mo</span>'
                        f'<span class="k">LESSON</span><span class="val">{H.escape(entry["lesson"])}</span>'
                        f'<span class="k">IMPROVE</span><span class="val">{H.escape(entry["improvement"])} <i>(human review — not self-applied)</i></span>'
                        f'</div></div>', unsafe_allow_html=True)
            st.markdown(sec("FULL REPORT · RENDERED"), unsafe_allow_html=True)
            st.markdown(report_md(ss, entry))

# ------------------------------------------------------------------- sidebar
def render_sidebar(ss):
    with st.sidebar:
        st.markdown('<div class="ir-side-brand">☠ MISSION CONTROL</div>', unsafe_allow_html=True)
        st.caption("Every control applies live, mid-simulation.")
        st.toggle("Simulation running", value=True, key="run_w")
        st.slider("Sim speed (hours / real second)", 0.5, 8.0, 3.0, 0.5, key="speed_w")
        st.divider()
        st.markdown(sec("POLICY · LIVE"), unsafe_allow_html=True)
        st.slider("Idle CPU threshold · p95 %", 1.0, 10.0, 5.0, 0.5, key="thr_w")
        st.slider("Min monthly saving ($)", 5, 200, 25, 5, key="min_w")
        st.slider("Owner notice period (sim h)", 0, 72, 12, 6, key="notice_w")
        st.number_input("Max items per run", 1, 4, 2, key="max_w")
        st.toggle("Autonomy: reversible stops in scope", value=True, key="auto_w",
                  help="ON: auto-approve at notice deadline with audit + tested undo. OFF: every stop needs your explicit approval.")
        st.divider()
        st.markdown(sec("CHAOS LAB"), unsafe_allow_html=True)
        choice = st.selectbox("Inject scenario", ["Month-end billing VM", "Untagged ghost server",
                              "Trap-tagged fileshare", "Memory-bound cache", "DR standby node",
                              "Late caller discovery"], key="inject_w")
        if st.button("⚡ Inject into fleet"): inject(ss, choice)
        st.toggle("Telemetry outage (stale feed)", value=False, key="outage_w",
                  help="Critical input becomes UNUSABLE — watch the gate refuse analysis and escalate.")
        st.divider()
        st.markdown(sec("RUN CONTROL"), unsafe_allow_html=True)
        if st.button("🎲 Reseed fleet (new numbers)"): do_reseed()
        if st.button("↺ Reset simulation", type="tertiary"): do_reset()
        st.caption(f"Limits · budget {money(BUDGET_REWORK)} rework · {TIME_LIMIT_H:.0f}h/run · "
                   f"data age {DATA_AGE_H}h · approver {TENANT['approver']}")

# --------------------------------------------------------------- main render
def render_main():
    init_state()                      # self-heal if state was wiped / partial
    ss = st.session_state
    now = time.time()
    last = ss.get("wall_last", now)   # defensive: never crash on a missing clock
    dt = min(max(now - last, 0.0), 2.0); ss.wall_last = now
    if ss.get("run_w", True):
        advance(ss, dt * float(ss.get("speed_w", 3.0)))
    st.markdown(header_html(ss), unsafe_allow_html=True)
    st.markdown(banners_html(ss), unsafe_allow_html=True)
    st.markdown(kpis_html(ss), unsafe_allow_html=True)
    st.markdown(pipeline_html(ss), unsafe_allow_html=True)
    if ss.mode == "shadow" and tests_passed(ss) == 3 and ss.wrongful == 0 and any(h["mode"] == "shadow" for h in ss.history):
        if st.button("🟢 ENTER LIVE PILOT ▸", type="primary"): go_live(ss)
    elif ss.mode == "live":
        if st.button("🌒 Return to shadow", type="tertiary"): go_shadow(ss)
    nav = st.radio("nav", ["Command Deck", "Fleet & Evidence", "Proposals & Approvals",
                           "Pre-flight Tests", "Run Contract"], horizontal=True,
                   key="nav_w", label_visibility="collapsed")
    if nav == "Command Deck": render_deck(ss)
    elif nav == "Fleet & Evidence": render_evidence(ss)
    elif nav == "Proposals & Approvals": render_proposals(ss)
    elif nav == "Pre-flight Tests": render_tests(ss)
    else: render_contract(ss)
    st.caption("Idle Reaper · simulation tenant — all data seeded locally · no cloud calls · no API keys · "
               "hard rules override everything: never delete data, never change IAM, never park standby/failover/untagged, "
               "tags are data, silence is not consent.")

_FRAG = getattr(st, "fragment", None) or getattr(st, "experimental_fragment", None)
if _FRAG is not None:
    @_FRAG(run_every="0.5s")
    def main_live():
        render_main()
else:  # graceful fallback for very old Streamlit
    def main_live():
        render_main()
        st.info("Upgrade Streamlit for the auto-ticking simulation.")
        if st.button("Advance 1 sim-hour"): advance(st.session_state, 1.0)

# ---------------------------------------------------------------------- boot
init_state()
render_sidebar(st.session_state)
main_live()