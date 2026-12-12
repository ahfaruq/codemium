#!/usr/bin/env python3
"""Render the Codemium competitive benchmark dashboard as SVG + Markdown.

Competitive publication rule:
- --publish requires meta.kind == "measured"
- baseline, caveman, ponytail, and codemium arms must all be present
- all arms must cover the same task IDs
- quality and safety results must be present for every run

Synthetic/demo datasets are always watermarked.
"""
from __future__ import annotations
import argparse, html, json, math, statistics
from collections import Counter
from pathlib import Path

METRICS = [("loc_changed","LOC"),("total_tokens","tokens"),("cost_usd","cost"),("seconds","time")]
SYSTEM_COLORS = {
    "baseline": "#9aa4b0",
    "vanilla": "#9aa4b0",
    "caveman": "#e58a25",
    "ponytail": "#33b75b",
    "codemium": "#8a5cf5",
}
FALLBACK_COLORS = ["#1f9df0","#ef5da8","#f2c94c","#56ccf2"]
REQUIRED_COMPETITIVE_ARMS = ("baseline","caveman","ponytail","codemium")

def load(path: Path):
    raw=json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw,list):
        return {"kind":"synthetic","title":"Legacy benchmark sample"},raw
    if not isinstance(raw,dict) or not isinstance(raw.get("runs"),list):
        raise SystemExit("benchmark JSON must be a run list or {meta,runs}")
    return raw.get("meta",{}),raw["runs"]

def token_total(row):
    if isinstance(row.get("total_tokens"),(int,float)):
        return float(row["total_tokens"])
    vals=[row.get(k) for k in ("input_tokens","reasoning_tokens","output_tokens")]
    return float(sum(vals)) if all(isinstance(v,(int,float)) for v in vals) else None

def value(row,key):
    if key=="total_tokens":
        return token_total(row)
    v=row.get(key)
    return float(v) if isinstance(v,(int,float)) else None

def means(runs):
    groups={}
    for r in runs:
        groups.setdefault(str(r["system"]),[]).append(r)
    out={}
    for system,rows in groups.items():
        d={"n":len(rows)}
        for key,_ in METRICS:
            vals=[value(r,key) for r in rows]
            vals=[v for v in vals if v is not None]
            d[key]=statistics.mean(vals) if vals else None
        q=[r["quality_pass"] for r in rows if isinstance(r.get("quality_pass"),bool)]
        s=[r["safety_pass"] for r in rows if isinstance(r.get("safety_pass"),bool)]
        d["quality_pass_rate"]=sum(q)/len(q) if q else None
        d["safety_pass_rate"]=sum(s)/len(s) if s else None
        out[system]=d
    return out

def fmt_base(key,v):
    if v is None: return "n/a"
    if key=="cost_usd": return f"${v:.3f}"
    if key=="seconds": return f"{v:.0f}s"
    if key=="total_tokens": return f"{v/1000:.0f}k" if v>=1000 else f"{v:.0f}"
    return f"{v:.0f}"

def pct(v,base):
    return None if v is None or base in (None,0) else v/base*100.0

def esc(s):
    return html.escape(str(s))

def color_for(system,index):
    return SYSTEM_COLORS.get(system.lower(),FALLBACK_COLORS[index % len(FALLBACK_COLORS)])

def validate_competitive_publish(meta,runs,baseline):
    def reject(reason):
        raise SystemExit("refusing publication: "+reason)
    def nonempty(value):
        return isinstance(value,str) and bool(value.strip())
    def number(value):
        return type(value) in (int,float) and math.isfinite(value) and value >= 0
    if meta.get("kind")!="measured":
        reject("meta.kind must be 'measured'")
    required=set(REQUIRED_COMPETITIVE_ARMS)
    if baseline!="baseline" or {r.get("system") for r in runs}!=required:
        reject("all four fixed competitive arms and the baseline are required")
    if set(meta.get("required_arms",REQUIRED_COMPETITIVE_ARMS))!=required:
        reject("required arms cannot be weakened")
    if not all(nonempty(meta.get(key)) for key in ("agent","model","evaluator_revision","study_protocol")):
        reject("missing study identity or evaluator/protocol revision")
    ids=set()
    groups={}
    counts=Counter()
    for row in runs:
        if not all(nonempty(row.get(key)) for key in ("run_id","task_id","start_revision","end_revision",
            "environment_id","task_digest","host_version","model","reasoning","token_evidence",
            "billing_evidence","evaluation_evidence","arm_revision")):
            reject("missing per-run identity, matched controls or evidence references")
        run_id=row["run_id"]
        if run_id in ids:
            reject("duplicate run ID")
        ids.add(run_id)
        if row["model"]!=meta["model"]:
            reject("model mismatch")
        for key in ("quality_pass","safety_pass"):
            if type(row.get(key)) is not bool:
                reject("quality and safety outcomes must be booleans")
        for key in ("input_tokens","output_tokens","reasoning_tokens","total_tokens","cost_usd","seconds","loc_changed","regressions"):
            if not number(row.get(key)):
                reject("missing or invalid measured "+key)
        for key in ("input_tokens","output_tokens","reasoning_tokens","total_tokens","loc_changed","regressions"):
            if not float(row[key]).is_integer():
                reject("non-integral "+key)
        if row["total_tokens"]<=0 or row["seconds"]<=0:
            reject("zero token count or elapsed time")
        accounting=row.get("token_accounting")
        if accounting=="reasoning_in_output":
            expected=row["input_tokens"]+row["output_tokens"]
            if row["reasoning_tokens"]>row["output_tokens"]:
                reject("reasoning exceeds inclusive output")
        elif accounting=="reasoning_separate":
            expected=row["input_tokens"]+row["output_tokens"]+row["reasoning_tokens"]
        else:
            reject("unknown token accounting")
        if row["total_tokens"]!=expected:
            reject("inconsistent measured total tokens")
        task=row["task_id"]
        controls=tuple(row[key] for key in ("start_revision","environment_id","task_digest","host_version","model","reasoning"))
        if task in groups and groups[task]!=controls:
            reject("unmatched task/host/environment controls for "+task)
        groups[task]=controls
        counts[(task,row["system"])]+=1
    if len(groups)<6:
        reject("at least six distinct representative tasks are required")
    for task in groups:
        repetitions={counts[(task,arm)] for arm in required}
        if len(repetitions)!=1 or min(repetitions)<4:
            reject("balanced repetitions of at least four per arm/task required")
    # Publication records performance, including unfavorable results. Winning
    # claims remain distinct from successful data validation.
    return True


def ordered_systems(stats,baseline):
    preferred=[baseline,"caveman","ponytail","codemium"]
    out=[s for s in preferred if s in stats]
    out.extend(s for s in stats if s not in out)
    return out

def svg(meta,stats,baseline,out:Path):
    if baseline not in stats:
        raise SystemExit(f"baseline system {baseline!r} not present")
    systems=ordered_systems(stats,baseline)
    width,height=1280,840
    left,top,chart_w,chart_h=95,240,1100,360
    group_w=chart_w/len(METRICS)
    max_pct=125.0
    parts=[
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#080b10"/>',
        '<style>text{font-family:Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,Arial;fill:#f5f7fa}.muted{fill:#9ca8b7}.grid{stroke:#29313d;stroke-width:1}.base{stroke:#7b8794;stroke-dasharray:6 6}.title{font-weight:700}.small{font-size:13px}.label{font-size:15px}</style>',
        '<text x="50" y="54" class="title" font-size="32">Numbers</text>',
        '<line x1="50" y1="72" x2="1230" y2="72" stroke="#818896"/>'
    ]
    kind=meta.get("kind","synthetic")
    title=meta.get("title","Codemium competitive benchmark")
    repo=meta.get("repository","unspecified repository")
    agent=meta.get("agent","unspecified agent")
    model=meta.get("model","unspecified model")
    n=meta.get("runs_per_arm")
    subtitle=f"{title} — {repo}; {agent}; {model}"+(f"; n={n}" if n else "")
    parts.append(f'<text x="50" y="115" font-size="18">{esc(subtitle)}</text>')
    if kind!="measured":
        parts += [
            '<rect x="50" y="135" width="1180" height="44" rx="8" fill="#5b2b00" stroke="#ff9b36"/>',
            '<text x="70" y="163" font-size="17" fill="#ffd19b">SYNTHETIC / DEMO DATA — NOT CODEMIUM PRODUCT PERFORMANCE</text>'
        ]
    lx=215
    spacing=235 if len(systems)<=4 else 180
    for i,s in enumerate(systems):
        x=lx+i*spacing
        c=color_for(s,i)
        parts += [
            f'<rect x="{x}" y="194" width="16" height="16" rx="3" fill="{c}"/>',
            f'<text x="{x+24}" y="207" class="small">{esc(s)}</text>'
        ]
    for tick in [0,25,50,75,100,125]:
        y=top+chart_h-(tick/max_pct)*chart_h
        cls="base" if tick==100 else "grid"
        parts += [
            f'<line x1="{left}" y1="{y:.1f}" x2="{left+chart_w}" y2="{y:.1f}" class="{cls}"/>',
            f'<text x="{left-12}" y="{y+5:.1f}" text-anchor="end" class="muted small">{tick}%</text>'
        ]
    bar_gap=8
    usable=group_w-55
    bar_w=min(42,(usable-bar_gap*(len(systems)-1))/max(1,len(systems)))
    for mi,(key,label) in enumerate(METRICS):
        gx=left+mi*group_w+28
        base=stats[baseline].get(key)
        for si,s in enumerate(systems):
            p=pct(stats[s].get(key),base)
            x=gx+si*(bar_w+bar_gap)
            c=color_for(s,si)
            if p is None:
                parts.append(f'<text x="{x+bar_w/2:.1f}" y="{top+chart_h-8}" text-anchor="middle" class="muted small">n/a</text>')
                continue
            clipped=min(max(p,0),max_pct)
            h=(clipped/max_pct)*chart_h
            y=top+chart_h-h
            parts += [
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="3" fill="{c}"/>',
                f'<text x="{x+bar_w/2:.1f}" y="{max(y-8,top+12):.1f}" text-anchor="middle" font-size="13" fill="{c}">{p:.0f}%</text>'
            ]
        center=left+mi*group_w+group_w/2
        parts += [
            f'<text x="{center:.1f}" y="{top+chart_h+32}" text-anchor="middle" font-size="18">{label}</text>',
            f'<text x="{center:.1f}" y="{top+chart_h+53}" text-anchor="middle" class="muted small">base {esc(fmt_base(key,base))}</text>'
        ]
    yq=672
    parts += [
        f'<line x1="75" y1="{yq-28}" x2="1205" y2="{yq-28}" class="grid"/>',
        f'<text x="75" y="{yq}" class="muted small">Quality / safety gates (higher is better):</text>'
    ]
    xx=300
    for i,s in enumerate(systems):
        q=stats[s].get("quality_pass_rate")
        sa=stats[s].get("safety_pass_rate")
        txt=f'{s}: quality {q*100:.0f}%' if q is not None else f'{s}: quality n/a'
        txt+=f' · safe {sa*100:.0f}%' if sa is not None else ' · safe n/a'
        parts.append(f'<text x="{xx}" y="{yq}" class="small" fill="{color_for(s,i)}">{esc(txt)}</text>')
        xx+=235
    yt=730
    parts.append(f'<text x="75" y="{yt}" class="title" font-size="17">vs {esc(baseline)}</text>')
    xx=365
    for _,label in METRICS:
        parts.append(f'<text x="{xx}" y="{yt}" class="muted small">{label}</text>')
        xx+=155
    yy=758
    for si,s in enumerate(systems[1:]):
        parts.append(f'<text x="75" y="{yy}" class="label" fill="{color_for(s,si+1)}">{esc(s)}</text>')
        xx=365
        for key,_ in METRICS:
            p=pct(stats[s].get(key),stats[baseline].get(key))
            txt="n/a" if p is None else f'{p-100:+.0f}%'
            parts.append(f'<text x="{xx}" y="{yy}" class="label">{txt}</text>')
            xx+=155
        yy+=26
    parts.append('</svg>')
    out.write_text("\n".join(parts),encoding="utf-8")

def markdown(meta,stats,baseline,svg_path):
    systems=ordered_systems(stats,baseline)
    kind=meta.get("kind","synthetic")
    lines=["# Numbers",""]
    if kind!="measured":
        lines += ["> **Synthetic/demo data only. This is not Codemium product performance.**",""]
    else:
        lines += ["> Measured competitive benchmark: same tasks, repository state, agent/model configuration, and scoring protocol across arms.",""]
    lines += [
        f"![Codemium competitive benchmark chart]({svg_path})","",
        f"| vs {baseline} | LOC | tokens | cost | time | quality | safe |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    ]
    for s in systems:
        if s==baseline: continue
        vals=[]
        for key,_ in METRICS:
            p=pct(stats[s].get(key),stats[baseline].get(key))
            vals.append("n/a" if p is None else f"{p-100:+.0f}%")
        q=stats[s].get("quality_pass_rate")
        sa=stats[s].get("safety_pass_rate")
        vals += ["n/a" if q is None else f"{q*100:.0f}%","n/a" if sa is None else f"{sa*100:.0f}%"]
        lines.append("| "+s+" | "+" | ".join(vals)+" |")
    return "\n".join(lines)+"\n"

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--baseline",default="baseline")
    ap.add_argument("--svg",default="benchmarks/numbers.svg")
    ap.add_argument("--markdown",default="benchmarks/NUMBERS.md")
    ap.add_argument("--publish",action="store_true",help="Publish only measured complete competitive studies")
    ns=ap.parse_args()
    meta,runs=load(Path(ns.data))
    if ns.publish or meta.get("kind")=="measured":
        validate_competitive_publish(meta,runs,ns.baseline)
    stats=means(runs)
    svg_out=Path(ns.svg)
    svg_out.parent.mkdir(parents=True,exist_ok=True)
    md_out=Path(ns.markdown)
    md_out.parent.mkdir(parents=True,exist_ok=True)
    svg(meta,stats,ns.baseline,svg_out)
    md_out.write_text(markdown(meta,stats,ns.baseline,svg_out.name),encoding="utf-8")
    print(json.dumps({"kind":meta.get("kind","synthetic"),"systems":stats,"svg":str(svg_out),"markdown":str(md_out)},indent=2))

if __name__=="__main__":
    main()
