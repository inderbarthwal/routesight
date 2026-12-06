"""Seeded generation, reference answers and counterfactual label swaps."""
import hashlib
import io
import json
import random
from collections import Counter, deque
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .render import COLORS, GRID, LayoutError, render

LEVELS = {"easy": (2, 5), "medium": (3, 7), "hard": (5, 9)}
TYPES = ("direct", "min_changes", "stops", "count_interchange")
NAMES = [a+b for a,b in product(
    "Kor Tal Fen Bel Mir Kav Riv Sor Dor Lor Nav Rav Zor Vel Jor Lum Tek Zan Pra Sen".split(),
    "vi men lo ra ti ko su ni va po re sa mi ru ven".split())]
MOVES = [(a,b) for a,b in product((-1,0,1), repeat=2) if a or b]


def make_map(rng, level):
    grid = GRID[level]
    count, short = LEVELS[level]
    edges, paths = set(), {}
    for color in list(COLORS)[:count]:
        length = rng.randint(short, short+1)
        for _ in range(250):
            path = [(rng.randrange(grid), rng.randrange(grid))]
            while len(path) < length:
                x,y = path[-1]
                choices = [(x+dx,y+dy) for dx,dy in MOVES]
                choices = [p for p in choices if all(0 <= v < grid for v in p)
                           and p not in path and frozenset((path[-1],p)) not in edges]
                if not choices:
                    break
                path.append(rng.choice(choices))
            if len(path) == length:
                break
        else:
            raise LayoutError("No available route")
        edges.update(frozenset(edge) for edge in zip(path,path[1:]))
        paths[color] = path
    points = sorted({point for path in paths.values() for point in path})
    names = dict(zip(points, rng.sample(NAMES,len(points))))
    return {"lines": {c:[names[p] for p in path] for c,path in paths.items()},
            "positions": {name:list(p) for p,name in names.items()}}


def reference(graph, kind, a=None, b=None, color=None):
    lines = graph["lines"]
    if kind == "count_interchange":
        return str(sum(v >= 2 for v in Counter(n for line in lines.values() for n in line).values()))
    if kind == "stops":
        path = lines[color]
        return str(abs(path.index(a)-path.index(b))) if b in path else None
    starts = [c for c,path in lines.items() if a in path]
    if kind == "direct":
        return "yes" if any(b in lines[c] for c in starts) else "no"
    queue = deque((c,0) for c in starts)
    seen = set(starts)
    while queue:
        c, distance = queue.popleft()
        if b in lines[c]:
            return str(distance)
        for neighbor in lines:
            if neighbor not in seen and set(lines[c]).intersection(lines[neighbor]):
                queue.append((neighbor,distance+1))
                seen.add(neighbor)
    return None


def question(graph, kind, rng):
    if kind == "count_interchange":
        return "How many interchange stations are on the map?", reference(graph,kind), None, None
    color = rng.choice(list(graph["lines"]))
    pool = graph["lines"][color] if kind == "stops" else list(graph["positions"])
    for a in rng.sample(pool,len(pool)):
        answers = {p:reference(graph,kind,a,p,color) for p in pool if p != a}
        groups = sorted({v for v in answers.values() if v is not None})
        if len(groups) < 2:
            continue
        before, after = rng.sample(groups,2)
        b,c = [rng.choice([p for p in answers if answers[p]==v]) for v in (before,after)]
        texts = {"direct": f"Can you travel from {a} to {b} without changing lines?",
                 "min_changes": f"What is the minimum number of line changes needed to travel from {a} to {b}?",
                 "stops": f"On the {color} line, how many stops is the journey from {a} to {b}?"}
        swap = {b:c,c:b}
        twin = {"lines": {k:[swap.get(n,n) for n in path] for k,path in graph["lines"].items()},
                "positions": {swap.get(n,n):p for n,p in graph["positions"].items()}}
        return texts[kind], before, twin, reference(twin,kind,a,b,color)
    raise LayoutError("No answer-changing swap")


def generate(out, n, seed):
    if n < 1:
        raise ValueError("--n must be positive")
    out = Path(out)
    out.mkdir(parents=True,exist_ok=True)
    master = random.Random(seed)
    tasks, ledger = [], {}
    # Six singleton counts per 60 maps. Rotate difficulty independently.
    cycle = ("direct","min_changes","stops")*3 + ("count_interchange",)
    with TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        (stage/"images").mkdir()
        for i in range(n):
            level, kind = tuple(LEVELS)[i%3], cycle[i%10]
            for _ in range(1000):
                map_seed = master.getrandbits(63)
                rng = random.Random(map_seed)
                try:
                    graph = make_map(rng,level)
                    q,answer,twin,changed = question(graph,kind,rng)
                    variants = [(graph,answer)] + ([(twin,changed)] if twin else [])
                    batch = []
                    for g,value in variants:
                        image,boxes = render(g,level)
                        buf = io.BytesIO()
                        image.save(buf,format="PNG")
                        data = buf.getvalue()
                        digest = hashlib.sha256(data).hexdigest()
                        if digest in ledger or any(digest == entry[1] for entry in batch):
                            raise LayoutError("Duplicate PNG")
                        batch.append((data,digest,g,value,boxes))
                except LayoutError:
                    continue
                break
            else:
                raise RuntimeError(f"Cannot generate base {i} ({level}/{kind})")
            for data,digest,g,value,boxes in batch:
                tid = f"t{len(tasks)+1:04d}"
                path = f"images/{tid}.png"
                (stage/path).write_bytes(data)
                ledger[digest] = path
                tasks.append(dict(id=tid,pair_id=f"p{i+1:04d}" if twin else None,
                                  seed=map_seed,difficulty=level,qtype=kind,question=q,answer=value,
                                  answer_type="yesno" if kind=="direct" else "int",
                                  image=path,graph=g,label_bounds=boxes))
        (stage/"image_hashes.json").write_text(json.dumps(ledger,indent=2),encoding="utf-8")
        (stage/"tasks.jsonl").write_text("".join(json.dumps(t)+"\n" for t in tasks),encoding="utf-8")
        (out/"images").mkdir(exist_ok=True)
        for p in (stage/"images").iterdir():
            p.replace(out/"images"/p.name)
        for name in ("image_hashes.json","tasks.jsonl"):
            (stage/name).replace(out/name)
    print(f"Generated {len(tasks)} tasks from {n} base maps in {out}")
