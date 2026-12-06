# RouteSight – Technical Explanation

Track 2: Visual Problem & Model Evaluation. Team Null Pointer Exception.

## 1. Problem and image family

**Image family:** synthetic transit (metro) maps: coloured lines, stations, interchanges and labels on a white canvas.

**Visual problem:** can a vision-language model *reason over a diagram* (trace a line, find a route, count steps), not just perceive it? Enterprise documents such as flowcharts, wiring diagrams and network topologies need exactly this skill. Chart-reading questions ("which bar is tallest?") test one glance; our questions need several dependent looks at the same picture.

## 2. Design decisions

| Decision | Why |
| --- | --- |
| Generate the graph first, then draw it | The correct answer comes from the graph, never from a human label, so ground truth is exact. |
| Seeded randomness (`--seed`) | The same seed reproduces the same tasks byte for byte; a new seed gives a fresh, unseen dataset. |
| 8-direction grid paths, no repeated station, no shared segment | Lines stay readable and no two lines overlap on the same segment, so the picture is never ambiguous. |
| Diagonal crossings without a station are allowed | They are traps: two lines cross visually but you cannot change there. A model that "sees" a transfer there is wrong. |
| Interchanges drawn as white circles with a black border | One visual rule, stated in the prompt, so the task is fair. |
| Collision-aware label placement | Labels never overlap lines, stations or other labels; a map whose labels cannot fit is regenerated. |
| Counterfactual twins (two labels swapped) | Same pixels except two names, different correct answer. A model that answers both the same way is not reading the image. |
| Answers as plain strings (`yes`/`no`, integers) | Simple, exact grading; the model is asked to reply `ANSWER: <value>`. |

## 3. Task variation strategy

Variation is structural, not cosmetic:

- **Difficulty level** changes the grid (6 × 6, 7 × 7, 8 × 8), number of lines (2, 3, 5), stations per line (5–6, 7–8, 9–10) and label size.
- **Question type** changes the reasoning needed:
  - `direct`: is there one line through both stations? (yes/no)
  - `min_changes`: breadth-first search over the line graph.
  - `stops`: count segments along one coloured line.
  - `count_interchange`: count stations served by two or more lines.
- **Twins** change the answer while keeping the geometry fixed.
- **Every map is new**: a SHA-256 ledger rejects any duplicate image.

## 4. Assumptions

- A transfer is only possible at a drawn station shared by two lines.
- "Stops" counts travel segments between the two named stations on the named line.
- Unparseable or missing model answers count as wrong.
- Random and majority baselines must stay below 50%, otherwise the dataset is too easy to guess.

## 5. Validation evidence

`python -m routesight validate --out out_en` runs seven checks and stops on the first failure. Log: `out_en/validation_log.txt`.

1. An independent oracle, which re-parses each question and recomputes the answer from the graph, matches every stored answer: **143/143**.
2. Each twin pair has the same question and route geometry, exactly two swapped labels, and a different answer.
3. Labels are unique and every label lies inside the canvas.
4. Every PNG matches a fresh pixel-exact re-render.
5. Every PNG hash is unique and matches the ledger.
6. No answer appears in its question text.
7. Random (32.9%) and majority (43.4%) baselines stay below 50%.

**Manual fixes:** none to the generated tasks. During development we changed the question language from Hinglish to English and regenerated the dataset; all checks passed again.

## 6. Model choice and findings

**Model under test:** Gemini 3.5 Flash Lite (Google AI Studio free tier), image + question only. Results: `out_en/report.html`, raw answers: `out_en/results/gemini.jsonl`.

| | Easy | Medium | Hard | Overall |
| --- | ---: | ---: | ---: | ---: |
| Gemini 3.5 Flash Lite | 97.9% | 87.5% | 70.8% | 85.3% |
| Random baseline | 42.6% | 31.2% | 25.0% | 32.9% |

| Question type | Gemini |
| --- | ---: |
| direct | 97.8% |
| min_changes | 87.0% |
| stops | 72.7% |
| count_interchange | 71.4% (7 tasks only) |

**Strengths:** finding which line serves a station is nearly perfect.
**Weaknesses:** tracing along a line and counting stops; accuracy falls 27 points from easy to hard maps.
**Image-blind rate:** 4 of 68 twin pairs (5.9%) got the same answer although the correct answer changed. Example: tasks t0028/t0029, correct 1 and 0, Gemini answered 2 on both.

## 7. Reused components and tools

- Python standard library, Pillow (rendering), requests (HTTP). No external datasets.
- Pillow's bundled font for labels.
- Coding assistants: ChatGPT and Claude helped write and review code. Every result above was produced by running the code.

## 8. Limitations and next steps

- One model evaluated so far; the Ollama adapter is implemented but was not part of the reported run.
- `count_interchange` has only 7 tasks because a label swap cannot change its answer, so it has no twins.
- Next: compare several models, add new diagram families (flowcharts, circuits), and a harder level aimed at frontier models.
