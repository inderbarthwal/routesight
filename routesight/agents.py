"""Offline and image-only agents. Online adapters receive only the PNG and question."""
import base64
import os
import random
import re
import time
from collections import Counter

import requests

PATTERNS = {
    "direct": r"Can you travel from (\w+) to (\w+) without changing lines\?",
    "min_changes": r"What is the minimum number of line changes needed to travel from (\w+) to (\w+)\?",
    "stops": r"On the (\w+) line, how many stops is the journey from (\w+) to (\w+)\?",
    "count_interchange": r"How many interchange stations are on the map\?",
}
AGENTS = ("oracle","random","majority","gemini","ollama")


def oracle(task):
    kind, lines = task["qtype"], task["graph"]["lines"]
    match = re.fullmatch(PATTERNS[kind],task["question"])
    if not match:
        raise ValueError("Unrecognised question")
    if kind == "count_interchange":
        names = set().union(*lines.values())
        return str(sum(sum(n in path for path in lines.values()) > 1 for n in names))
    if kind == "stops":
        line,a,b = match.groups()
        path = lines[line]
        start,end = sorted((path.index(a),path.index(b)))
        return str(len(path[start:end]))
    a,b = match.groups()
    if kind == "direct":
        return "yes" if any({a,b}.issubset(path) for path in lines.values()) else "no"
    # A breadth-first layer contains all stations reachable with k changes.
    frontier, visited_lines, changes = {a}, set(), 0
    while frontier:
        next_stations = set()
        for line,path in lines.items():
            if line not in visited_lines and frontier.intersection(path):
                next_stations.update(path)
                visited_lines.add(line)
        if b in next_stations:
            return str(changes)
        frontier = next_stations
        changes += 1
    raise ValueError("Disconnected min_changes question")


def majority(tasks):
    counts = {}
    for t in tasks:
        counts.setdefault(t["qtype"],Counter())[t["answer"]] += 1
    return {k:min(c,key=lambda v:(-c[v],v)) for k,c in counts.items()}


def guess(task):
    rng = random.Random(f"routesight:{task['seed']}:{task['id']}")
    return rng.choice(("yes","no")) if task["answer_type"]=="yesno" else str(rng.randrange(6))


def parse(raw, answer_type):
    parts = re.split(r"\bANSWER\s*:\s*",raw,flags=re.I)
    if len(parts)<2:
        return None
    pattern = r"\b(yes|no)\b" if answer_type=="yesno" else r"(?<!\w)-?\d+\b"
    match = re.search(pattern,parts[-1].lower())
    return match.group() if match else None


def vision(agent, png, question):
    encoded = base64.b64encode(png).decode("ascii")
    prompt = (question + "\nWhite circles mark interchanges. A crossing without a station "
              "does not connect lines. Stops count travel segments.\nReply in the format ANSWER: <value>")
    if agent == "ollama":
        endpoint = os.getenv("OLLAMA_HOST","http://localhost:11434").rstrip("/")
        response = requests.post(endpoint+"/api/generate",json={
            "model":os.getenv("OLLAMA_MODEL","qwen2.5vl"),"stream":False,
            "prompt":prompt,"images":[encoded]},timeout=(10,240))
        response.raise_for_status()
        return response.json()["response"]
    model = os.environ["GEMINI_MODEL"].removeprefix("models/")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {"contents":[{"parts":[{"inline_data":{"mime_type":"image/png","data":encoded}},
                                      {"text":prompt}]}]}
    for attempt in range(5):
        response = requests.post(url,headers={"x-goog-api-key":os.environ["GEMINI_API_KEY"]},
                                 json=payload,timeout=(10,120))
        time.sleep(4.5)
        if response.status_code != 429 or attempt == 4:
            response.raise_for_status()
            candidates = response.json().get("candidates",[])
            if not candidates:
                return ""
            return "\n".join(p.get("text","") for p in candidates[0].get("content",{}).get("parts",[])
                             if not p.get("thought"))
        retry = response.headers.get("Retry-After","")
        time.sleep(max(2**attempt,float(retry) if retry.isdigit() else 0))
