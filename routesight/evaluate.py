"""Audit datasets, run resumable agents and build a static report."""
import hashlib
import html
import io
import json
import os
import re
from collections import defaultdict

from PIL import Image, ImageChops
from .agents import AGENTS, guess, majority, oracle, parse, vision
from .generate import GRID, LEVELS, TYPES
from .render import render


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def pairs(tasks):
    groups = defaultdict(list)
    for t in tasks:
        if t["pair_id"] is not None:
            groups[t["pair_id"]].append(t)
    return groups


def validate(out):
    tasks = rows(out/"tasks.jsonl")
    check(tasks,"Empty dataset")
    for t in tasks:
        check(oracle(t)==t["answer"],f"Oracle mismatch: {t['id']}")
    print(f"Oracle: {len(tasks)}/{len(tasks)} (100%)",flush=True)
    check(len({t["id"] for t in tasks})==len(tasks),"Duplicate ID")
    for pair,group in pairs(tasks).items():
        check(len(group)==2,f"{pair}: incomplete pair")
        a,b = group
        check(a["question"]==b["question"] and a["answer"]!=b["answer"] and
              all(a[k]==b[k] for k in ("difficulty","seed","qtype")),f"{pair}: invalid twin")
        p,q = [t["graph"]["positions"] for t in group]
        changed = [n for n in p if p[n]!=q.get(n)]
        check(p.keys()==q.keys() and len(changed)==2 and p[changed[0]]==q[changed[1]]
              and p[changed[1]]==q[changed[0]],f"{pair}: invalid swap")
        def geometry(t):
            g=t["graph"]
            return {c:[g["positions"][n] for n in path] for c,path in g["lines"].items()}
        check(geometry(a)==geometry(b),f"{pair}: route geometry changed")
    ledger = json.loads((out/"image_hashes.json").read_text())
    observed = {}
    for t in tasks:
        tid, g, level = t["id"],t["graph"],t["difficulty"]
        check((t["pair_id"] is None)==(t["qtype"]=="count_interchange"),f"{tid}: pairing")
        pos = g["positions"]
        coords = set(tuple(p) for p in pos.values())
        check(len(coords)==len(pos) and set(pos)==set().union(*g["lines"].values()),f"{tid}: labels")
        check(all(len(p)==2 and all(isinstance(k,int) and 0<=k<GRID[level] for k in p)
                  for p in coords),f"{tid}: grid")
        edges = set()
        count,short = LEVELS[level]
        check(len(g["lines"])==count,f"{tid}: line count")
        for path in g["lines"].values():
            check(len(set(path))==len(path) and len(path) in (short,short+1),f"{tid}: route")
            for a,b in zip(path,path[1:]):
                edge = frozenset((a,b))
                check(edge not in edges and max(abs(i-j) for i,j in zip(pos[a],pos[b]))==1,
                      f"{tid}: segment")
                edges.add(edge)
        expected, boxes = render(g,level)
        check(boxes==t["label_bounds"] and all(0<=x<X<=900 and 0<=y<Y<=900
              for x,y,X,Y in boxes.values()),f"{tid}: label bounds")
        data = (out/t["image"]).read_bytes()
        with Image.open(io.BytesIO(data)) as im:
            check(im.format=="PNG" and im.size==expected.size and
                  not ImageChops.difference(im.convert("RGB"),expected).getbbox(),f"{tid}: image mismatch")
        digest = hashlib.sha256(data).hexdigest()
        check(digest not in observed,f"{tid}: duplicate image")
        observed[digest]=t["image"]
        check(not re.search(r"\b"+re.escape(t["answer"])+r"\b",t["question"],re.I),f"{tid}: leak")
    check(observed==ledger,"Image ledger mismatch")
    common = majority(tasks)
    for name,fn in [("random",guess),("majority",lambda t:common[t["qtype"]])]:
        score = sum(fn(t)==t["answer"] for t in tasks)/len(tasks)
        print(f"{name}: {score:.1%}")
        check(score<0.5,f"{name} baseline reached 50%")
    print("All six validation checks passed.")


def fingerprint(out):
    return hashlib.sha256((out/"tasks.jsonl").read_bytes()).hexdigest()


def run(out, agents):
    tasks = rows(out/"tasks.jsonl")
    dataset = fingerprint(out)
    common = majority(tasks)
    results = out/"results"
    results.mkdir(exist_ok=True)
    check(all(a in AGENTS for a in agents),"Unknown agent")
    for agent in agents:
        model = (os.environ["GEMINI_MODEL"] if agent=="gemini" else
                 os.getenv("OLLAMA_MODEL","qwen2.5vl") if agent=="ollama" else agent)
        dest = results/f"{agent}.jsonl"
        old = rows(dest) if dest.exists() else []
        saved = {r["id"]:r for r in old if r["dataset"]==dataset and r["model"]==model}
        tmp = dest.with_suffix(".tmp")
        with tmp.open("w",encoding="utf-8") as f:
            for t in tasks:
                r = saved.get(t["id"])
                if r:
                    f.write(json.dumps(r)+"\n")
        tmp.replace(dest)
        with dest.open("a",encoding="utf-8") as f:
            for t in tasks:
                if t["id"] in saved:
                    continue
                if agent=="oracle":
                    pred = oracle(t)
                elif agent=="random":
                    pred = guess(t)
                elif agent=="majority":
                    pred = common[t["qtype"]]
                else:
                    pred = parse(vision(agent,(out/t["image"]).read_bytes(),t["question"]),t["answer_type"])
                r = dict(id=t["id"],dataset=dataset,model=model,prediction=pred)
                f.write(json.dumps(r)+"\n")
                f.flush()
                saved[t["id"]]=r
        print(f"{agent}: {sum(saved[t['id']]['prediction']==t['answer'] for t in tasks)}/{len(tasks)}")


def report(out):
    tasks = rows(out/"tasks.jsonl")
    dataset = fingerprint(out)
    esc = lambda value: html.escape(str(value))
    predictions = {}
    for agent in AGENTS:
        path = out/"results"/f"{agent}.jsonl"
        if path.exists():
            pred = {r["id"]:r["prediction"] for r in rows(path) if r["dataset"]==dataset}
            if pred:
                predictions[agent]=pred
    check(predictions,"Run an agent on this dataset first")
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>RouteSight report</title><style>body{font:16px/1.5 system-ui;color:#172732;max-width:1100px;margin:auto;padding:24px}table{border-collapse:collapse;width:100%;margin-bottom:2em}td,th{padding:8px;text-align:left;border-bottom:1px solid #cad4da}.scroll{overflow:auto}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr));gap:16px}figure{margin:0;border:1px solid #cad4da;padding:12px}img{width:100%}</style><h1>RouteSight evaluation</h1>',
             f'<p>{len(tasks)} tasks · {len(pairs(tasks))} twin pairs. Accuracy includes missing and unparseable predictions as incorrect.</p>']
    def ratio(x,n):
        return f"{100*x/n:.1f}% ({x}/{n})" if n else "—"
    def table(title,headers,records):
        parts.append(f'<h2>{title}</h2><div class="scroll"><table><tr>'+''.join(f'<th>{esc(h)}</th>' for h in headers)+'</tr>')
        for record in records:
            parts.append('<tr>'+''.join(f'<td>{esc(v)}</td>' for v in record)+'</tr>')
        parts.append('</table></div>')
    for key,values in [("qtype",TYPES),("difficulty",LEVELS)]:
        records=[]
        for agent,pred in predictions.items():
            cells=[agent]
            for value in ["Overall",*values]:
                group=[t for t in tasks if value=="Overall" or t[key]==value]
                cells.append(ratio(sum(pred.get(t["id"])==t["answer"] for t in group),len(group)))
            records.append(cells)
        table("Accuracy by "+("question type" if key=="qtype" else key),["Agent","Overall",*values],records)
    groups = pairs(tasks)
    records=[]
    for agent,pred in predictions.items():
        answers=[[pred.get(t["id"]) for t in group] for group in groups.values()]
        valid=[v for v in answers if len(v)==2 and None not in v]
        records.append([agent,ratio(sum(a==b for a,b in valid),len(valid)),f"{len(valid)}/{len(groups)}"])
    table("Image-blind rate",["Agent","Same answer on both twins","Pairs with two parsed answers"],records)
    parts.append('<h2>Failure examples</h2><div class="cards">')
    seen=set()
    vision_agents = [a for a in ("gemini","ollama") if a in predictions]
    for t in tasks:
        for agent in (vision_agents or ["majority","random"]):
            pred=predictions.get(agent,{})
            if t["id"] not in pred or pred[t["id"]]==t["answer"]:
                continue
            parts.append(f'<figure><a href="{esc(t["image"])}"><img loading="lazy" alt="Map for {esc(t["id"])}" src="{esc(t["image"])}"></a><figcaption><strong>{esc(t["question"])}</strong><br>{esc(agent)}: {esc(pred[t["id"]] or "unparseable")} · Correct: {esc(t["answer"])}</figcaption></figure>')
            seen.add(t["id"])
            break
        if len(seen)==6:
            break
    if not seen:
        parts.append("<p>No failures among recorded predictions.</p>")
    parts.append("</div></html>")
    (out/"report.html").write_text("\n".join(parts),encoding="utf-8")
    print(out/"report.html")
