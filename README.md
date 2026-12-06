# RouteSight

**A Visual Task Factory that tests whether vision-language models can reason over diagrams, not just perceive them.**

Built for the Innodata AI Hackathon 2026 (Challenge 02: Visual Task Factory).

RouteSight generates fictional transit maps, asks questions that require tracing lines across the image, and computes every correct answer from the generated graph. Counterfactual twins keep the map identical, swap two station names and change the correct answer. A model that gives the same answer on both twins is not reading the image.

![Twin example](docs/twin_example.png)

## Results (seed 42, 75 base maps, 143 tasks)

| Agent | Overall | Easy | Medium | Hard |
| --- | ---: | ---: | ---: | ---: |
| Oracle (graph) | 100.0% | 100.0% | 100.0% | 100.0% |
| **Gemini 3.5 Flash Lite** | **85.3%** | **97.9%** | **87.5%** | **70.8%** |
| Majority baseline | 43.4% | 46.8% | 43.8% | 39.6% |
| Random baseline | 32.9% | 42.6% | 31.2% | 25.0% |

| Question type | Gemini 3.5 Flash Lite |
| --- | ---: |
| Direct reachability (same line?) | 97.8% (45/46) |
| Minimum line changes | 87.0% (40/46) |
| Stops along a line | 72.7% (32/44) |
| Interchange count | 71.4% (5/7) |

**Image-blind rate:** Gemini gave the same answer on both images in 4 of 68 twin pairs (5.9%), although the correct answer differed every time.

![Results chart](docs/results_chart.png)

Key findings:
- Accuracy falls 27 points from easy to hard maps, so difficulty is real and graded.
- The model finds which line serves a station almost perfectly, but struggles to trace along a line and count stops.
- Twins expose answers that do not depend on the image.

Full report with failure examples: open `out_en/report.html` in a browser.

## Quick start

```sh
python -m pip install -r requirements.txt
python -m routesight demo
```

Then open `out/report.html`. The demo generates the dataset, runs all validation checks, scores the offline agents and writes the report. No API key is needed.

## How it works

```mermaid
flowchart TD
    A[Seeded path generator] --> B[Station graph]
    B --> C[Questions and label swaps]
    C --> D[Pillow renderer]
    C --> E[Task manifest]
    D --> F[PNGs and hash ledger]
    E --> G[Validation and offline agents]
    F --> G
    E --> H[Question text]
    H --> I[Vision agents]
    F --> I
    G --> J[Results and HTML report]
    I --> J
```

**Maps.** Each line is a random path on a grid using eight directions. A station shared by two or more lines is an interchange, drawn as a white circle with a black border. Two diagonal segments can cross without a station: that crossing permits no transfer, which acts as a trap.

| Level | Grid | Lines | Stations per line | Font |
| --- | --- | ---: | ---: | --- |
| easy | 6 × 6 | 2 | 5–6 | large |
| medium | 7 × 7 | 3 | 7–8 | medium |
| hard | 8 × 8 | 5 | 9–10 | small |

**Questions and answers.** Every answer is computed from the graph, never hand-labelled.

| Type | Question | Answer rule |
| --- | --- | --- |
| direct | Can you travel from A to B without changing lines? | yes if one line serves both stations |
| min_changes | Minimum number of line changes from A to B? | breadth-first search over the line graph |
| stops | On the X line, how many stops from A to B? | index difference along the line |
| count_interchange | How many interchange stations are on the map? | stations served by two or more lines |

**Counterfactual twins.** For direct, min_changes and stops questions, a twin swaps two station labels on the same map. It is kept only if the correct answer changes. Interchange counts do not change under a label swap, so those tasks have no twin.

## Validation

Every build is checked, and `validate` exits with an error if any check fails:

1. An independent oracle, which parses the question text, matches every stored answer (100%).
2. Each twin pair keeps the same question and route geometry, swaps exactly two labels, and has a different answer.
3. Station labels are unique and every label lies inside the canvas.
4. Every PNG matches a fresh pixel-exact re-render.
5. Every PNG hash is unique and matches the ledger.
6. No answer appears in its question text.
7. Random and majority baselines score below 50%.

## Commands

```sh
python -m routesight generate --n 75 --seed 42 --out out_en
python -m routesight validate --out out_en
python -m routesight run --agents oracle,random,majority,gemini --out out_en
python -m routesight report --out out_en
```

Each command accepts `--out DIRECTORY`. The runner is resumable: if it stops, run the same command again and it continues from the last saved task.

## Running a vision model

**Gemini (free tier).** Get a key in [Google AI Studio](https://aistudio.google.com/). In Windows CMD:

```bat
set GEMINI_API_KEY=your-key
set GEMINI_MODEL=gemini-3.5-flash-lite
python -m routesight run --agents gemini --out out_en
python -m routesight report --out out_en
```

In PowerShell use `$env:GEMINI_API_KEY = "your-key"`; in Bash use `export GEMINI_API_KEY=your-key`. Requests pause 4.5 seconds after each response and retry on HTTP 429.

**Ollama (local).** Run `ollama pull qwen2.5vl`, then `python -m routesight run --agents ollama --out out_en`.

Both adapters send only the PNG and the question, and ask for `ANSWER: <value>`. Unparseable responses count as incorrect.

## Project layout

| File | Responsibility |
| --- | --- |
| routesight/generate.py | Seeded maps, graph answers, twins, manifest and SHA-256 ledger |
| routesight/render.py | 900 × 900 rendering with collision-aware label placement |
| routesight/agents.py | Oracle, baselines, Gemini and Ollama adapters, answer parsing |
| routesight/evaluate.py | Validation, resumable runs and HTML report |
| routesight/__main__.py | CLI commands |
| test_maps.py | Five-map rendering smoke test |

Keep the pinned Pillow version: validation re-renders every image pixel-for-pixel, and font metrics can differ between Pillow versions.
