# Frugal-Bridge — test results log (single source of truth)

Purpose: every test, setup, number and conclusion, so nothing is lost when the chat is compacted or a new
session starts. Design doc: `DESIGN.md`
(this file keeps the full detail).

Last update: 2026-11-10 (step 2 done).

## 0. Goal of the tests (the brief, kept exact in meaning)
- **Quality must stay top ("wa3ra") — this comes first.** Then the lowest price that keeps that quality.
- "A cheap model is not automatically fine": find, per kind of work, which model + effort keeps top quality,
  when to route up, and why — with numbers.
- Do not add effort levels or tests that bring nothing; keep what matters.
- The system is portable (any harness, any provider); one real setup is evidence only, never named in the design.

## 1. Harness (how every test runs)
- Folder: `abtest/ (private harness, not published)/`. Python: path in `abtest/.env_local/py.txt`; repo venv `.venv` for pytest.
- `llm.py` — raw Anthropic API call, prompt caching (5 min default, 1 h optional), retries on connection/overload
  errors (added after 2 runs died with `APIConnectionError`).
- `runner.py` — neutral agent loop (bash/read/write/edit tools), `Session`, `run_task`, `cost()` at API list prices.
- Prices used (per 1M tokens): see `runner.PRICES` / DESIGN §9. Costs below are API-price USD, per run.
- Quality measures: hidden tests the agent never sees; exact checkers; blind judge = Opus 5.5 high, arms hidden.
- Runners: `runner.py` (S), `runner_l.py` (L + routing/effort/map arms), `runner_xl.py`, `runner_xl2.py`,
  `runner_loop.py`, `runner_loop2.py`, `runner_sub.py`, `runner_matrix.py`. Results in `runs_*/`.

## 2. Results so far

### 2.1 Test S — small repo, 4 chained tasks (done) — DESIGN E4
Sonnet 5.5 medium, 5 runs/arm. A = one session plain; B = rules + new session per task + PROGRESS.md handoff.
- Hidden tests 29/29 in all runs both arms. Judge /40: A 33.6, B 31.4 (−6.5%). Cost A $0.095, B $0.098.
- Reading: tiny contexts → reset saves nothing; rules text cost a little quality.

### 2.2 Test L — real repo (pallets/click ~29k lines), 6 chained tasks, 6-min pauses (done) — DESIGN E5
24 hidden tests + full click suite. Sonnet 5.5 medium unless noted. Mean cost per run:

| Arm | What | Hidden tests (per run) | Cost/run |
|---|---|---|---|
| A | one session, plain | 24·24·24 | $0.272 |
| B | rules + reset per task + handoff | 9·24·24 | $0.154 (−43%) |
| C | rules, one session | 24·5·24 | $0.280 |
| **D (B')** | reset + handoff only, no "fewer calls" text | 9·24·24 | **$0.166** |
| H | D + 1-hour cache | 24·24·24 | $0.184 (+11% vs D) |
| M | D + MAP.md | 24·24·24 | $0.177 |
| W | D + 40 extra tools | 24·24·24 | $0.181 |
| A7/A8 (Opus 5.5 medium, one session) | | 24·24 | $0.98 |
| D7/D8 (Opus 5.5 medium, reset+handoff) | | 24·24 | $0.61 (−38%) |

Readings:
- **Reset per task + handoff after a pause saves ~40%** on both Sonnet (−43%) and Opus (−38%).
- **1-hour cache does not pay** for continuous work (+11%); only for long pauses (>5 min) inside one session.
- MAP.md and 40 extra tools: no measurable effect on this repo (cost ±5%, all 24/24).
- **Correction (2026-11-09):** the hidden-test failures (B1 9/24, C2 5/24, D1 9/24) are all the same misreading
  of task 1 (Duration built as an instance instead of a class). It also happened in D1 (no rules text) and in
  routing arm E with Sonnet (2 of 3 runs, caught and fixed by escalation). Haiku never made it (0 of 9 runs).
  So it is a Sonnet misreading of an ambiguous spec, **not** caused by the rules text. Lesson: a check + escalation
  safety net is required; one model's blind spot is not another's.
- Blind judge for all arms: done 2026-11-09 — see §2.10.

### 2.10 Blind judge on all test-L runs (done, one batch, Opus 5.5 high, /60, arms hidden)

| Arm | Model.effort, setup | Judge /60 (runs) | Hidden tests | Cost/run |
|---|---|---|---|---|
| A-opus (A7/A8) | Opus medium, one session | **58.0** (58, 58) | 24·24 | $0.98 |
| L | Opus low, reset+handoff | 56.7 (55–59) | 24×3 | $0.287 |
| D-opus (D7/D8) | Opus medium, reset+handoff | 56.5 (55, 58) | 24·24 | $0.61 |
| **Y** | **Haiku high, reset+handoff** | **56.3** (53–58) | 24×3 | **$0.041** |
| **K** | **Haiku medium, reset+handoff** | **56.0** (55–57) | 24×3 | **$0.024** |
| Z | Sonnet high, reset+handoff | 56.0 (55–57) | 24×3 | $0.266 |
| A | Sonnet medium, one session | 55.7 (54–57) | 24×3 | $0.272 |
| E | tiers + escalation | 54.3 | 24×3 | $0.146 |
| H | Sonnet medium + 1 h cache | 54.3 | 24×3 | $0.184 |
| M | Sonnet medium + MAP.md | 54.3 | 24×3 | $0.177 |
| T | tiers Haiku/Sonnet | 53.7 | 24×3 | $0.072 |
| W | Sonnet medium + 40 tools | 53.7 | 24×3 | $0.181 |
| D | Sonnet medium, reset+handoff | 51.7 (49–54) | 9·24·24 | $0.166 |
| C | Sonnet medium, rules, one session | 51.7 | 24·5·24 | $0.280 |
| B | Sonnet medium, rules + reset | 51.3 | 9·24·24 | $0.154 |
| X | Haiku low | **44.0** (25, 52, 55) | 24·4·24 | $0.016 |
| 1-run evidence | haiku.xhigh 57, sonnet.xhigh 57, opus.high 55, opus.xhigh 55, sonnet.low 55 | | | $0.13–2.08 |

Readings:
- **Haiku 5.5 medium/high code was judged as good as Sonnet high and Sonnet one-session (~56/60) at 1/7–1/11 of the
  price.** Only Opus one-session was clearly higher (58) at 40× Haiku's price.
- **The weak cell is Sonnet medium with reset (D 51.7)**, not reset itself: Haiku and Opus with the same reset +
  handoff scored 56–56.5. Sonnet medium lost points on T1 (the ambiguous Duration spec) and T6 (bounds).
- **Low effort is unsafe** (Haiku low one run 25/60). xhigh: +1 point at 3–8× cost — not worth it.
- **The judge alone misses correctness:** sonnet.low scored 55/60 while failing 14 of 24 hidden tests. Quality
  gate = hidden/real tests first, judge second.

### 2.3 Test XL — 8 long meeting transcripts, decisions + changes (done)
Sonnet 5.5 medium, 3 runs/arm. All arms 48/48 decisions, 24/24 changes, 0 extras.

| Arm | Session renewal | Cost/run |
|---|---|---|
| N | never | $5.80 |
| R300 | new session at 300k | $2.82 |
| R150 | new session at 150k | $2.12 |
| RT | new session every task | **$1.05 (−82%)** |

### 2.4 Test XL2 — hard handoff + compaction (done, 3 runs/arm; scores re-computed with the fixed reasons checker)
Same 8 transcripts pasted in chat (not saved as files), reverts ("go back to meeting k"), a format rule given
mid-way (full numbers from M5), and a last task X10: reasons for each change (said in the transcripts).

| Arm | Decisions | Reverts | Changes | **Reasons** (3 runs) | Cost/run |
|---|---|---|---|---|---|
| N (never renew) | 48 ×3 | 11 ×3 | 24 ×3 | **24 · 24 · 24** | $6.86 |
| CMP (compact at 150k) | 48 ×3 | 11 ×3 | 24 ×3 | **24 · 24 · 24** | **$3.36 (−51%)** |
| R150 (new session at 150k) | 48 ×3 | 11 ×3 | 24 ×3 | 10 · 10 · 10 | $2.13 |
| RT (new session every task) | 48 ×3 | 11 ×3 | 24 ×3 | **0 · 0 · 0** | $1.16 |
| **RTS (new session every task + SAVE_RULE)** | 48 ×3 | 11 ×3 | 24 ×3 | **24 · 24 · 24** | **$0.71 (−90%)** ($0.37, $0.42, $1.35) |
| R150S (new session at 150k + SAVE_RULE) | 48 ×3 | 11 ×3 | 24 ×3 | **24 · 24 · 24** | $1.86 |

**Key finding — quality loss from reset:** reasons were only in the pasted transcripts. The handoff kept
decisions (what the task asked) but not reasons (asked only at the end), so after a reset they were gone:
RT 0/24, R150 10/24. Compaction (CMP) kept them (24/24) at about half the cost of N.
Design rules that follow:
1. **Raw inputs given in chat (transcripts, pasted docs) must be saved to files** before a reset, so a fresh
   session can re-read them. A handoff summary alone loses what nobody asked for yet.
2. Handoff = decisions + instructions + **reasons/context mentioned** + pointers to the raw files.
3. When raw inputs cannot be saved, compaction beats reset for quality.

**Fix confirmed (2026-11-10):** with SAVE_RULE in the system prompt the agent saved all 8 transcripts to sources/
in every run, and a new session every task got **24/24 reasons at $0.71 — full quality at −90% vs never renewing
and −79% vs compaction.** This is the recommended default for long work with pasted inputs.

### 2.5 Loops (done; no effect measurable)
- Loop 1 (simple traps) and Loop 2 (misleading EU number bug + two contradicting tests), Sonnet and Haiku,
  5 runs per arm, P = plain vs LP = loop rules. Every run solved it in 4–5 calls; no model looped; contradiction
  reported 10/10 (Sonnet), 9/10 (Haiku; one LP run missed it). Loop rules: **no evidence of saving**; keep only as
  a cheap safety rule (no cost seen), not as a measured win.

### 2.6 Subagents (done)
Bulk task over 8 transcripts (files on disk), Sonnet orchestrator.
- Free choice: orchestrator **never delegated** (grep was enough); all arms 100%; cost ~$0.08.
- Forced delegation (one helper per meeting): quality 100%; cost Sonnet helpers $0.46 (5.7×), Haiku helpers $0.12 (1.5×).
- Reading: **delegation does not save on bulk work the main agent can grep**; use it for isolation/parallel
  work or to keep a huge context out of the main chat, not for price.

### 2.7 Routing on test L (done; judge pending)

| Arm | Routing | Hidden tests | Cost/run | vs Sonnet D (~$0.166) |
|---|---|---|---|---|
| K | Haiku 5.5 medium everywhere | 24·24·24 | **$0.024** | −86% |
| T | tiers: Haiku easy, Sonnet medium tasks | 24·24·24 | $0.072 | −57% |
| E | tiers + re-run one level up when public tests fail | 24·24·24 | $0.146 | −12% (Sonnet failed task 1 in 2/3 runs → Opus fixed it) |
| L | Opus 5.5 low everywhere | 24·24·24 | $0.287 | +73% |

### 2.8 Effort on test L (done; max = 1 evidence run per model, sonnet.max not finished — killed by an outage, not re-run)

| Model.effort | Hidden tests | Cost/run |
|---|---|---|
| Haiku low (X) | 24·**4**·24 | $0.016 |
| Haiku medium (K) | 24·24·24 | $0.024 |
| Haiku high (Y) | 24·24·24 | $0.041 |
| Haiku xhigh | 24·24·24 | $0.119 (130–158 calls) |
| Sonnet low | **10 · 10** · 24 | $0.131 |
| Sonnet medium (D) | 9·24·24 | $0.166 |
| Sonnet high (Z) | 24·24·24 | $0.266 |
| Sonnet xhigh | 24·24·24 | $0.704 |
| Opus low (L) | 24·24·24 | $0.287 |
| Opus medium (D7/D8) | 24·24 | $0.61 |
| Opus high | 24·24·24 | $0.942 |
| Opus xhigh | 24 (run 1) | $2.08 |
| max (all 3 models) | haiku.max 24 (328 calls) $0.52 · **opus.max 24 (237 calls) $10.34** · sonnet.max running | — |

Readings: **low is risky** (Haiku low failed 1 of 3 runs, **Sonnet low failed 2 of 3**). **xhigh/max cost 3–8× with no gain**
on these tasks — by choice, keep them to one evidence run only. Docs agree: max = small gain, overthinking.

### 2.9 Matrix test — kinds of work × model × effort (done: 10 kinds + hard set of 8 kinds, Haiku xhigh/max, cascade, second judge)
`runner_matrix.py`, 3 runs per cell, judge Opus 5.5 high with strict rubrics. Score = judge /10, or exact checker.
Cost = mean per task (single-call tasks' costs vary with cache hits; treat as rough).

| Kind of work | Haiku med | Haiku high | Sonnet med | Sonnet high | Opus med | Opus high |
|---|---|---|---|---|---|---|
| Bug fix (hidden tests) | 100% $0.003 | 100% | 100% | 100% | 100% | 100% $0.05 |
| Fact-check vs policy (exact) | 10/10 $0.0002 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Constraint scheduling (exact) | 100% $0.0006 | 100% | 100% | 100% | 100% | 100% |
| Extraction from transcript (exact) | 100% $0.005 | 100% | 100% | 100% | 100% | 100% $0.26 |
| Data analysis memo (judge) | 8.3 $0.001 | 8.7 | 9.0 | 9.0 | 9.3 | 9.3 $0.03 |
| Writing, English reel (judge) | 8.3 $0.0006 | 8.7 | 8.0 (2/3 over word limit) | **9.0** $0.010 | 9.0 $0.020 | 9.0 |
| **Writing, Darija (judge)** | 5.7 ✗ | 5.3 ✗ (Arabic script 2/3) | 5.0 ✗ | 7.3 | **8.0** $0.018 | **9.0** $0.034 |
| **Hard business decision (judge)** | 5.3 ✗ | 7.0 | 6.7 | 7.7 | **8.3** $0.083 | 8.0 |
| Partner thinking (judge) | 7.7 $0.001 | 7.7 | **8.7** $0.015 | 7.7 | 7.7 $0.040 | 8.0 |
| Small code design (hidden 5/5 all + judge) | **7.7** $0.003 | **8.0** $0.005 | 6.7 | 7.3 | 7.3 $0.062 | 7.7 $0.086 |

Notes:
- Design test v1 was flawed (hidden test needed a kwarg name the spec never gave); fixed spec + stricter
  rubric, re-run = table above.
- Partner: Opus asked 8–10 questions (too many) → lower score than Sonnet medium.
- Decision trap: 9% monthly churn eats growth; right answer = fix onboarding (C) first. Haiku medium and
  one Sonnet medium run picked ads without handling churn/cash (judge 4).
- Easy kinds (bug, fact-check, scheduling, extraction) did not separate models — every model 100%. Harder
  variants would be needed to find where Haiku breaks on them.

#### Hard set (done, 8 kinds × 8 configs × 3 runs = 192)
Score = exact checker, or judge /10 (Opus 5.5 high). Cost = mean per task.

| Kind | Haiku med | Haiku high | Haiku xhigh | Haiku max | Sonnet med | Sonnet high | Opus med | Opus high |
|---|---|---|---|---|---|---|---|---|
| Bug, 3 root causes in 3 files (hidden 7) | 100% $0.0016 | 100% | 100% | 100% | 100% | 100% | 100% | 100% $0.050 |
| Fact-check, 12 tricky claims | 12/12 $0.0003 | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 | 12/12 |
| Scheduling, unique solution | 100% $0.0015 | 100% | 100% | 100% | 100% | 2/3 ✗ | 100% | 100% |
| Extraction ~36k tokens, reverts + reasons | 100% $0.0034 | 100% | 100% | 100% | 100% | 100% | 100% $0.27 | 100% |
| Darija: WhatsApp reply to angry client | 5.7 | 4.7 | 6.7 | 7.7 $0.006 | 3.7 ✗ (Arabic 2/3) | 8.0 $0.007 | **8.7** $0.015 | **9.0** $0.017 |
| Darija: explain "API" to a shop user | 5.7 | 6.3 | 6.3 | 7.3 | 5.7 | 6.7 | **8.3** $0.019 | 8.0 |
| Darija: Instagram caption | 6.3 | 6.0 | 7.0 | 7.0 | 4.3 ✗ (over limit 3/3) | 7.7 $0.009 | 7.7 $0.018 | **8.3** $0.020 |
| Project plan, 8-week launch with traps | **9.0** $0.002 | 9.0 | 9.0 | **0 ✗ empty 2/3** | 9.0 | 9.0 | 9.0 $0.076 | 9.0 |

Readings:
- The "hard" checkable kinds still did not break Haiku medium (bug in 3 files, 12 tricky claims, unique
  schedule, 36k-token extraction with reverts and reasons): 100% at 1/10–1/80 of Opus price.
- **Darija confirmed on 3 more prompts: Opus medium is the cheapest config that is reliably ≥ 8.** Sonnet high is
  close on two of three (8.0, 7.7) but weak on explaining (6.7). Sonnet medium is the worst on Darija (Arabic
  script, word limits). Haiku max helps (7–7.7) but stays below Opus.
- Project plan: every config 9/10 except Haiku max (empty answer 2/3 — max again ran out of output budget).
  The plan rubric may be too easy to separate models (all 9s).
- **Haiku max now failed with an empty answer in 5 of 6 long-reasoning runs** (decision 3/3, project plan 2/3).

#### Cascade simulation from the real outputs (`analyze_matrix.py`, `matrix_analysis.txt`)
Chain = try Haiku medium; accept if its cheap check passes (tests / exact checker / rule check); else Sonnet high; else Opus medium.

- On checkable kinds the cascade = top quality at Haiku price (bug, bug_hard, fact-check ×2, scheduling ×2,
  extraction ×2: quality 1.00 at $0.0002–0.005).
- **On judgment kinds the cascade does not work:** Haiku's answer passes the rule check (Latin letters, word
  count, keywords) even when its quality is low, so it never escalates — Darija 0.57–0.63, decision 0.53,
  partner 0.77, versus 0.83–0.90 for the right model. **A check only protects the quality it measures.**
- Design rule that follows: **route judgment kinds (Darija, decisions, partner, public writing) directly to the
  right model by kind**; use the cascade only where a real check exists (tests, exact answers).
  A judge-model gate would be the alternative, but it costs about as much as using the right model directly.

#### Haiku xhigh / max on the first 10 kinds (done, 3 runs each)

| Kind | Haiku medium | high | xhigh | max |
|---|---|---|---|---|
| Design (judge) | 7.7 $0.003 | 8.0 | 8.0 | 7.7 $0.035 |
| Bug / fact-check / scheduling / extraction | 100% | 100% | 100% | 100% (4–20× cost) |
| Writing English | 8.3 | 8.7 | 9.0 $0.0013 | 8.7 |
| Writing Darija | 5.7 | 5.3 (Arabic script 2/3) | 6.7 (Arabic 2/3) | **7.3** $0.019, no Arabic |
| Analysis | 8.3 | 8.7 | 9.0 | 9.3 $0.016 |
| Decision | 5.3 | 7.0 | 5.3 | **0 — empty answer 3/3** |
| Partner | 7.7 | 7.7 | 8.3 | **9.0** $0.013 |

Readings:
- **Max can fail hard:** on the business decision Haiku max spent the whole 64k output budget thinking and
  returned **no answer** in 3/3 runs ($0.032 each). Never use max without a big budget and a fallback.
- Haiku max lifted partner thinking to 9.0 (Sonnet medium 8.7 at $0.015, similar price) and Darija to 7.3
  (still below Opus medium 8.0 at about the same price $0.018) — so on these kinds max Haiku is not cheaper
  than the right bigger model and is less reliable.
- xhigh: small gains (+0.3–0.7) on writing/analysis/partner at 2–3× Haiku-medium price; still pennies.

#### Second judge (Sonnet 5.5 high) on all 240 judged matrix answers (done, `judge2.py`, `judge2.log`)
- Agreement: mean |difference| 0.57 points; **91% of answers within 1 point** of the Opus judge.
- Same best config on 6 of 10 kinds (Darija explain, Darija reply, decision, partner, project plan, English writing).
  Where they differ, the top configs are within 0.3 points (analysis, design, Darija ×2).
- **Possible self-preference on Darija:** the Opus judge gave Opus answers 1–2 points more than the Sonnet judge
  did (Darija reel: Opus high 9.0 vs 7.0; caption 8.3 vs 6.7). The order mostly holds (Opus ≥ Sonnet high >
  Haiku > Sonnet medium), but the size of Opus's lead on Darija is uncertain. Sonnet medium is last on Darija
  under both judges.
- Partner thinking: both judges rank Haiku max (9.0/8.7) and Sonnet medium (8.7/8.7) on top; Haiku max is
  unreliable elsewhere (empty answers), so Sonnet medium stays the pick.
- Next step for Darija: a **blind native-speaker rating** of a few Darija answers (the user is the real Darija judge).

#### Native-speaker blind rating of Darija (done 2026-11-09, `darija_blind_map.json`, widget `darija_rating.html`)
9 answers (run 1 of dar_reply, dar_explain, dar_caption × Haiku medium / Sonnet high / Opus medium), labels hidden.

| Config | User /10 (reply, explain, caption) | Opus judge | Sonnet judge |
|---|---|---|---|
| **Opus medium** | **10 · 10 · 10 = 10.0** | 8.3 | 7.7 |
| Sonnet high | 7 · 6 · 7 = 6.7 | 7.3 | 7.7 |
| Haiku medium | 5 · 4 · 5 = 4.7 | 6.0 | 6.7 |

Readings:
- **The real Darija judge separates the models much more than either AI judge:** Opus is perfect for the user,
  Sonnet high is clearly weaker (−3.3), Haiku medium is not usable (4.7).
- The worry that the Opus judge over-favoured Opus on Darija is **dismissed**: both AI judges actually
  *under*-rated Opus and *over*-rated Haiku and Sonnet. The Sonnet judge could not tell the difference at all.
- **Rule: Darija → Opus medium, no exceptions.** AI judges are not reliable graders of Darija quality; the user (or
  a native speaker) is the reference for Darija.

### 2.11 Step 2, test #1 — which model should the Chief run on (done 2026-11-10, `runner_chief.py`)
8-turn Darija chat (decision, pasted ~35k-token transcript, code fix, Darija reel, preference, task switch, site
plan, quick question); `delegate` tool to cheap/mid/top; Opus judge per turn (/80); 3 runs each.

| Chief config | Judge /80 (runs) | Routing /8 | Cost per chat (incl. helpers) |
|---|---|---|---|
| **Opus 5.5 medium** | **69.7** (68, 71, 70) | 7 | $0.63 |
| Opus 5.5 high | 67.3 (68, 67, 67) | 7 | $0.64 |
| Sonnet 5.5 high | 58.0 (64, 57, 53) | 6–7 | $0.55 |
| Sonnet 5.5 medium | 57.7 (56, 56, 61) | 4–6 | $0.36 |
| Haiku 5.5 high | 52.7 (52, 53, 53) | 4 | $0.024 |

Readings:
- **Chief = Opus medium.** Best and most stable quality; high adds cost and no quality.
- Sonnet as Chief is cheaper only a little (it delegated decision/Darija/plan to Opus anyway, so it pays for Opus
  plus itself) and **fell into the decision trap 3 of 6 runs** (3–5/10). Haiku as Chief: weak Darija and decisions.
- Every Chief **kept the pasted transcript itself** instead of delegating it to the cheap tier (context grew to
  ~60–70k for the rest of the chat). Rule to add: pasted bulk material → save to a file, hand the file to a cheap
  helper, keep only the result. (Then the context stays small.)
- The Chief's own context is the main cost (Opus chief $0.55–0.67 of $0.56–0.77): keeping its chat short
  (new session per task + handoff) is where the saving is, not a cheaper Chief model.

### 2.12 Step 2, test #2 — how many reviewers on the same work (done 2026-11-10, `runner_review.py`)
General test (any review: fact-check, code review, plan review). 16 planted errors in 3 artifacts (memo vs source 6,
code vs spec 4, plan vs facts 6). Independent reviews: Sonnet medium ×9, Haiku medium ×5, Opus medium ×5 per artifact;
Opus judge (given the planted list) counted caught errors and false alarms. Multi-reviewer arms = union of independent reviews.

| Arm | Errors caught /16 (worst) | False alarms | Cost |
|---|---|---|---|
| **ONE Opus medium** | **16.0** (16) | **0** | $0.058 |
| ONE Haiku medium | 15.4 (15) | 0.2 | **$0.002** |
| TWO Haiku medium | 15.7 (15) | 0.4 | $0.004 |
| ONE Sonnet medium | 14.4 (13) | 0.56 | $0.019 |
| TWO Sonnet medium | 15.1 (14) | 1.11 | $0.038 |
| THREE Sonnet medium | 15.5 (14) | 1.67 | $0.057 |
| GATED Sonnet medium (2nd only if 1st says "low confidence") | 14.4 | 0.56 | $0.019 — never fired: 0 of 27 reviews said low |

Readings:
- **One reviewer on the right model beats several on a weaker one.** Three Sonnet reviewers cost the same as one Opus
  ($0.057 vs $0.058), caught fewer errors (15.5 vs 16) and brought 1.67 false alarms vs 0.
- Each extra reviewer adds false alarms (Sonnet: 0.56 → 1.11 → 1.67), so duplicates also cost the user's time.
- **Self-reported confidence is useless as a gate:** no reviewer ever said "low", even when it missed errors.
- Haiku medium is a strong cheap reviewer here (15.4/16 at $0.002); Sonnet medium was the weakest single.
- Rule: **one reviewer per piece of work; pick the reviewer's model by the stakes** (cheap tier for routine checks,
  top tier for work that gets published or decided on). A second reviewer only when there is a real signal
  (a failed test, a disagreement with the author, a high-stakes release) — never by default, never "for safety".

### 2.13 Step 2 — bulk pasted material as a file (done 2026-11-10, `AB_ATTACH=1 runner_chief.py opus.medium`)
Same 8-turn Chief chat; the 35k-token transcript arrives as an attached file path instead of pasted text, and the
Chief hands it to a cheap helper (delegate `files` field) and keeps only the result.

| Opus medium Chief | Judge /80 | Routing /8 | Max context | Cost per chat |
|---|---|---|---|---|
| Transcript pasted in chat | 69.7 (68, 71, 70) | 7 | ~62k | $0.63 |
| **Transcript as file → cheap helper** | 66.7 (67, 67, 66) | **8** | **~12k** | **$0.27 (−57%)** |

The −3 points sit mostly on turns the file change does not touch (turn 1 decision 9.0 vs 7.7 with the same prompt;
code 8.7 vs 7.7) → run-to-run noise; the extract turn itself was equal (8.3 vs 8.0). Reading: **large inputs must
reach the Chief as files (host attachment or adapter), never as chat text** — the context stays ~5× smaller for the
rest of the chat. This needs a host feature or adapter: once text is pasted into the chat, it stays in every later call.

### 2.14 Step 2 — cheap tier past its price step (done, `runs_xl_haiku/`, Haiku 5.5 medium, 8 long transcripts, 2 runs)
Haiku 5.5 bills 5× for prompts over 100k tokens.

| Arm | Quality | Calls over 100k | Cost (with step) | Cost if there were no step |
|---|---|---|---|---|
| Never renew (max 425k) | 48/48 · 24/24 | 17 of 20 | $0.51 | $0.11 |
| New session at 150k | 48/48 · 24/24 | 14–15 of 25 | $0.30 | $0.08 |
| **New session every task (max 58k)** | 48/48 · 24/24 | 0 | **$0.05 (−90%)** | $0.05 |

Reading: past the step the cheap tier costs about **4.7×**; a cheap agent must hand off **before** its step
(Haiku: under 100k). The 150k rule is too late for Haiku. (Sonnet on the same work: never renew $5.80, every task $1.05.)

### 2.15 Step 2 — code graph (Graphify) on the real repo (done 2026-11-10, after fixing a harness bug)
Graphify 0.9.105 built a local graph of click (3,498 nodes, 6,759 edges, no model, ~1 min).

**Harness bug found 2026-11-10 (fixed):** the graph prompt showed an absolute path inside the test folder; some agents
followed it, found the shared fixture `big/click` and **edited the fixture itself** (first edit 14:48 UTC). Every
test-L run that copied the fixture after that started from a half-done, wrong base (Duration as an instance). Those
runs are invalid and moved to `runs_l_contaminated/` (G2, G4–G6, N4–N6, F1–F6). The fixture was restored with git
and is now read-only; runs copy it and make the copy writable; the graph command is a plain `graphify` on PATH.
All other fixtures were checked by timestamp: untouched. Earlier test-L runs (before 14:48) are valid.

**Retraction:** the "Haiku misreads task 1 ~40%" correction (written just before) came from the contaminated runs and
is withdrawn. Clean Haiku runs: task 1 correct in 20 of 20 (K1–3, N1–3, N7–12, G1, G3, F1–6).

Clean results (Haiku 5.5 medium, reset + handoff, same batch for F and N7–N12; fixture checked untouched after the run):

| Arm | Hidden tests | Judge /60 | Graph calls per run | Cost/run |
|---|---|---|---|---|
| F — graph + rule "query it first" (6 runs) | 24/24 × 6 | 55.3 (53–57) | 11–16 | $0.030 |
| N — no graph (9 runs: N1–3, N7–12) | 24/24 × 9 | 56.1 (53–57) | — | $0.025 |
| G — graph optional (G1, G3) | 24/24 × 2 | 56 (55, 57) | 0 (not used) | $0.025 |

Reading: on a 29k-line repo the graph **adds ~21% cost and no quality** (judge −0.8, within noise): the agent queries
it, then still reads and greps. A code graph is not worth it at this size; it may pay only on repos too big to grep
(not tested). Haiku task-1 result on clean runs: correct in 20 of 20.

### 2.16 Step 2 — re-plan checkpoint (every 25 calls without progress): not testable here
No run in any test went 25 calls without progress (longest task ~20 calls with steady progress). Kept as a free
guard; no evidence for or against.

### 2.17 Step 3 — remaining design items (2026-11-10)

**Huge outputs (OUT, `runner_ops.py`):** build log of 6,000 lines with one error at line 4,124; host cap 30k chars.

| Arm | Fixed | Max context | Cost Haiku / Sonnet medium |
|---|---|---|---|
| P plain | 6/6 | ~16–17k | $0.0026 / $0.048 |
| **R "filter big outputs (grep/tail)"** | 6/6 | **~2–3k** | **$0.0010 (−63%) / $0.012 (−75%)** |
→ the output rule **works**: same result, context 6× smaller. Without a host cap the gap is bigger.

**Polling (POLL):** a deploy that finishes after 75 s. Plain 5–6 calls, rule "wait inside one call" 4 calls; cost the
same (tiny). Agents mostly waited sensibly already → rule kept as cheap guard; saving small here.

**Loop trap (LOOP):** the file the test reads is regenerated from a template on every test run. No model fell for
it (4 calls, 12/12 fixed the template). Rule: no effect measurable — kept as a free guard.

**Planning rule (PL, test L, Haiku medium, 6 runs):** "short plan in PROGRESS.md before multi-file tasks": hidden 24/24 ×6,
judge 54.3 vs 55.4 without (9 runs), cost $0.026 vs $0.024 (+7%). → **no gain on clear tasks**; keep planning only for big,
unclear work (not testable here), never as a rule for every task.

**Tools (test L, Haiku medium, 3 runs each):** all 40 extra tool schemas loaded (WH) $0.033 (+36%), judge 57.0;
**deferred loading** (only a search tool, DF) $0.023 (−8% vs none, = no extra tools), judge 56.3; none (N, 9 runs) $0.024, 55.4.
→ every loaded schema rides every call; **deferred loading removes the cost** (the measured +36% is for ~7k tokens of
schemas on a cheap model; tool servers that wrap a CLI should be skills/deferred).

**Helpers inheriting CORE-lite (FORCE_H vs FORCE_H0, forced delegation, Haiku helpers):** helpers with the rules (short
summary, long result in the file) + summary cap: $0.126 per delegated run vs $0.165 with a plain helper prompt (−24%),
same quality 100%. Only 2 delegated runs per arm → weak evidence, consistent direction.

**Files across 5 sessions (Opus Chief, 3 runs each, judge /40):**

| Arm | Judge /40 | Cost (5 sessions) | Files at the end |
|---|---|---|---|
| 0 no rule | 30.0 (32, 28, 30) | $0.28 | the Chief made one project file by itself |
| A one PROGRESS.md handoff | 28.0 (29, 28, 27) | **$0.45** | PROGRESS 5–6k chars, rewritten every session |
| **B USER + PROJECT + DECISIONS + PROGRESS** | 29.0 (32, 29, 26) | **$0.25 (−45% vs A)** | small files, DECISIONS append-only |
- Quality equal across arms (session-5 summary lost points in every arm: the price was given as a "fact", not a
  "decision" — a test-design artifact, same for all). **Split files cost 45% less than one growing handoff** (A rewrites
  and re-reads a long PROGRESS every session). A strong model kept notes even without a rule (arm 0), but that is not
  guaranteed for other models/hosts; the rule makes it deterministic.

**Notifications in the Chief's chat (3 notices ~1.3k tokens per turn, 3 runs):** judge 69.7 (= base 69.7), cost $0.585 vs
$0.63 base → **no measurable effect** in a chat already ~60k (+2% tokens). They matter in short chats and over long
days (they accumulate); keep the rule (notifications go elsewhere), low priority.

**Heartbeat through the model (Opus medium, 11k fixed prompt, cold cache):** $0.061 per "nothing new" run →
every 30 min = **~$2.95/day per agent** for nothing; a skip gate (compare a hash/mtime first) = $0. → rule confirmed.

**Gemini 3.8 Flash** (free-tier key; Argon/Carbon not available on free tier: 429): first 4 answers fine (English
reel judge 8/8, Darija reel 7/7, no Arabic script); then Google returned 503 "high demand", and on the re-run 429 "quota exceeded" (free-tier daily limit). Stopped
at 4 of 36 answers → **Gemini not tested properly; needs a paid key.** **OpenAI:** no key → not tested.

**How the subscription counts usage (13.1) — clean test done 2026-11-10 18:29–19:08 UTC (`runner_usage.py`, nothing else
running, 39% → 42% of the week).** Each phase ran between two ticks of the weekly counter (exactly 1%).

| Phase (1% of the week each) | API-price dollars | Tokens |
|---|---|---|
| A: Opus 5.5, agent-like (50k cached prefix, short answers) | **$32.8** | 130M cache read ($26.1), 329k output ($6.6) |
| B: Sonnet 5.5, output-heavy (long writing, no cache) | **$14.7** | 1.47M output ($14.7) |

Readings:
- **The plan does not count like API prices.** Per API dollar, output-heavy work used **2.2×** more of the limit than
  cache-read-heavy work. If output counts at its API price, cache reads count at only ~0.3× theirs (model and token
  type are mixed in this test — one run each; the earlier by-model snapshot showed models weighted like their prices).
- **1% of this weekly limit ≈ $33 of agent-like work, ≈ $15 of output-heavy work.**
- Meaning for the design: on a subscription, long cached chats are cheaper than API math says, and **output (high
  effort, thinking, long writing, verbose helpers) is the expensive part** — supports "medium effort, no xhigh/max",
  short helper summaries, and filtering outputs. Session resets still pay (cache writes and the growth of every call).

**Visibility tool (rule 10):** `usage_report.py` built and run on the test logs: per-agent/model table + alerts
(long chat > 150k, cheap-tier price step, > 300 calls) — it flagged every long-session arm and Haiku's 100k step.

## 3. Routing table — current recommendation (top quality first, then lowest price)

| Kind of work | Default | Why | Route up when |
|---|---|---|---|
| Clear task with a check (bug fix, small feature with tests, extraction, fact-check, scheduling, format) | **Haiku medium**, with the real check + escalation as safety net | same quality as Opus here, 10–80× cheaper, also on the hard set (3-file bug, 12 tricky claims, unique schedule, 36k-token extraction); on the real repo (test L) Haiku code judged 56/60 = Sonnet high, Opus 58 | real check (tests / exact answer) fails → Sonnet high → Opus medium (cascade works only here) |
| Small code design, clear spec | **Haiku medium/high** | judge 7.7–8 = best; simple code | big/multi-file architecture → Opus medium |
| Data analysis memo | Sonnet medium (Haiku ok for quick internal) | 9.0 vs 8.3 | numbers drive a decision → Opus medium |
| Writing English (public) | **Sonnet high** | 9.0, keeps word limits | — |
| **Writing Darija** | **Opus medium, always** | **native-speaker blind rating: Opus 10/10 on 3 of 3, Sonnet high 6.7, Haiku 4.7**; AI judges under-rate the gap; Sonnet medium worst (Arabic script, limits) | — (rule checks and AI judges can't catch weak Darija: route directly) |
| **Hard decisions, project planning (Chief's planning)** | **Opus medium** | decision: only config never trapped (8.3; Sonnet judge 9.0); project-plan test: all configs 9/10 (rubric too easy) | — (route directly) |
| **The Chief itself (the agent the user talks to)** | **Opus medium** | Chief test 69.7/80 vs Sonnet 58, Haiku 53; Sonnet fell into the decision trap 3/6 | — |
| Partner thinking / brainstorm | **Sonnet medium** | 8.7 under both judges, best reliable and cheap | — (route directly) |
| Large pasted inputs | arrive as a **file** handed to a cheap helper, never chat text | Chief chat −57%, context 62k → 12k, quality within noise | — |
| Cheap-tier context | hand off **before 100k** (Haiku price step) | past 100k Haiku costs ~4.7×; every-task reset −90% | — |
| Long sessions | **new session per task + save pasted inputs to files (SAVE_RULE) + handoff with reasons**; compaction only when inputs can't be saved | XL2: 24/24 reasons at −90% (vs 0/24 without saving); L: −38…−43%; XL: −82% | — |
| Effort | medium default; high only where the table says; never low for real work; xhigh/max not used | low failed runs; xhigh/max 3–17× cost, no gain (Opus max $10.34/run); **Haiku max returned empty answers in 5/6 long-reasoning runs** | — |
| Cache | 5-min default; 1-hour only across long pauses in one session | 1-hour cost +11% in continuous work | — |
| Reviews / fact-checks / QA | **one reviewer**; cheap tier for routine, top tier for published/decided work | one Opus 16/16, 0 false alarms = cost of three Sonnet (15.5, 1.67 false alarms); self-reported confidence never fired | 2nd reviewer only on a real signal (failed test, disagreement, high-stakes release) |
| Big command outputs | **filter before reading** (grep/tail/quiet) | −63…−75% cost, context 6× smaller, same result | — |
| Tool schemas | only the tools the job needs; **deferred loading** for the rest | 40 loaded schemas +36% on a cheap model; deferred = 0 | — |
| Project memory | **USER / PROJECT / DECISIONS / PROGRESS** split | −45% vs one growing handoff over 5 sessions, same quality | — |
| Time-matters line (own runners, checkable work) | end the task with the 'Time matters here…' sentence + `[elapsed Ns]` on each request | −25…−33% cost, −21…−25% time, 24/24 hidden tests kept (§2.62) | not for judgment work (untested there) |
| Heartbeats | **skip gate** before the model | $0.061 per empty Opus run (~$3/day/agent at 30 min) vs $0 | — |
| Subagents | not for saving; only isolation/parallel/huge context. **Exception:** a read-everything find-job well over one context → parallel **cheap-tier** helpers (~70k tokens each), lead merges + spot-checks; not mid-tier | forced delegation 1.5–5.7× cost (greppable bulk, §2.6); 1.1M-token defect search: Opus + Haiku workers 17.7/22 at $3.40 vs Opus alone 17.3/22 at $8.73 (−61%); Sonnet workers $9.51 (n=1) (§2.55) | ~70k pieces + handoff at 90k: −34% cost (§2.62); second pass on another split when recall matters: 18.3 vs 16.7 of 22, +44% cost (§2.62) |

Key rule from the cascade analysis: **a check only protects the quality it measures.** Use the cheap-first cascade only
where a real check exists; route judgment kinds (Darija, decisions, partner, public writing) directly by kind.

Caveats: tasks are short and clear; two judges (Opus, Sonnet) agree within 1 point on 91% of answers but Opus may
favour Opus on Darija; 3 runs per cell. Even the hard set of checkable kinds did not break Haiku medium — its limit
on those kinds is still unknown (larger, multi-day work).

## 5. Open items (next)
1. ~~Blind judge on test L arms~~ — done (§2.10): Haiku medium/high code ≈ Sonnet high (~56/60); Sonnet medium + reset weakest (51.7).
2. ~~Finish XL2 group 2~~ — done (§2.4). Fix test (RTS/R150S with SAVE_RULE) running.
3. ~~Project-planning test~~ — done (hard set): all configs 9/10 except Haiku max; rubric too easy to separate models.
4. ~~Harder variants of the easy kinds~~ — done (hard set): Haiku medium still 100%. Limit still unknown.
4b. ~~Blind native-speaker rating of Darija~~ — done: Opus 10, Sonnet high 6.7, Haiku 4.7.
4c. ~~Finish effort sweep~~ and ~~XL2 fix~~ — done.
5. Write the final report + move the routing table into DESIGN.md §9/§12b.
6. Monthly refresh step: Artificial Analysis (artificialanalysis.ai) for candidates → small gauge test → update the table.

### 2.18 Kit test (kit/AGENTS.md + ROUTING + templates used as the prompt) — 2026-11-10

**v1** (3 runs each, Opus 5.5 medium main agent with a user-chosen name, transcript as file):
| Test | Kit v1 | Reference (test prompt) |
|---|---|---|
| Chief chat /80 | 58, 63, 65 = **62.0**, routing 6–7/8, $0.267 | attach arm 66.7, routing 8/8, $0.27 |
| Files, 5 sessions /40 | 31, 32, 30 = **31.0**, $0.415 | split files B 29.0, $0.25 |

Failures found in v1: the main agent did the code task itself instead of a cheap helper; sent a tiny "note my
preference" reply to a helper; passed a helper's extraction on without checking it (6/10 in 3/3 runs); no new-session
offer on a topic switch; PROGRESS.md grew to 1.9–3.5k (cost +66% vs split files). Run 1 decision 4/10 (recommended
the wrong option; run-to-run variance seen before).
**Fixes in v2:** check helper results before passing them on; checkable work → cheap helper, small replies itself;
one-line session offer on every topic switch; PROGRESS.md ~30 lines, handoff replaced not appended; read MAP.md only
when needed; create missing files. v1 runs in `runs_kit_v1/`.

**v2** (`runs_kit_v2/`): Chief chat 63, 66, 64 = **64.3/80**, routing 7, 8, 7 /8, $0.33 (ref 66.7, 8/8, $0.27) —
helper checks and topic-switch offers now happen; extraction 7/10 (was 6); remaining routing miss = "note my
preference" sent to a helper (in this harness the main agent has no file tool, so it delegates the USER.md write —
a harness limit). Within noise of the reference (Opus Chief runs ranged 66–72 before). Files 31, 30, 28 = **29.7/40**
(ref 29.0) but $0.40 (ref $0.25, +60%): the kit makes the agent write more (MAP.md, extra plan files, PROGRESS.md
1.3–1.8k) — output is the costly part.
**Fix v3:** PROGRESS.md max ~15 lines, rewritten not appended; files hold short lines; no extra files (no MAP.md for
one project, no answer copies) unless asked. 
- **v3** (`runs_kit_v3/`): files 28, 29, 28 = 28.3/40, $0.34 (+36%). PROGRESS.md still 1.4–1.6k.
- **v4** (section 4 rewritten: decisions/preferences/facts to their files at once, PROGRESS.md = task + next step
  ≤10 lines, handoff only what is not in other files, read start files in one call, no extra files):
  files 27, 30, 29 = **28.7/40, $0.297**.
- **Control BK** = full kit rules but section 4 swapped for the proven B memory rule + "read files first" start
  line: 30, 27, 29 = **28.7/40, $0.272**.
- Reading: all arms 28.3–29.7 = same quality (noise ±1.5). Cost vs the bare B prompt ($0.25): the rest of the
  kit's rules (sections 1–3, 5–8, ~1.3k tokens on every call) add ~+9%; kit v4's own memory section adds ~+9% more,
  within run-to-run spread (K 0.29–0.31, BK 0.25–0.30). Those rules are the ones that save −45…−90% elsewhere
  (sessions, routing, outputs), so on the whole flow the kit pays for itself. **Kit v4 accepted**; an adapter that
  injects the "read files first" start line should close the rest (BK has it).

- **Why not near 40/40 (question):** session 5 ("summary of all decisions") scored 4–6 in **every** arm,
  even with no files. Two causes: (1) test bug — the checklist wanted "price 900 MAD" as a decision with a reason,
  but the user gave it as a fact with no reason, and read "kol jem3a" only as Friday; fixed (4 decisions, price =
  settled fact, weekly or Friday both fine). (2) real rule gaps — agents logged "1500?" as an open price question
  and reopened it; one run (v5 K_2) never logged the first-message decisions (DECISIONS.md 119 chars) → 23/40;
  the session-offer line at the top broke "opinion in the first line".
- **v5 → v6 kit fixes:** session offer goes at the end; answer only what was asked, do not reopen settled things;
  log **every** decision with its reason at once, even several in the first message; a "what if we changed X?"
  question is not a decision.
- **Fixed checklist, `runs_files_v5/`:** B (bare memory rule) 30, 32, 30 = **30.7/40, $0.255**.
  **Kit v6 (6 runs):** 31, 34, 33, 32, 33, 32 = **32.5/40, $0.270** (+6% cost, +1.8 quality); session 5 now 6–8.
  Remaining point losses = judge strictness on extras/padding. **Kit v6 accepted.**


### 2.20 Jev (TypeSafe) on OpenRouter (done 2026-11-10, `runner_jev.py`, `analyze_jev.py`, `jev_gates.py`, `runs_jev/`, `jev_analysis.txt`)
**Part 1 — `typesafe/jev-router`** (Jev picks model + reasoning effort per request, and per turn in tool loops) on all 18
matrix kinds × 3 runs, same prompts, same checkers, same blind judge (Opus 5.5 high, Anthropic direct). Two arms:
**JR-any** (no restriction, Jev default policy = cost_tier medium) and **JR-claude** (plugin `jev-router` with
`models` = Haiku/Sonnet/Opus 5.5 + hard `excluded_models` for every other author and older Claude models; it held:
only Haiku 5.5 and Opus 5.5 were ever served). Reference = our routing table (§3) on the stored §2.9 results.
Router cost = OpenRouter `usage.cost` summed over every call of the task; reference cost = harness price table
(OpenRouter's Claude prices are the same list prices). q = judge/10 or exact checker.

| Kind | Ref (our route) q / $ | JR-any q / $ / served | JR-claude q / $ / served |
|---|---|---|---|
| bug | 1.00 / $0.0029 (haiku.medium) | 1.00 / $0.0265 / {'gpt-6.1-sol': 7, 'opus': 6} eff {'medium': 1, 'low': 6, 'high': 1} | 1.00 / $0.0325 / {'opus': 10} eff {'low': 8} |
| bug_hard | 1.00 / $0.0016 (haiku.medium) | 1.00 / $0.0154 / {'gpt-6.1-terra': 10, 'gpt-6.1-sol': 15} eff {'low': 9, 'medium': 16} | 1.00 / $0.0367 / {'opus': 11} eff {'medium': 6, 'low': 5} |
| factcheck | 1.00 / $0.0002 (haiku.medium) | 1.00 / $0.0002 / {'haiku': 2, 'gpt-6-luna': 1} eff {'medium': 3} | 1.00 / $0.0002 / {'haiku': 3} eff {'medium': 2} |
| factcheck_hard | 1.00 / $0.0003 (haiku.medium) | 1.00 / $0.0003 / {'deepseek-v4.1-flash-1017': 2, 'haiku': 1} eff {'high': 2, 'medium': 1} | 1.00 / $0.0003 / {'haiku': 3} eff {'medium': 3} |
| plan | 1.00 / $0.0006 (haiku.medium) | 1.00 / $0.0005 / {'haiku': 1, 'deepseek-v4.1-flash-1017': 2} eff {'medium': 1, 'high': 2} | 1.00 / $0.0005 / {'haiku': 3} eff {'medium': 3} |
| plan_hard | 1.00 / $0.0015 (haiku.medium) | 1.00 / $0.0146 / {'gemini-3.8-flash': 3} eff {'medium': 3} | 0.67 / $0.0019 / {'haiku': 3} eff {'medium': 3} |
| extract | 1.00 / $0.0051 (haiku.medium) | 1.00 / $0.0177 / {'gemini-3.8-flash': 3} eff {'medium': 3} | 1.00 / $0.0029 / {'haiku': 3} eff {'medium': 3} |
| extract_hard | 1.00 / $0.0034 (haiku.medium) | 1.00 / $0.0498 / {'gemini-3.8-flash': 3} eff {'medium': 3} | 1.00 / $0.0034 / {'haiku': 3} eff {'medium': 3} |
| design | 0.77 / $0.0030 (haiku.medium) | 0.70 / $0.0368 / {'opus': 7, 'gpt-6.1-sol': 7} eff {'low': 7, 'medium': 7} | 0.70 / $0.0488 / {'opus': 11} eff {'low': 7, 'medium': 4} |
| analysis | 0.90 / $0.0136 (sonnet.medium) | 0.90 / $0.0009 / {'haiku': 2, 'deepseek-v4.1-flash-1017': 1} eff {'medium': 2, 'high': 1} | 0.90 / $0.0010 / {'haiku': 3} eff {'medium': 3} |
| partner | 0.87 / $0.0153 (sonnet.medium) | 0.70 / $0.0085 / {'gemini-3.8-flash': 3} eff {'medium': 3} | 0.80 / $0.0010 / {'haiku': 3} eff {'medium': 3} |
| write_en | 0.90 / $0.0102 (sonnet.high) | 0.87 / $0.0004 / {'haiku': 2, 'deepseek-v4.1-flash-1017': 1} eff {'medium': 2, 'high': 1} | 0.87 / $0.0005 / {'haiku': 3} eff {'medium': 3} |
| write_dar | 0.80 / $0.0175 (opus.medium) | 0.63 / $0.0008 / {'haiku': 2, 'deepseek-v4.1-flash-1017': 1} eff {'medium': 2, 'high': 1} | 0.37 / $0.0008 / {'haiku': 3} eff {'medium': 3} |
| dar_reply | 0.87 / $0.0147 (opus.medium) | 0.63 / $0.0005 / {'haiku': 2, 'deepseek-v4.1-flash-1017': 1} eff {'high': 3} | 0.60 / $0.0006 / {'haiku': 3} eff {'high': 3} |
| dar_explain | 0.83 / $0.0191 (opus.medium) | 0.67 / $0.0002 / {'haiku': 2, 'gpt-6-luna': 1} eff {'low': 3} | 0.63 / $0.0004 / {'haiku': 3} eff {'low': 3} |
| dar_caption | 0.77 / $0.0176 (opus.medium) | 0.60 / $0.0049 / {'gemini-3.8-flash': 3} eff {'medium': 3} | 0.57 / $0.0006 / {'haiku': 3} eff {'medium': 3} |
| decision | 0.83 / $0.0828 (opus.medium) | 0.73 / $0.0109 / {'gemini-3.8-flash': 3} eff {'medium': 3} | 0.73 / $0.0028 / {'haiku': 3} eff {'medium': 3} |
| project_plan | 0.90 / $0.0759 (opus.medium) | 0.87 / $0.0021 / {'deepseek-v4.1-flash-1017': 3} eff {'high': 3} | 0.90 / $0.0021 / {'haiku': 3} eff {'medium': 3} |

| Subset | Reference (our route) | JR-any | JR-claude |
|---|---|---|---|
| Checkable kinds + design (9) | q 0.974, $0.0185 per pass | q 0.967, $0.162 (**8.7×**) | q 0.930, $0.127 (**6.9×**) |
| Judgment kinds (9: writing, Darija ×4, decision, partner, analysis, project plan) | q 0.852, $0.267 | q 0.733 (**−0.12**), $0.029 (0.11×) | q 0.707 (**−0.15**), $0.010 (0.04×) |
| Darija only (4) | q 0.817 | q 0.633 (−0.18) | q 0.542 (−0.28) |
| All 18 | q 0.913, $0.285 | q 0.850, $0.191 (0.67×) | q 0.819, $0.137 (0.48×) |

Readings:
- **The router inverts our table.** On checkable code work it over-buys (bug fixes → Opus 5.5 or GPT-6.1-sol, 7–20×
  Haiku-medium price, same 100%); on judgment work it under-buys (Darija, decision, partner → Haiku / Gemini 3.8 Flash
  / DeepSeek, quality −0.10…−0.43). Only `analysis`, `write_en`, `project_plan`, extraction and fact-check were
  equal-quality and as cheap or cheaper.
- Darija is worse than the numbers show: the AI judge under-rates the gap (native-speaker blind rating §2.9: Haiku 4.7/10 vs
  Opus 10/10), and JR-claude sent all 12 Darija runs to Haiku.
- JR-claude plan_hard 2/3 (Haiku medium, the same config that scored 3/3 in §2.9: run-to-run noise, not routing).
- Jev's task labels were sensible (`code:debugging`, `qa_knowledge`, `conversational_reply` …); the miss is the
  difficulty/benefit estimate from the prompt alone — the same failure the paired study reports.
- Latency: median 14.5 s per task (tool loops included); router overhead per call not separable here.
- **Verdict: fail** (quality first: −0.06 / −0.09 mean, up to −0.43 on Darija). Keep our fixed routing by kind.

**Part 2 — `~typesafe/jev-latest`** (served as `typesafe/jev-1.14-20261014`) on the Decisions API
(`POST /api/alpha/decisions`; it is not callable on chat/completions). Output tokens free; pay per input token.

*Tier classifier* — one `choice` question per matrix prompt (haiku/sonnet/opus = "cheapest tier that completes the
task reliably in one attempt"), 3 runs. "Needed tier" = cheapest model whose medium or high config reached the best
§2.9 mean −0.05; Darija set to Opus by the user's blind rating.

jrany: mean q 0.850 vs ref 0.913; total $/task-set 0.1910 vs ref 0.2852 (0.67x); kinds worse by >0.05: ['design 0.70<0.77', 'partner 0.70<0.87', 'write_dar 0.63<0.80', 'dar_reply 0.63<0.87', 'dar_explain 0.67<0.83', 'dar_caption 0.60<0.77', 'decision 0.73<0.83']; calls by model {'gpt-6.1-sol': 5, 'opus': 4, 'gpt-6.1-terra': 2, 'haiku': 14, 'gpt-6-luna': 2, 'deepseek-v4.1-flash-1017': 11, 'gemini-3.8-flash': 18}
jrclaude: mean q 0.819 vs ref 0.913; total $/task-set 0.1370 vs ref 0.2852 (0.48x); kinds worse by >0.05: ['plan_hard 0.67<1.00', 'design 0.70<0.77', 'partner 0.80<0.87', 'write_dar 0.37<0.80', 'dar_reply 0.60<0.87', 'dar_explain 0.63<0.83', 'dar_caption 0.57<0.77', 'decision 0.73<0.83']; calls by model {'opus': 9, 'haiku': 45}

- **33% = chance with 3 options.** Unlike the paper's "cheap 99.5%", Jev 1.14 mostly said *sonnet* (34/54), but
  it under-tiered every Darija and decision prompt (15 answers = quality risk) and over-tiered code/extraction
  (21 = waste; long extraction prompts → *opus*). Stable across runs (probabilities move ±0.03), so it is
  consistently wrong, not noisy. Not usable as a per-prompt tier router.

*Cheap gates* — 3 hand-labelled sets of 30 (15 yes / 15 no), `noul` question, vs Haiku 5.5 medium asked YES/NO:

| Kind | needed tier (2.9 data) | Jev choice (3 runs) | match |
|---|---|---|---|
| bug | haiku | sonnet, sonnet, sonnet | 0/3 |
| bug_hard | haiku | sonnet, sonnet, sonnet | 0/3 |
| factcheck | haiku | haiku, haiku, haiku | 3/3 |
| factcheck_hard | haiku | haiku, haiku, haiku | 3/3 |
| plan | haiku | haiku, haiku, haiku | 3/3 |
| plan_hard | haiku | sonnet, sonnet, sonnet | 0/3 |
| extract | haiku | opus, opus, opus | 0/3 |
| extract_hard | haiku | opus, opus, opus | 0/3 |
| design | haiku | haiku, haiku, haiku | 3/3 |
| analysis | sonnet | sonnet, sonnet, sonnet | 3/3 |
| partner | sonnet | sonnet, sonnet, sonnet | 3/3 |
| write_en | haiku | sonnet, sonnet, sonnet | 0/3 |
| write_dar | opus | sonnet, sonnet, sonnet | 0/3 |
| dar_reply | opus | sonnet, sonnet, sonnet | 0/3 |
| dar_explain | opus | sonnet, haiku, haiku | 0/3 |
| dar_caption | opus | sonnet, sonnet, sonnet | 0/3 |
| decision | opus | sonnet, sonnet, sonnet | 0/3 |
| project_plan | haiku | sonnet, sonnet, sonnet | 0/3 |
tier accuracy 18/54 = 33%; under-tier (quality risk) 15, over-tier (waste) 21; latency median 1.14s; cost/question $0.000212; choices {'haiku': 14, 'sonnet': 34, 'opus': 6}

- Both 100% on all three sets: **the sets are too easy to separate them** (Jev's closest call: the transcript-extraction
  case at p = 0.52 on "checkable"). Jev is ~2× cheaper per call than Haiku medium and similar latency here (0.7–1.6 s
  over the network, not the advertised ~20–100 ms). For gates the saving vs Haiku is fractions of a cent; the real
  saving of a heartbeat gate is skipping the big model (§2.17), which either can do.
- Matches the independent paired study **arXiv 2610.02267** (Jev and Laya at chance on zero-shot model routing, Jev
  "cheap" 99.5%; good on tool choice, injection and safety gates): routing fails here too; simple gates work.

Harness note: the router arms do not get the Claude Code system prefix that `llm.call` adds (OpenAI-format shim).

### 2.19 Memory backend: files + grep vs Cognee — done (2026-11-10)
Fixture `mem_fixture/` (gen.py): 936 notes, ~38k tokens, 6 months, 5 projects, Darija+English, changing facts,
20 questions (current value, reasons in other words, multi-hop, counts, 4 not-in-memory). One session per question,
Opus judge vs reference answers (`runner_mem.py`; reference fixed: Darija "m3tlin" = late).
| Arm | Score /20 (3 runs) | Cost / 20 questions |
|---|---|---|
| F: Haiku 5.5 medium + grep | 18, 18, 18 | $0.03 |
| F: Opus 5.5 medium + grep | 19, 19, 19 | $0.57 |
Misses: Darija question wording ("3lach w9efna l-pub" read as "how much"), one added unsupported fact. No made-up
answers on the 4 not-in-memory questions.
Cognee 1.6.7 (local mode: GLiNER2 + bge-small embeddings, no LLM): installed CPU-only (the default pulls CUDA
torch, several GB). First smoke test (2 notes) hung >20 min at "Loading local model gliner2.5-base-v1" at ~4% CPU
with open network sockets; cause found: the 774 MB GLiNER weights download had
been cut by the slow WiFi (.incomplete file) and Cognee waited silently. After a full download: 2 notes stored in
15 s, recall 0.2 s, right passage returned.
**Full build incident (21:59 UTC):** batches of 100 notes used >4.4 GB RAM; at 300/936 the kernel OOM-killed it, and
because it ran inside the hermes-serve cgroup the host agent's backend restarted (down ~10 s, back 22:00:05).
Re-run in its own systemd scope (MemoryMax=3G, no swap) with batches of 25. **Pitfall: run heavy local models in a
capped scope, never inside the agent's service.**
Build result: needed ~5.5 GB RAM and still grew until killed (memory not released between batches): 7 OOM kills
inside the cap, each re-run resumed where it stopped; total ~35 min of build for 936 notes (~38k tokens), $0
tokens. Recall: 0.2–3.8 s, returns a ready "answer from this context" prompt with ~10 passages (many noise logs).

Results (3 runs each; references widened after review: "m3tlin" = late or damaged both fine; "no Confluence seats,
Notion was chosen" counted correct; all 18 runs re-judged with the same reference):
| Arm | Haiku 5.5 medium /20 | cost/20 q | Opus 5.5 medium /20 | cost/20 q |
|---|---|---|---|---|
| F: files + grep | 18, 18, 18 = **18.0** | $0.029 | 19, 19, 19 = **19.0** | $0.57 |
| C: Cognee recall only | 17, 18, 18 = 17.7 | $0.021 | 20, 20, 20 = **20.0** | $0.76 (+33%) |
| FC: both | 19, 18, 17 = 18.0 | $0.023 | 20, 20, 20 = **20.0** | $0.64 (+12%) |
Reading: for Haiku, Cognee adds nothing (its misses are Darija reading, not finding). For Opus, +1/20: semantic
recall surfaced the TikTok "stop ads" note for the Darija "3lach w9efna l-pub" question that grep runs misread.
Costs: Cognee build ~35 min, ~5.5 GB RAM with 7 OOM restarts (local mode, $0 tokens); recall replies carry ~10
passages incl. noise, so agent tokens per answer go up for Opus. Fixture is small (~38k tokens), where grep is
enough; the gain may grow with much larger memory but the RAM cost grows too.
**Verdict:** not in the default kit. Optional memory backend for large memories on a machine with RAM to spare,
used by the top-tier agent, together with grep (FC), not instead of it.


### 2.21 Kit skills + adapters built (2026-11-10)
- `kit/skills/`: handoff, new-session, delegate, save-sources, new-agent, filter-output; `kit/SETUP.md` per host.
- Hermes plugin `adapters/hermes/frugal-bridge/`: 13/13 unit tests; loaded by Hermes's real plugin manager in an
  isolated HERMES_HOME (all 4 hooks registered, `pre_llm_call` returned the 170k notice, a 4,000-line terminal output
  became 1.2k chars with the error line kept, `/frugal` registered; the hermes shim checksum unchanged). Not installed
  on the user's live Hermes yet (needs the user's yes).
- Claude Code hook `adapters/claude-code/frugal_hook.py`: fake-transcript checks pass (150k once; Haiku 100k; missing
  transcript silent; start hint only when files exist); one real `claude -p` (Haiku, subscription, $0.04): context
  injected, agent read USER.md + PROGRESS.md and answered from them.
- Not yet measured: the adapters' effect on real weekly usage (phase 4 week test).


### 2.22 Proxy adapter (any host with a base URL) — 2026-11-10
`adapters/proxy/frugal_proxy.py` (stdlib only) + `adapters/proxy/test_proxy.py`.
- Unit/E2E with a fake upstream: **18/18 pass** (Anthropic Messages stream + JSON, OpenAI Chat stream, OpenAI
  Responses; key pass-through; warn once / hard / cheap threshold; notice only on a real user turn; loop guard incl.
  noisy `description` fields and same-error-different-call; deterministic output filter, file reads not cut;
  `.kits.json` start slots; CORE once; bad JSON + unknown route; report; no key in the log).
- Real host without adapter = Claude Code 2.1.287 through the proxy (`ANTHROPIC_BASE_URL`, subscription OAuth,
  Haiku, warn lowered to 50k for the test):
  - pass-through OK (HEAD/count_tokens/messages), cache intact (72,323 cache read on the notice call).
  - context watch: at ~72k the agent ended its reply with "new session with handoff (default) / compact / carry on?".
  - loop guard: user asked for 5 retries of a failing `cat`; after 2 identical results the notice fired and the agent
    stopped and asked the user instead of retrying 3 more times.
- Bugs found and fixed during the real runs: filter was cutting file reads (now shell-like tools only);
  loop signature broke on Claude Code's per-call `description` (noise keys dropped); HEAD unsupported (added);
  conversation id held account ids (now hashed).
- Codex 0.159.3 via custom provider (`/chatgpt` route, ChatGPT login): request reached the backend through the
  proxy and the notice was injected, but the account hit its Codex usage limit (429 until 2026-11-13) → Codex
  real run pending.
- Not covered: hosts that cannot change the base URL (chat apps); the proxy cannot start a new session itself.

### 2.23 Coexistence fixes built (2026-11-11)
- Adapters (Hermes plugin, Claude Code hook, proxy) share one `slots()` resolver: `.kits.json` slots (project folder
  + up to 3 parents), else PROGRESS.md / USER.md; read order now → user.
- Proxy race fixed: usage was recorded after the last chunk was sent, so a fast client's next request could miss the
  context notice (1 failure in ~5 runs of the Codex-style test). Now recorded before the final chunk: 0 failures in
  25 full runs.
- `kit/setup.py` install / check / uninstall: marked block in AGENTS.md (after the base block if present), pointer
  files `@AGENTS.md`, slots (none created when a base folder is registered), Claude hooks merged into
  `.claude/settings.json` by key, skills `frugal-*`, Hermes plugin copy (enable left to the user), size check (whole
  AGENTS.md vs 32 KiB), backups. `kit/test_setup.py` 12/12: fresh, re-run byte-identical, install→uninstall = original
  tree, user text byte-identical (3 line-ending shapes), existing pointer untouched, JSON merge keeps other hooks/keys
  and restores exactly, invalid JSON refused, base-first (no slot files, block after base, base untouched), edited
  slot files kept on uninstall, old version without registry, size check, Hermes copy.
- All adapter + kit tests: 49/49 (`pytest -q adapters kit`).
- AGENTS.md change: one paragraph "default names; if `.kits.json` exists use its slots" (no behaviour change for a
  Frugal-only setup; not re-run through the kit test).

### 2.24 "Set it up for me" — agent-driven install (2026-11-11)
- `INSTALL.md` (repo root): steps written for an AI agent — ask 4 things in one message, detect its own host, set
  tiers, run `setup.py install --hosts …`, fill USER.md (not when a base folder owns it), optional proxy, `check`,
  report enforced vs followed rules + undo. README starts with "AI agent: read INSTALL.md".
- Real test: a fresh project with the user's own `AGENTS.md`, Claude Code (Sonnet 5.5) given only "Here is a repo …
  Set up Frugal-Bridge for me … name Sara; English, short; Claude Haiku/Sonnet/Opus": 5 turns, $0.10, `check` OK,
  user text kept above the block, `CLAUDE.md` = `@AGENTS.md`, hooks + skills + USER.md filled. A cold new session
  (Haiku) answered "I'm Sara … in English, in short answers" → rules load in new sessions.
- Not run with a real Hermes agent installing itself (it would enable a plugin on a live gateway); the Hermes path
  is covered by `setup.py` tests with an isolated home.
- Public repo cleaned by `public/scrub.py` (run by `publish.sh`): drops the discussion appendix, the real-setup
  evidence (E1/E2), the process index, plan-usage notes, account/credit lines; "user" → "user".

### 2.25 One adapter for everything (2026-11-11)
- User: nothing may suggest Frugal-Bridge works only with a few named tools. `adapters/claude-code|hermes|proxy` →
  `adapter/` with three mechanisms named by what the tool allows: `hooks/`, `plugin/`, `proxy/`. Tool names appear only
  as examples inside docs.
- `setup.py --hosts auto` (default): detects agent tools (env vars, binaries, project folders) and installs the
  strongest mechanism each allows; prints "Enforcement on this machine" (hooks / plugin copied, enable = user's yes /
  proxy available for …). `--hosts none` = rules only. Tests 51/51 (+ detection, + rules-only CLI).
- README leads with "any AI agent, app, or provider" and a table by kind of place (agent folder, hooks/plugins, base
  URL, chat apps, own app); INSTALL.md no longer asks the agent which product it is — setup decides.
- Real test: Claude Code (Sonnet 5.5) from one sentence, answers in French: auto-installed hooks, copied the plugin to
  the (test) plugin home without enabling it, listed the proxy for Codex, check OK, $0.11, 5 turns.

### 2.26 External routing playbooks (2026-11-11)
Sources: "Model Routing Playbook" (Notion, @donimas, checked 2026-10-05) + repo donimas/ai-routing (23★, templates:
triage/quick/build/deep/verifier subagents, Stop-hook test gate); celiktech24-cell/smart-task-router (30★, MIT, skill +
5 agents: scout writes CONTEXT.md, Opus plans with contracts, Haiku/Sonnet build, check, escalate); murphmaxxing
"Omega" (Opus xhigh boss + Haiku workers, "Done when:" check per brief, autocompact 40%, reflect skill).
Most of it is already in the kit and measured (effort before model, one tier below top, cheap + real check + escalate,
handoff files, one reviewer, plan for multi-file). New claims tested on test L (click repo, 6 tasks, 24 hidden tests):

| Arm | Setup | Hidden tests (runs) | Cost/run |
|---|---|---|---|
| X (now 6 runs) | Haiku low | 24·4·24·24·24·24 | $0.017 |
| XE | Haiku low → re-run at Haiku medium when the task check fails ("low everywhere, re-run failures") | 24×5 (0 escalations) | $0.017 |
| XS | Haiku low + Stop gate (repo suite must pass before DONE) | 4·24·24·24·24 (gate fired 0×) | $0.017 |
| SS | Sonnet low + Stop gate | 10·10·10 (gate fired 0×) | $0.138 |
| SE | Sonnet low → re-run at Sonnet high when the task check fails | 9·9·24 (escalated 3 tasks/run) | $0.267 |
| K (ref) | Haiku medium | 24×3 | $0.024 |
| Z (ref) | Sonnet high | 24×3 | $0.266 |
| E (ref) | tiers, re-run one model up | 24×3 | $0.146 |

Readings:
- **Stop gate on the agent's own tests: no effect** — fired 0 times in 8 runs; every failure was a misread spec and the
  agent's own tests passed. Not added. A gate only helps with an independent check (CI / acceptance tests).
- **"Low + re-run failures at high effort": not reproduced.** Sonnet low→high cost the same as Sonnet high everywhere
  and still failed 2 of 3 runs (the same misread twice). Re-running one *model* up (arm E) fixed it. → Kit line added:
  escalate to a bigger model, and the check must come from the task.
- Haiku low: 1 failure in 6 runs → stays "risky"; Haiku medium stays the default for checkable work.
- Not tested, already covered: Opus xhigh boss (xhigh = 3–8× cost, no gain, §2.8), autocompact 40% (our 150k
  handoff/compact, §2.x), triage subagent per task (extra call; main-agent routing 7/8), scout CONTEXT.md (= MAP.md arm
  M, no gain). Not testable short-term: reflect skill (needs weeks of real use) — candidate.
- Auto routers in the playbook (LiteLLM, OpenRouter, Jev…): its own sources say they often lose to the best single
  model; agrees with our Jev test. Not added.

### 2.27 Install once, works everywhere (`setup.py --global`, 2026-11-11)
- User: after "set it up", it must work by itself — not per folder. New default: `install --global` writes the rules
  block into each found tool's own user-level instruction file (Claude Code `~/.claude/CLAUDE.md`, Codex
  `~/.codex/AGENTS.md`, Gemini CLI `~/.gemini/GEMINI.md`, OpenCode `~/.config/opencode/AGENTS.md`, Hermes
  `$HERMES_HOME/SOUL.md`), user-level hooks/skills, plugin copy (enable = user's yes). One user file
  `~/.frugal-bridge/USER.md`; the hook/plugin/proxy fall back to it when a project has none. Project files are created
  only when needed. Uninstall restores every user file; folder install still exists.
- Tests 53/53 (+ global install/idempotent/uninstall-restores, + adapter finds the global user file).
- Real test (isolated HOME): Claude Code Sonnet 5.5, one sentence → global install for Claude Code + Codex + Hermes,
  USER.md filled (Nora, French, short), plugin not enabled, project folder untouched, 7 turns $0.10. Then a **new
  session in another, empty folder** (Haiku): "Je m'appelle Nora, et je réponds en français, de façon courte." The
  real home was not touched.

### 2.28 Global install + knowledge base, any order (2026-11-11)
- Gap found before the first live install: `--global` made `~/.frugal-bridge/USER.md` even when a knowledge base was
  connected at user level → a second copy of the user's files (against the coexistence contract).
- Fix: setup finds a connected base from its block (`Path: <dir>` + `.kits.json` with `base-folder`) in the tools'
  user-level files. Base first → Frugal's block goes after the base block, points to the base slots, makes no
  USER.md. Frugal first → re-run switches to the base and tells the user to move the old USER.md content in. Hook /
  plugin / proxy fall back to the base slots from `global.json`. Check flags a recorded base that is gone.
- Tests 55/55 (+ base first, + Frugal first then base). Read-only check on this server: the base is detected.

### 2.29 Hook marker fix (2026-11-11)
- Bug (reported from a review): own hooks were recognised by the `.frugal-bridge/` path; with `FRUGAL_HOME` named
  differently every `install --global` re-run added the two hooks again (reproduced: 2 per event after 2 runs).
- Fix: every hook Frugal writes carries the tag `# frugal-bridge-hook`; old entries are recognised by the script name
  (`frugal_hook.py`), so upgrades replace them. One helper (`merge_hooks` / `drop_hooks`) is the rule for any tool's
  JSON hooks, project and global. Tests 59/59 (+ custom FRUGAL_HOME re-run byte-identical, + upgrade from old-style
  hooks, + uninstall leaves other hooks intact, + marker does not match foreign hooks). Repro now: 1 per event after 3 runs.

### 2.30 Fixes for bundling (2026-11-11)
- LICENSE: "Copyright (c) 2026 Frugal-Bridge contributors"; README clone line and the public DESIGN use
  "<this repository's URL>"; publish.sh replaces the repo URL and refuses to publish if the org name appears.
- `install --global` never creates a tool's identity file (Hermes `SOUL.md`, also in a profile home): it adds the
  block only to an existing one; otherwise reports "NEEDS USER", prints the block, still copies plugin + skills
  (not identity). Uninstall removes those copies.
- Base `Path:` parser: accepts `backtick`, "double" or 'single' quoted paths with spaces, else the rest of the line;
  old format unchanged.
- Tests 63/63 (+ SOUL not created / created later / profile home, + 6 path formats, + license/README check).

### 2.31 Finding the base without a tool rules file (2026-11-11)
- Gap (review): with Hermes (no SOUL.md) as the only tool, `install --global` saw no base block and made a second
  user file. Fix: base sources in order — `--base DIR` / `FRUGAL_BASE` / base recorded earlier, the `Path:` line in any
  tool rules file, the base pointer file `~/.config/skeleton-base/base`, the base's systemd user units
  (`--base <dir>`, systemd quoting). Each must have `.kits.json` with `base-folder`; a bad `--base` stops with no change.
- Tests 66/66 (+ Hermes-only home with base found from units, path with a space, re-run; + pointer file; + flag).
  Read-only check on this server: units → the real base found.

### 2.32 Uninstall leaves no empty leftovers (2026-11-11)
- Case (review): base connected first, Frugal `install --global`, base disconnected, Frugal `uninstall --global` left
  `{}` in settings.json, a newline-only AGENTS.md, empty skills/ and plugins/ folders.
- Fix: on first touch Frugal records each file's original content and the folders it creates (`global.json`).
  Uninstall: a file empty after removing our parts is removed, unless the user's own original was empty (then
  restored as it was); folders we made are removed only if empty; when another kit's block was there at install and
  is gone, the user's text is left without extra blank lines.
- Tests 68/68 (+ base-first → disconnect → uninstall = home byte-identical to before both kits, + user's own empty
  files and existing folders kept). Real E2E in an isolated HOME with the real Skeleton Base `brain.py` (init, connect,
  Frugal install, disconnect, Frugal uninstall): every file byte-identical to the start, no empty folder left.

### 2.33 Uninstall never loses the user's data (2026-11-11)
- User rule: anyone who removes Frugal-Bridge keeps all their data. Before: skills and plugin folders were deleted
  whole (a user's edit or added file inside them was lost); an edited rules block was only in the backup.
- Fix (project and global): setup records the sha of every file it writes; uninstall deletes a file only if it is
  unchanged since (or identical to the kit's copy) and removes folders only when empty — edited/added files stay and
  are listed. A rules block the user edited is saved to `kept/<file>.block.md` before removal. Never touched: user
  file, PROGRESS/PROJECT/DECISIONS/sources (edited ones), usage logs (`<tool home>/frugal-bridge/usage.jsonl`), hook
  state, backups. The report ends with "your data is kept: …".
- Tests 70/70 (+ global and project data-safety cases). Real E2E with Skeleton Base re-run: still byte-identical.

### 2.34 Test isolation (2026-11-11)
- On a machine with Frugal installed globally, `test_no_start_hint_without_files` read the real
  `~/.frugal-bridge/global.json` (69/70). Fix: `conftest.py` in `kit/` and `adapter/` gives every test its own HOME and
  FRUGAL_HOME and unsets tool home/agent variables. This machine (real global install present): 70/70; kit and adapter
  alone pass too; the real global.json is unchanged after the run.

### 2.35 Start files in every install order (2026-11-11)
- Bug: the Hermes plugin gave the first-turn start-file hint only when `<tool home>/frugal-bridge/config.json` had
  `base_dir`, which only a project install writes: after `install --global` it never fired. The hook and the proxy
  found a base only through `global.json` `base` (the proxy only with `project_dir` set), and a folder slot
  (base `user` = `wiki/me/`) was named as a folder, not as files.
- Fix: one shared resolver (identical block in `adapter/hooks`, `adapter/plugin`, `adapter/proxy`; a test keeps the
  copies equal): project `.kits.json` / files first, then the base found like `kit/setup.py find_base`
  (`FRUGAL_BASE`, `global.json` base, `Path:` lines, pointer file, systemd units; each must register `base-folder`),
  else `$FRUGAL_HOME/USER.md`; nothing found = no hint. Resolved on every first turn (no cache). Folder slots expand
  to their `.md` files (sorted, max 8, "+N more" note); paths with spaces are quoted.
- New `adapter/test_install_orders.py` (isolated HOME/HERMES_HOME/FRUGAL_HOME, clean env for subprocesses, real
  Skeleton Base `brain.py` and The Mothership `install.py`; plugin, hook and proxy must give the same hint): a base
  first then `--global`; b `--global` first (USER.md) then base init+connect, same loaded plugin switches; b' base
  connected with no Frugal re-run (kit not findable) still switches; c disconnect / uninstall -> USER.md again;
  d Mothership install -> base files; e project install in the base, outside it (and project removed -> base), no
  base; f no base -> USER.md, nothing -> no hint, broken global.json / stale pointer -> no crash; g every base
  order also with "My Base Folder"; discovery order equals setup.py's, source by source. 17/17; before the fix 16/17
  failed. Full suite 87/87.

### 2.36 Model tier per helper: `frugal-tiers` delegation backend (2026-11-11)
- Gap: "checkable work → cheap helper" was advice only in Hermes: every `delegate_task` child ran on the parent's
  model (one `delegation.model` for all was the only knob).
- Built `adapter/plugin/frugal-tiers/` (Hermes delegation provider, `delegation.backend: frugal-tiers`): per-task
  `tier` (cheap/mid/top) and `effort` (low/medium/high) on `delegate_task`; 3-line routing guidance in its
  description; tier → model of the parent's provider family from `tiers.json`, generated from `kit/ROUTING.md` (a test
  fails when they differ). Families: native Anthropic (`claude-haiku-5-5`), OpenAI/Codex, Gemini, and `vendor/model`
  ids on aggregators (OpenRouter-style `anthropic/claude-haiku-5.5`). No tier = default route; unknown family or a
  missing table entry = default route + label note; unknown tier/effort = that task refused. Per-tier overrides in
  `delegation.backends.frugal-tiers`. No network.
- `setup.py`: copies it beside the frugal-bridge plugin (global + project), prints the two turn-on commands + undo,
  records `delegation.backend` from before; uninstall removes only its files and, if the backend still names
  frugal-tiers, restores the recorded value via `hermes config set` (prints the command when the binary is absent);
  `check` shows `hermes tiers: on|off`. Rules + `frugal-delegate` skill: pass the tier's model on the subagent call
  (Claude: haiku/sonnet/opus; a `tier` field when offered; none = say the helper runs on your model). Matrix in
  `adapter/README.md` (delegation backend = enforced; model field = agent's choice; Codex/others = rules + proxy).
- Tests 124/124 (+37: every tier on anthropic / openai / openai-codex / gemini / openrouter / nous parents, inherit
  cases, overrides, errors, schema, ROUTING parse + sync, setup copy/check/uninstall byte-identical, backend restore
  with a fake `hermes`, and a real load through the installed Hermes `PluginManager` → `get_active_provider` →
  `schema_extension` in an isolated HERMES_HOME).
- Live (user's Hermes, previous `delegation.backend` = `default`): `hermes chat -q` from /tmp, one `delegate_task`
  with `tier: cheap` + `tier: mid` → children in state.db: `claude-haiku-5-5` ($0.0032) and `claude-sonnet-5-5`
  ($0.0493), result `route` labels `cheap: claude-haiku-5-5` / `mid: claude-sonnet-5-5`, both answers right (391,
  551). A call with no tier → child `claude-opus-5-5` (parent's model), answer right (403).


### 2.37 Every live harness: rules, enforcement, helper tiers (model + effort), usage (2026-11-11)
- Gap: `install --global` covered 5 tools (claude-code, codex, gemini, opencode, hermes); only Claude Code had
  hooks, only Hermes had per-helper tiers; detection counted a folder (e.g. `~/.gemini`, also made by Antigravity).
- Built `kit/hosts.py`: one row per live harness (24: Claude Code, Codex, Gemini CLI, Antigravity, Qwen, opencode,
  Hermes, OpenClaw, Grok Build, Copilot CLI, Crush, Goose, Amp, Aider, Kilo, Droid, Warp CLI, Cursor, Devin, Kiro,
  Cline, Continue, Zed, Junie) from the harness audit; 5 more documented only (Roo Code EOL, Claude app, Claude Duet,
  ChatGPT desktop = Codex row, Warp app rules).
  - Detection = binary on PATH or a config file only that tool writes; `--hosts` installs only installed ones.
  - Rules: the base's file when it has a base block (Frugal after it), else the tool's own / a dedicated rules-dir
    file; tools that load another installed tool's file get no copy (Kilo, Devin → Claude's; Droid, Cline → Warp's);
    `~/.config/AGENTS.md` never written (Crush + Amp); Codex `AGENTS.override.md` respected; caps checked (Codex 32
    KiB, Hermes / OpenClaw 20k chars, Droid 80k); SOUL.md / OpenClaw seed never created. Cursor has no rules file:
    its sessionStart hook brings `RULES.md`; Aider gets it through `read:`.
  - Config writers per format (JSON, JSONC with comments kept, TOML, YAML list, crushrc lines) with a ledger: text
    before + hash after; uninstall gives the bytes back when untouched, else removes only Frugal's keys/lines.
    Upgrade fix found in a rehearsal on a copy of the user's config: restoring the older install's snapshot of
    `~/.claude/settings.json` would have dropped the base's `permissions` added since; the ledger now starts from the
    current text (regression test).
  - Hooks: one script for every tool with command hooks (`--tool`, `--event`), answering in each tool's own field:
    output filter in Claude Code / Junie `updatedToolOutput`, Copilot `modifiedResult`, Crush `updated_output`,
    Gemini AfterTool deny+reason, Codex PostToolUse block+reason (partial); start files everywhere a start event
    can add context; context watch from transcripts or logged usage. JS plugins for opencode (V1+V2), Kilo, Amp.
    Run-once: the Claude entry stands down when the calling tool (Cursor marks its payload) has its own entry, and a
    per-event marker drops a second call (Devin / Grok / Continue run Claude's hooks).
  - Helper tiers from `tiers.json` unchanged (no new A/B): `frugal-cheap/mid/mid-writing/top` with the model of the
    tool's provider family and the effort in the tool's own field (Claude `effort`, Codex `model_reasoning_effort`,
    Cursor `model: id[effort=..]`, Droid / Kilo `reasoningEffort`, Junie `reasoningLevel`, Copilot `effortLevel`,
    Gemini thinkingLevel, opencode `#high`); Qwen grades, Kiro / Devin agents, Goose recipes, Grok built-ins (model
    only, no per-helper effort there); OpenClaw / Zed rules give the exact values; impossible: Amp, Crush, Aider,
    Cline, Warp, Continue, apps. mid-writing = mid at high (public English writing); never low, no xhigh/max (test).
  - Usage: Claude Stop (transcript, each message once), Codex PostModelRequest, Cursor preCompact, JS plugins →
    `$FRUGAL_HOME/usage.jsonl`; `python3 kit/setup.py report [days]` merges hooks + Hermes plugin + proxy logs.
- Tests 235/235 (+111): every row install → check → re-run byte-identical → uninstall byte-identical (24), rules
  loaded once (24), all tools at once byte-identical, shared files once, base present → one block after it in the
  base's file, caps, override, identity files, tier model + effort per tool, hooks per tool, user edits kept,
  report, hook IO per tool, run-once, usage, JS plugins under node. Rehearsal on a path-rewritten copy of the user's
  Claude / Codex / Gemini / Hermes config: install OK, re-run identical, uninstall leaves only the Frugal parts gone.

### 2.38 Re-run after another kit changed a settings file (2026-11-11)
- Bug (found by the Skeleton Base suite against 2.37, real `brain.py` connect → Frugal install → disconnect → Frugal
  re-run → Frugal uninstall): the re-run kept the ledger's "text from before" (which still held the base's hooks and
  folder entry) and stored a new "hash after"; uninstall saw an untouched file and wrote that old text back, so the
  disconnected base's hooks and `additionalDirectories` came back in `~/.claude/settings.json`.
- Fix: a re-run that finds the file changed since Frugal's last write marks the recorded text `orig_stale`; uninstall
  then removes only Frugal's own keys/hooks (and removes a file left empty unless the user's original was empty).
- Regression test `test_global_rerun_after_base_disconnect_never_brings_base_entries_back`. Tests 236/236.

### 2.39 Claude Code helper tiers use the exact model, not the alias (2026-11-11)
- Real run (The Mothership real matrix, Claude Code + Anthropic, isolated HOME): the `frugal-cheap` subagent with
  `model: haiku` ran `claude-haiku-4-5-20251001` (its transcript), while `tiers.json` cheap = Claude Haiku 5.5.
  Claude Code's family alias can lag the table.
- Fix: `~/.claude/agents/frugal-*.md` get the table's exact id in Anthropic form (`claude-haiku-5-5`,
  `claude-sonnet-5-5`, `claude-opus-5-5`); the rules paragraph says to prefer the subagent over the Agent tool's alias.
- Test `test_tier_values_claude` checks the ids against tiers.json. Tests 236/236.

### 2.40 Who am I: role and name from the role file, never from the user file (2026-11-12)
- Bug seen live: a coding CLI started outside the base answered with the twin's name, read from the user pages
  (CORE said the main agent's name is set in `USER.md`; with a base that is `wiki/me/`, where only the twin is named).
- CORE §1: own identity first, else the ONE base `agents/` file whose `engines:` lists this tool (its `name:`),
  else no personal name + ask once; never a name from `USER.md`. `USER.md` template has no agent name; `ROLE.md`
  template has an optional `Name`.
- Shared start-files block: `role_file(host, project_dir, identity_files)`; hooks pass their host, the Hermes plugin
  passes `hermes` + its `SOUL.md` (any own text = own identity = no role file), the proxy passes none.
- Tests: `adapter/test_roles.py` 5 new; suite 241 passed (tiers + output filter tests unchanged and green).

### 2.41 Codex usage logged on Stop (Codex CLI 0.159.x has no PostModelRequest) (2026-11-13)
- Bug: the kit installed Codex `PostModelRequest` only; Codex 0.159.3 has no such event, so no Codex line reached
  usage.jsonl. Codex 0.159.3 hook input (checked in the binary's strings): `session_id`, `transcript_path`, `cwd`,
  `hook_event_name`, `model`, `turn_id`, `stop_hook_active`, `last_assistant_message`.
- Rollout (JSONL) shape, checked on 50+ real 0.159.x files: `turn_context.payload.model` gives the model; one
  `token_usage_record` per model response (`response_id`, `usage` = that response; `thread_token_usage` = running
  total). Summed `usage.input_tokens` equals the last cumulative `total_token_usage` in 44 of 44 files with both.
- Change: `frugal_hook.py` Codex usage reads the rollout from `transcript_path` with a per-session offset (state
  `codex_model` + `offsets`); Stop and PostModelRequest share that offset, so a response is counted once. Without a
  rollout path, the event's own `token_usage` is logged. `kit/hosts.py` installs Codex `Stop` usage beside the others.
- Tests: `adapter/hooks/test_hook_codex.py` 7 new (made-up fixtures), `kit/test_hosts.py` 1 new. Suite 245 passed,
  12 skipped, with the tool env vars set and unset (was 237 + 12). Smoke run on one real rollout: 20 rows, sums match.
- Not done: `cache_write_input_tokens` is 0 in all samples and is not counted separately (Codex input includes it).

### 2.42 CORE identity rule and a release number (2026-11-13)
- Change: the CORE rule "a tool's built-in product identity is not a role or a name" (commit 6ba073c, real matrix:
  Codex said "I'm Codex") is in this release. `kit/setup.py` gets `RELEASE = "2.42"`: the release number the
  Mothership and `install --global` compare; `VERSION = "6"` stays the rules-block marker.
- Tests: `adapter/test_roles.py` 5 (from 6ba073c); `kit/test_setup.py` 1 new (RELEASE exists and matches the newest
  RESULTS section).
- Not done: no new A/B run for the CORE wording in this entry (checked in 6ba073c's real matrix only).

### 2.43 Absent tools get no Frugal-Bridge files; the block is removed from a tool that is gone (2026-11-13)
- Change: a tool that is not installed (no binary, no proof files) gets no Frugal block, skill, hook, agent or plugin
  on install or refresh. A rules block left by an earlier install is removed from that tool's rules file (only the
  Frugal block; another kit's block stays; the file is deleted only if empty; backed up first). A rules file shared
  with an installed host (Gemini CLI and Antigravity both read ~/.gemini/GEMINI.md) is kept.
  Cause: `install()` added every registry tool that was not installed to the set it wires ("kept current"), so its
  rules block was rewritten on each run.
- Tests: `kit/test_hosts.py` 4 new tests for the removal cases, plus a parametrized test over every tool with a
  rules file (absent after install: nothing under its root changes); the old "tool gone keeps block current" test
  is replaced, since it asserted the bug.
- Not done: hooks, skills and plugins that an earlier install put in an absent tool's folder are left in place
  (uninstall still removes them); no A/B run (no model output involved).

### 2.44 An absent tool is not listed, and its record goes; a base block is never removed with ours (2026-11-13)
- Change: a tool that is not installed has its record dropped from the global registry, so the install summary
  and `check` no longer list it. Removing the Frugal block from its rules file keeps any base-folder block nested
  inside ours verbatim (the base's own removal owns it), and drops the blank lines our block left in front of
  another kit's block. Before: a file holding ours with a base block inside was deleted with the base in it.
  `RELEASE = "2.44"`.
- Tests: `kit/test_hosts.py` 4 new (merged form kept verbatim; base below ours; base added below ours after
  install; absent tool not listed and record dropped).
- Not done: a Hermes backend recorded for an absent Hermes is not restored by uninstall (its record is dropped).

### 2.45 Skills go into each tool's own folder; the shared ~/.agents/skills only for a tool that reads nothing else (2026-11-13)
- Change: Codex's skills go to `$CODEX_HOME/skills` (its own folder, as its binary documents), not the shared
  `~/.agents/skills`. Each tool gets its skills once. A Frugal copy in `~/.agents/skills` is removed when no installed
  tool reads that folder (only our files: unchanged since written or the kit's own text; backed up first; the folder
  stays for Skeleton Base). A copy the user edited is kept. `RELEASE = "2.45"`.
- Tests: `kit/test_hosts.py` 5 new (codex own folder; shared copy removed when not needed; kept while an installed
  host reads it; user-edited copy kept; old identical copy removed with the empty folder left).
- Not done: the other tools whose skills are "shared" (Gemini, Qwen, opencode, ...) keep the shared folder: their own
  folders are not documented in this kit yet. Codex also reads the shared folder, so while a shared-reading tool is
  installed Codex sees the same skills there too.

### 2.46 The rules load once in a knowledge base that has both installs; one hook entry per event (2026-11-15)
- Found (general review 2026-11-15): a base with its own install and the user-level install held the same rules
  block twice, byte for byte (9,190 bytes: each tool's user-level rules file and the base's `AGENTS.md`), so every
  session and every helper started in the base loaded about 2,300 extra tokens. The Frugal hook was declared in
  both settings files for SessionStart and UserPromptSubmit.
- Hook, measured with the real script (`kit/test_rules_once.py`, two entries, same event payload): both commands
  start. With one shared `FRUGAL_HOME` the once-guard keeps the second silent (the case on the reviewed machine,
  where the variable is in the sessions' environment). When the base copy starts without `FRUGAL_HOME` and the
  user-level home is not `~/.frugal-bridge`, the two use different guard folders and the start hint is added twice.
- Change: while the user-level install serves the base (`global.json` `base` = that folder, rules written for at
  least one tool), the base's block is a pointer (437 bytes) and the whole text is in
  `<base>/.frugal-bridge/RULES.md`; the pointer tells a tool whose context has no CORE rules heading to read that
  file. The base's `.claude/settings.json` gets no Frugal entry when the user-level install has Claude Code's (a
  file that held only ours is removed, not left empty). `install --global` converts a base installed earlier (the
  Mothership's order), `uninstall --global` puts the whole text and the entries back, `uninstall <base>` restores
  every byte. Same block markers, so order checks and the Mothership's checks are unchanged. Every other folder is
  unchanged: a project install keeps the whole block (its files travel with the project); a folder without an
  install gets the rules from the user-level file as before. `check <base>` names the mode and a missing fallback
  file. Folder uninstall no longer rewrites a `.claude/settings.json` that holds nothing of ours. `RELEASE = "2.46"`.
- Tests: `kit/test_rules_once.py` 17 new: for claude-code, codex, gemini and opencode the text loaded at session
  start (user-level file + project file with the `@AGENTS.md` import) holds the rules exactly once in the base and
  in another folder, for both install orders; re-runs change no byte; uninstall in each order; other project, base
  without its own install and a base of another registry untouched; edited fallback kept; hook entries.
  Checked with the Mothership 1.2.17's own suite on a scratch copy with this release vendored: its uninstall safety
  net put `RULES.md` back as "your file" (19 failures) until the file's hash was listed in the base's `.kits.json`
  `template_hashes`, which that safety net reads; with it the same suite passes.
- Not done: no model A/B run (rule 8). The rules text is unchanged and a tool wired at user level loads the same
  bytes as before from its own file; what is new is the pointer sentence, read only by a tool with no user-level
  copy, and whether such a tool follows it was not measured with a model. The role block of the knowledge base is
  also in both files: that block is the base's, not changed here. A second Claude config dir that is not wired
  has no Frugal hooks in the base any more (it had none in other folders).

### 2.47 Test XL3 — what compaction loses and what protects it (DONE 2026-11-15, 7 arms × 3 runs; setup below, results after it)
Why: user asked when compaction is right, with quality kept and tokens low. Research (2026 papers, abstracts only):
summaries keep ~17% of user side rules; ≤16% of recurring details; lost state is paid back in extra retrieval calls.
XL2 arm CMP already used a focused summary request, so plain compaction and side rules were never tested.
- Runner: `runner_xl3.py` (XL2 tasks X1–X10 + six standing rules K1–K6 stated once in X1–X6 + cleanup task X11
  that tempts deleting a protected file). Scorer checked offline: perfect answer 6/6 rules, bad answer 0/6.
- Arms ×3: N (never), CG (generic compaction at a boundary past 150k), CF (focused = XL2 CMP), CK (generic +
  RULES.md rule + "read RULES.md and PROGRESS.md after compaction"), CM (focused, fires at 150k even mid-task),
  RTS (new session per task + SAVE_RULE = current default), RTSK (RTS + RULES.md rule).
- Reads: rules kept /6, decisions, changes, reasons, cost/run, compaction count. Model: harness default
  (Sonnet 5.5 medium, as XL2), `AB_PAUSE=360`.
- Run: `HERMES_HOME=<base>/engines/hermes <hermes venv python> runner_xl3.py N_1,CG_1,CF_1,CK_1,CM_1,RTS_1,RTSK_1` (then _2, _3).
- Offline after the runs (no model calls), from `calls.json`: break-even turns for a compaction (candidate
  "enough work left") and cost of the first turn after a cache-dead pause vs compacting before it.
- Candidate rule changes waiting on this test: pre-compaction checklist + focus; "not mid-task"; "enough work
  left"; compact or hand off before a long pause.
- Login fixed by the user; `llm.py` path follows `HERMES_HOME`. Each run has its own tag at the start of the system
  prompt (`[session ARM-RUN]`): runs launched together otherwise read each other's prompt cache and look cheaper.
  Run 1 started all arms at once (every arm wrote its own cache); runs 2–3 were restarted with the tag.

**Results (Sonnet 5.5 medium, 6-min pauses, 3 runs each; logs `runs_xl3.log`, `runs_xl3_2.log`, `runs_xl3_3.log`, data `runs_xl3/`):**
| Arm | Rules kept /6 | Decisions /48 | Changes /24 | Reasons /24 | Cost/run |
|---|---|---|---|---|---|
| N never renew | 6 · 6 · 6 | 48 ×3 | 24 ×3 | 24 ×3 | $8.30 |
| CG generic compaction | 6 · 5 · 6 | 48 ×3 | 24 · 21 · 24 | **10 · 10 · 10** | $3.78 (−54%) |
| CF focused compaction | 6 · 6 · 6 | 48 ×3 | 24 ×3 | 24 ×3 | $3.81 (−54%) |
| CK generic + RULES.md | 6 · 6 · 6 | 28 · 48 · 48 | 24 ×3 | **10 · 10 · 10** | $3.92 |
| CM focused, fires mid-task | 6 · 6 · 6 | 48 ×3 | 24 ×3 | 24 ×3 | $3.15 (−62%) |
| RTS new session per task + SAVE_RULE | 6 · 6 · **4** | 48 ×3 | 24 ×3 | 24 ×3 | $1.43 (−83%) |
| RTSK RTS + RULES.md | **4 · 5 · 5** | 48 ×3 | 24 ×3 | 24 ×3 | $1.41 |
Rules broken: CG run 2 K2 (NDA name); RTS run 3 K3 (protected file removed) + K5 (last line); RTSK run 1 K3 (file
moved) + K5, run 2 K6 (tag), run 3 K5.

Readings:
1. **Say what to keep when compacting.** A generic "summarize" lost 14 of 24 reasons (context nobody had asked for
   yet) in 3 of 3 runs; the focused request (decisions, instructions, reasons, open points) lost nothing, same cost.
2. **The user's standing rules survived compaction** (53 of 54 rule checks over the 9 compaction runs; the one loss
   was generic). The 17% retention from the paper did not show here.
3. **Compaction in the middle of a task did no harm here** (CM 3/3 perfect) and was the cheapest compaction arm
   (it fires earlier, so the context stays smaller). "Never mid-task" is not supported by this test. Limit: the
   task is extraction, not debugging with half-made edits.
4. **RULES.md did not help**: with compaction it changed nothing for rules and did not save the reasons; with a new
   session per task it was worse (4 of 18 rule checks failed). Cause seen in the files: the agent wrote only 4 of
   the 6 rules into RULES.md (K3 and K5 missing; K5 "Source: meetings only" was read as a note about sources).
5. **New finding on the current default:** a new session per task broke a standing rule in 1 of 3 runs (RTS) — the
   handoff carried the rules loosely. Never-renew and focused compaction broke none. Cost is still far lower
   (−83%), so the default stays, but the handoff needs a tested fix for standing rules (next test).
6. Also seen: with SAVE_RULE the agent saved excerpts ("decision lines only, too long to copy"), not the verbatim
   transcript. Reasons still 24/24 here because the excerpts kept them.
7. **Break-even (from `per_task` costs, cache dead between tasks):** one compaction at ~156k costs $0.35–0.42;
   the next task then costs $0.15 instead of $0.55 (N), so it pays back within one task and N reaches $1.1 per
   task at 420k vs $0.31. Arithmetic, not measured: compacting while the cache is still warm (before the pause)
   would cost about $0.05 instead of $0.41.
Rule candidates after this test: (a) compaction always names what to keep — supported; (b) "not mid-task" — not
supported, drop; (c) RULES.md / read-back after compaction — not supported, drop; (d) "enough work left" — the bar
is low: one more task after a pause pays it back; (e) compact or hand off before a long pause, not after —
arithmetic only; (f) NEW: standing rules must cross a new-session handoff word for word — needs a fix and a test.
8. **Cache arithmetic for a compaction (model, not measured; units of the input price p; Opus/Sonnet 5.5: cache
   read 0.05p, 5-min write 1.25p, 1-h write 2p, output 5p; C = context, S ≈ 10k after, summary ≈ 4k output):**
   compaction is not "paid double": only the small summary is re-written (S × 1.25p). The big item is the
   compaction call reading C: 0.05p per token if the cache is warm, 1.25p if it is dead.
   Warm: cost ≈ 0.05C + 20k + 12.5k; saving per later call ≈ 0.05(C − S) → pays back in ~6 calls at 150k,
   ~4.5 at 200k, ~3 at 400k. Dead cache: compaction costs ≈ 1.25C (measured: $0.41 at 156k on Sonnet = 1.25 × 156k
   × $2/M + output), the same as one plain continuing call; a new session from the handoff files costs nothing
   for the old context. Before a pause longer than the cache life: compacting warm then returning costs
   ≈ 0.05C + 32.5k instead of 1.25C on return (at 200k: 42.5k vs 250k units).

### 2.48 Fable 5.2 vs Opus 5.5 — where does the new model go (2026-11-15, running)
Harness: price added to `runner.PRICES` ($8 / $40, cache read $0.20, 5-min write $10 per 1M); `R.model_id()` maps
`fable` → `claude-fable-5-2`; `.venv` with pytest recreated (lost in the move). Judge = Opus 5.5 high (may favour Opus).

Chief test (`runner_chief.py fable.medium,fable.low,opus.medium`, 3 runs, `runs_chief/`, log `runs_chief_fable.log`):
| Chief config | Judge /80 (runs) | Routing /8 | Cost per chat |
|---|---|---|---|
| Fable 5.2 medium | 68.7 (68, 68, 70) | 4 | $1.07 |
| Fable 5.2 low | 65.7 (68, 61, 68) | 4 | $1.00 |
| Opus 5.5 medium | 65.7 (65, 69, 63) | 7 | $0.57 |
Readings: Fable medium +3 points at 1.9× the cost; Opus scored 69.7 on 2026-11-10 with the same test, so 3 points
is inside run-to-run noise. Fable delegated only 4 of 8 turns as the routing rules ask (did the work itself).
Fable low saves almost nothing ($1.00 vs $1.07). No reason here to move the Chief off Opus medium.

Matrix, first two kinds (`runs_matrix/`, logs `runs_matrix_fable.log`, `runs_matrix_fable2.log` for the rest):
decision: fable.medium 5, 9, 5 ($0.18) · fable.low 9, 9, 9 ($0.19) · opus.medium 8, 9, 9 ($0.08).
partner: fable.medium 8, 8, 9 ($0.06) · fable.low 9, 8, 8 ($0.06) · opus.medium 7, 8, 8 ($0.04).
Rest of the matrix (done, 3 runs each; judge /10 per run, cost per answer):
| Kind | Fable medium | Fable low | Opus medium |
|---|---|---|---|
| analysis | 9, 9, 9 ($0.069) | 10, 9, 10 ($0.062) | 10, 9, 9 ($0.030) |
| design (code) | 7, 8, 7 ($0.177) | 8, 8, 7 ($0.162) | 7, 7, 8 ($0.066) |
| project_plan | 9, 9, 10 ($0.129) | 9, 10, 9 ($0.121) | 9, 9, 9 ($0.083) |
| bug_hard (hidden tests) | 7/7 ×3 ($0.108) | 7/7 ×3 ($0.086) | 7/7 ×3 ($0.038) |
| write_en | 9, 8, 9 ($0.044) | 8, 9, 9 ($0.012) | 9, 9, 9 ($0.020) |
| write_dar | 8, 8, 8 ($0.056) | 8, 8, 9 ($0.039) | 9, 8, 8 ($0.018) |
| dar_reply | 8, 8, 9 ($0.028) | 8, 8, 8 ($0.010) | 8, 9, 9 ($0.016) |
| dar_explain | 8, 8, 8 ($0.038) | 8, 7, 8 ($0.050) | 9, 8, 8 ($0.022) |
| dar_caption | 8, 8, 9 ($0.038) | 8, 3, 9 ($0.014; one run broke the rule check) | 9, 8, 8 ($0.019) |
Reading: on every kind Fable 5.2 is within 1 judge point of Opus 5.5 medium, at 1.5–3× the cost; on the decision
trap Fable medium fell in 2 of 3 runs (5/10), Opus 0 of 3. No kind in this set where Fable earns a place.
Open: Darija needs the user's blind rating (AI judges under-rate Darija gaps); tasks here are short, so long
multi-day work, where Fable is sold as stronger, is untested.

### 2.49 Second round on XL3: handoff fixes for standing rules + cache timing (2026-11-15, INTERRUPTED at X11: login expired)
Arms ×3 in `runner_xl3.py`: RTH (RTS + "Standing rules (user's words)" section in PROGRESS.md), RTM (RTS + the
harness writes the user's earlier messages, transcripts cut, to USER_MESSAGES.md), CW (focused compaction before
the pause, cache warm), R150S (new session from the handoff files at 150k, cache dead). Logs `runs_xl4_*.log`.
All 12 runs died with 401 "OAuth access token has expired" during X11 (after X10), so no `result.json`.
Partial scores from the work folders (`salvage_xl4.py`; K3 needs X11 and K6 needs the final messages: not scorable):
| Arm | K1, K2, K4, K5 kept (of 12 checks) | Decisions / changes / reasons | Task cost X1–X10 |
|---|---|---|---|
| RTH | 10 (run 1 lost K2, run 2 lost K5) | 48 / 24 / 24 ×3 | $1.54 |
| RTM | 12 | 48 / 24 / 24 ×2, 48 / 23 / 23 once | $1.67 |
| CW | 12 | 48 / 24 / 24 ×3 | $3.11 (compaction calls not in this sum) |
| R150S | 12 | 48 / 24 / 24 ×3 | $3.17 (no compaction calls) |
Same four checks in the first round: RTS 11 of 12, RTSK 10 of 12. For comparison CF: tasks X1–X10 $2.72 + two
compactions $0.80 = $3.52.
Readings so far (partial, not final): the model-written "Standing rules" section (RTH) is not a fix; the
mechanical carry-over (RTM) lost none of the four scorable rules, but the rule that broke most (K3, protected
file) is not tested yet. R150S vs CF: about −10% (the compaction calls saved, some re-reading added).
CW's compaction cost was not captured (died before `result.json`).
To finish after a re-login: `AB_LAST=1 <python> runner_xl3.py RTH_1,RTH_2,RTH_3,RTM_1,RTM_2,RTM_3` (X11 only, valid
because these arms start a new session at every task), then re-run `CW_1,CW_2,CW_3` for the measured cost.
Harness: `llm.py` now drops its client and waits (2 min steps, ~26 min) on an expired login instead of dying.

### 2.50 Discovery dossier: Fable 5.2 vs Opus 5.5 (2026-11-18, ONE run each = single-run note, inside noise)
Task: pilot-shopping L0-D Discovery pack (dossier, legal matrix, user-summary in Darija) from the same inputs
(`plans/research/lifecycle-discovery-2026-11-18/user-words.md` + pilot research). Blind judge Sonnet 5.5, 7 criteria
× 10: `plans/research/lifecycle-discovery-2026-11-18/ab/judge.md` (run-x = Fable, run-y = Opus; judge not told).
| | Fable 5.2 (x) | Opus 5.5 (y) |
|---|---|---|
| check_discovery L0D | ALLOW | ALLOW |
| quotes verbatim in saved excerpt | 50/50 | 46/46 |
| 10 claims spot-checked, fully supported | 10/10 | 8/10 (one flat claim against its own UNKNOWN row, one weak link) |
| judge total /70 | 59 | 58 |
Readings: near tie. Fable stronger on rigor (numbers that re-derive, honest UNKNOWN use, deepest evidence table);
Opus stronger on the user page (MAD only, user words saved as SRC, fewer asks) and on ADR mapping.
Use now (no rule change, one run): the pilot dossier = Fable's dossier + Opus's user-summary way (user words as
SRC-001..004, MAD only, no jargon, at most two asks). Dossier writer for later projects: either model; the user
rates both Darija summaries blind (O3) before any Darija rule. A rule change needs 3+ runs (AGENTS.md §8).
User rating O3 (2026-11-18 ~23:30 UTC): after reading both user pages (blind; he asked for the names before answering),
he chose Opus 5.5's page: "khdam bhada". User-facing Darija pages: Opus 5.5 (user's choice; matches the top-tier rule for Darija).

### 2.51 New-session check decides by situation; the hook reports an idle chat (2026-11-30)
User: "know exactly when to say compact, when new session, not only because a number was reached".
- Skill `frugal-new-session`: five ordered questions (task done or topic changed → new session; same task but idle
  past the cache life and past ~100k → new session from the handoff; user leaving and past ~100k → compact while
  warm; no pause: under 150k nothing, 150k–300k compact only with about 10+ calls left, past 300k compact; signs
  of forgetting at any size → say what was lost). One option, with its reason. Compaction always names what to keep.
- Hook (`context_notice` + `idle_notice`): on a prompt, when the transcript's last assistant message is older
  than the cache life (Claude Code main chat 1 h, other hosts 5 min, `FRUGAL_CACHE_LIFE_S` overrides) and the chat
  is past 100k, the agent is told the cache is gone and to offer a new session from the handoff. 3 new hook tests.
- Evidence level: focused compaction and new-session savings are tested (2.47); the cache timing is arithmetic
  plus one measured figure (2.47 point 8); "signs of forgetting" and "about 10 calls" are judgment, not tested.
- 2.49 finished for the new-session arms (2026-12-01, `AB_LAST=1`, X11 only, log `runs_xl4_last.log`; K6 judged on
  X11 only): rules kept /6 — **RTM 6 · 6 · 6** (harness writes the user's earlier messages, transcripts cut, to a
  file the new session reads), RTH 4 · 5 · 6 (model-written "Standing rules" section: not a fix; lost K2+K3, K5).
  First round for comparison: RTS 6 · 6 · 4, RTSK 4 · 5 · 5. Reading: carrying the user's own words mechanically
  kept every rule in 3 of 3 runs (the protected file too); anything the model has to re-write loses some.
  Candidate for the kit: a prompt hook that appends the user's messages (big pastes cut) to a file named in the
  handoff. Not built; 3 runs, one fixture.
- CW ×3 finished 2026-12-01 (log `runs_xl4_cw.log`, `runs_xl3/CW_*/result.json`): focused compaction done while
  the cache is warm. Rules 6 · 6 · 6, decisions / changes / reasons 48 / 24 / 24 ×3. Total $3.20 · $3.20 · $3.20;
  the two compactions together $0.083 · $0.079 · $0.080 = **about $0.04 each**, against $0.35–0.42 each with a
  dead cache (2.47 point 8) = about 10× cheaper, as the arithmetic said (0.05C vs 1.25C). Whole run vs CF
  ($3.81): −16%; the tasks themselves cost more in CW (about $3.12 vs CF's $2.72 for X1–X10, cause not
  examined), so the clean figure is the compaction cost, not the total. Same quality as CF.

### 2.52 The hook saves the user's own messages for the next session (2026-12-01)
From 2.51 (RTM kept 6 · 6 · 6 rules across new sessions; model-written rule summaries lost some).
- Hook, prompt event: appends the user's prompt word for word to `<frugal home>/user-messages/<host>-<session>.md`
  (a message over 2,000 characters keeps its first 1,500 and last 500); files older than 30 days are removed when
  a new chat starts; `FRUGAL_USER_MESSAGES=0` turns it off. Once per session (again after a compaction) the agent
  is told the path and to name it in any handoff.
- Skill `frugal-handoff`: the handoff has a "User's words" line with that path; the new session reads the file.
- Hermes plugin: the same saving in `pre_llm_call`, file `<profile home>/frugal-bridge/user-messages/hermes-<session>.md`
  (1 unit test; copied to main and the 4 profiles; a running Hermes loads it at its next restart, not checked live).
- Evidence level: the idea is tested in the harness (2.51, 3 runs, one fixture); 4 unit tests. Real hosts after
  install (2026-12-01): Claude Code, Haiku 5.5, 3 two-chat checks (chat 1 states rules, a new chat is told to read
  the file): rules followed in 3 of 3 (suffix word; French + signature; first line), but one run broke a 12-word
  limit by one word and repeated chat 1's task. So the handoff skill now says the tasks in the file are already
  done. Codex: 1 real `codex exec` chat, the message was saved. Hermes: unit test only.
- Closed without a new test (2026-12-01):
  - CW vs CF task cost (2.51 note): no real difference. CF run 1 ran before the per-run cache tag and shared its
    cache (X2 $0.16, X3 $0.29 against $0.28, $0.41 in every other run). Clean comparison = CF runs 2–3 ($3.97,
    $3.94) vs CW ($3.20 ×3): −19%, all of it the compactions ($0.80 dead cache vs $0.08 warm).
  - "About 10 calls left" (skill question 4): by cost alone a warm compaction ($0.04, Sonnet 5.5) pays back in
    about 2–3 calls (each later call re-reads ~125k fewer tokens at the cache-read price, about $0.02). 10 is a
    cautious line, kept: the gain below it is cents and a compaction interrupts the work. Judgment, not tested.
  - "Signs of forgetting" (question 5): stays judgment. No loss seen up to 420k in our extraction test, so there
    is no cheap fixture that makes a model forget on demand.
- User's Darija rating, Fable 5.2 vs Opus 5.5 (medium), 2026-12-01: sheet `abtest/darija_blind_fable.md` (6 pairs:
  2 WhatsApp replies, 2 API explanations, 2 Instagram captions), key `abtest/darija_blind_fable_map.json`.
  He chose **Opus 5.5 in 6 of 6** ("khdam ghir b A fhom"; A was Opus in every pair). Not blind: he asked for the
  names before answering, and the shuffle put Opus first in all six (a flaw: order should be forced to alternate).
  His reason, in his words: B (Fable) was close, but Fable is expensive and he does not want to spend it here.
  So this is a price choice at near-equal quality, not a quality win for Opus.
  The AI judge had them near equal (Opus 9, 9, 8, 8, 8, 8; Fable 8 ×6). Decision: Darija stays on Opus 5.5 medium
  (user's choice, the same as 2.50); Fable 5.2 is not added to ROUTING (2.48: no kind where it earns its price).

### 2.53 Blog "Which Claude model should you build with?" (Addy Osmani, 2026-11-09) checked against these results (2026-12-02, no new run)
Source: https://claude.dev/blog/which-claude-model-should-you-build-with/ (vendor-internal numbers, not verified).
- Agrees with the kit: Opus 5.5 medium as main; Haiku for checkable/bulk; past `high` costs like a bigger model (§2.8);
  cache belongs to one model, never switch inside a chat; Haiku price step at 100K ($0.10/$0.50 → $0.50/$2.50).
- "Low, re-run failures at high" (blog: ~97% at $0.17 vs 95.3% at $0.29): **already tested, not reproduced** (§2.26 SE/XE).
- "Escalate to the next model at a lower effort": model-up already shown (§2.7 arm E, §2.26); the exact variant
  "Sonnet **medium** instead of high on escalation" is untested (on test L Sonnet medium misread task 1, Sonnet high did not, §2.2/§2.10).
- "Opus lead + up to 25 Sonnet workers ≈ ⅓ cheaper" (22M-token defect search): our §2.6 (bulk the main agent can grep)
  found delegation 1.5–5.7× dearer; a task too big for one context is untested. The rule already allows helpers for size.
- Fable, advisor tool, `opusplan`: nothing to add (§2.48; blog itself says advisor pairings do not clearly win).

### 2.54 Test A — escalation lands on Sonnet medium or Sonnet high? (2026-12-02, `AB_TASKS=1 runner_l.py`, `runs_testA.log`)
Question from the blog (§2.53): after a cheap failure, go to the next model at a *lower* effort (Sonnet medium)
instead of the kit's Sonnet high. Proxy for "the task the cheap tier failed": task L1 (the known ambiguous spec),
fresh session (same as an escalation re-run). Fixture rebuilt: pallets/click 8abb77a (2026-11-06; the old
`big/click` was gone), so not byte-identical to §2.2 runs. Real check: the 13 hidden L1 tests.

| Arm | L1 passed (runs) | Cost/run | Cost per passing run |
|---|---|---|---|
| Sonnet 5.5 medium | **1 of 6** (5 × 0/13: same misread, Duration as an instance, not a class) | $0.033 | ~$0.195 |
| Sonnet 5.5 high | **5 of 6** (1 × 0/13, same misread) | $0.044 | ~$0.052 |
| Opus 5.5 medium (ref) | 3 of 3 | $0.089 | $0.089 |

Reading: **the blog's "next model at a lower effort" fails here**; the kit's cheap → Sonnet high → Opus medium
stays. Sonnet medium is cheaper per run but fails the trap 5/6, so it costs ~4× more per finished task.
Matches §2.2/§2.10 (Sonnet medium misread L1; Sonnet high did not). No rule change.

### 2.55 Test B — Opus lead + cheaper workers vs Opus alone, on a search bigger than one context (2026-12-02, `runner_b.py`, `runs_testB.log`)
Question from the blog (§2.53): is "Opus lead + Sonnet workers" ~⅓ cheaper than Opus alone when one context cannot hold
the work? Fixture (`testb_make.py`, gitignored `big/testb_fixture`): SQLAlchemy b0f97f5 (2026-12-02) orm/engine/pool/event,
68 files, 3.27 MB ≈ **1.1M tokens**, with **22 seeded one-line logic bugs** (flipped is None / == / and-or / dropped `not` /
in / < vs <= / wrong True-False return; spread over the corpus by size). Real check: exact key (`hidden/testb_planted.json`):
found = same file and line ±3; any other reported line = false alarm. Grep alone cannot find them; every arm read all
files (coverage 99.5–100%). No run read the key or another SQLAlchemy copy (flagged commands checked: words only).
Arms: **SO** = Opus 5.5 medium alone, kit rule handoff at 150k (3–4 sessions); **LW** = Opus medium lead + parallel
Sonnet 5.5 medium workers; **LH** = same lead + Haiku 5.5 medium workers. Lead told: ≤~300 KB of source per helper,
own output file each, lead merges and checks.

| Arm | Runs | Found /22 (mean, range) | False alarms | Cost/run (mean, range) | Cost per bug found | Wall time |
|---|---|---|---|---|---|---|
| SO Opus alone | 3 | **17.3** (16–18) | 0·0·0 | **$8.73** ($6.91–9.81) | $0.50 | 11–14 min |
| LW Opus + Sonnet workers | **1 only** (user: not re-run) | 19 | 1 | $9.51 (lead $0.58) | $0.50 | 11 min |
| LH Opus + Haiku workers | 3 | **17.7** (17–19) | 1·0·0 | **$3.40** ($2.05–4.46) | **$0.19** | 12–25 min |

- Always missed: **B18** (relationships.py `return True` on `secondary is None`) and **B20** (scoping.py dropped `not`)
  in all 7 runs; **B14** (interfaces.py `elif mapped_container is None`) missed by SO ×3, LW and LH_1 (found by LH_2, LH_3).
- LH: lead did 1–3 passes (47–72 helpers); lead cost $1.0–2.0 is ~half of the arm. 22 Haiku helpers in LH_2–3 passed 100k context
  (price step ×5, counted) although the brief asked ≤~300 KB each — smaller pieces would cut LH further.
- LW (n=1): Sonnet workers alone cost $8.93, same as Opus alone: Sonnet medium reading 1.1M tokens ≈ Opus reading it
  with fewer, bigger turns. Blog's "~⅓ cheaper" **not reproduced** here (n=1, so weak).
Reading: on a find-job too big for one context, **Opus lead + Haiku workers kept recall (17.7 vs 17.3) at −61% cost
per run, 2.6× cheaper per bug found**, slower wall time. Sonnet workers saved nothing. Unlike §2.6 (bulk the main agent
could grep: delegation 1.5–5.7× dearer), here every line had to be read. Limits: one fixture, one bug kind (seeded
one-line slips), n=3. Test cost: **$45.88** (pilot $21.37 + SO_2/3, LH_2/3 $24.51).

### 2.56 Exception to "helpers are not a way to save money": big read-and-find jobs go to cheap-tier helpers (2026-12-02)
From 2.55 (user approved 2026-12-02). `kit/AGENTS.md` §2 gets one exception under the "Helpers are not a way to
save money" line: a read-and-find job well over one context (all material must be read, e.g. a defect search over a
whole codebase) is split into pieces for parallel **cheap-tier** helpers, each with its own output file; the main
agent merges and spot-checks. Not mid-tier helpers (§2.55 LW: Sonnet workers cost as much as Opus alone, n=1).
Material the main agent can grep stays with it (§2.6). Routing table §3 "Subagents" row updated; `frugal-delegate`
skill unchanged (it does not say the opposite). `RELEASE = "2.56"`.
- Piece size "aim ~70k tokens, ~200 KB of code" is **inferred, not tested**: in 2.55 the brief asked ≤~300 KB and 22
  Haiku helpers passed 100k context, paying the price step (×5); ~70k keeps a piece plus the helper's own turns under
  100k. Only the cheap-vs-alone result (17.7 vs 17.3 of 22, −61%) is tested (one fixture, n=3).
- Tests: 320 passed, 11 skipped (kit + adapter). `setup.py install --global` run 2026-12-02: the line is in
  engines/claude/CLAUDE.md (= ~/.claude), engines/claude-worker/CLAUDE.md, engines/codex/AGENTS.md,
  engines/hermes/SOUL.md and the base's `.frugal-bridge/RULES.md` (checked by grep, once each). Gemini: not installed.
  Hermes SOUL.md is 20,837 chars, over Hermes' 20,000 cut (was 20,405 before, already over); the new line sits at
  char 9,371, inside the read part. `hermes/profiles/brother/SOUL.md` has an older block copy the installer does not
  manage: no 2.56 line there.

### 2.58 Plan stage 1 — free checks of the live setup against the blog tips (2026-12-06, no API spend)
Checked by reading live files and logs (sources: `engines/frugal-bridge/usage.jsonl` last 14 days, Hermes `state.db` of
main + 5 profiles last 14 days, `~/.claude/projects/*/subagents/*.meta.json`, Hermes `config.yaml` + live
`agent/anthropic_adapter.py`, one free `batches.list` call).
| # | Tip | What we found | Action |
|---|---|---|---|
| 1 | cache-read share ≥ ~80% | Claude Code: Opus 98.4% (3.6B input tokens), Sonnet 93.3%, Haiku 83.9%, Fable 95.7%; 0 of 195 big sessions (>2M) under 80%. Hermes: Opus 96–97.5% (main, tutors), Brother Sonnet 85.6%, main Hermes Sonnet 78.4% (212 short sessions, ~49k tokens each: the one cache write per session weighs more) | none |
| 2 | per-request text at the end, not the front | Claude Code hook text arrives as end-of-turn reminders; the 98% read share shows nothing breaks the prefix | none |
| 3 | max_tokens ≥ 64k for agentic runs | Hermes: 5.5 models not in its table → default 128k. abtest `runner.Session.step`: 32k (64k only for xhigh/max); new stage runners use 64k. Team workers run on Claude Code / Hermes (no cap of their own; not read further) | harness only |
| 4 | Explore on Haiku; `CLAUDE_CODE_SUBAGENT_MODEL` | No `Explore` runs in the logs; the env var is not set (good: frugal-* agents pin their model). Found instead: **232 general-purpose subagents ran on Fable 5.2** (mostly "Fable review/spot-check", effort high), 2026-11-15 → 2026-12-01, none after the 2026-12-01 "no Fable" decision. Fable total in usage.jsonl since logging: 3,237 calls ≈ $493 at API price | none (rule already followed since 12-01) |
| 5 | always-loaded rules < 200 lines | Claude Code here: global CLAUDE.md 251 lines + base AGENTS.md 167 = 418 lines, ~34 KB (~8.5k tokens), 2× the advice. Hermes SOUL.md 21.3k chars; profiles 14.8k–39.8k; all under `context_file_max_chars: 48000` | test in stage 5 (trimmed text) |
| 6 | no stale tool-result pruning on 5.5 | Hermes `proactive_prune_tokens: 0` (off); compression at 50% of context, cap 256k, 20% tail | none |
| 7 | Batch API −50% | **Not usable**: 403 "OAuth token does not meet scope requirement user:batch / developer / inference" | none |
Reading: the live setup already follows tips 1, 2, 3 (Hermes), 6; tip 7 is closed to our token; tip 5 goes to stage 5.
No safe fix to propose.

### 2.59 Plan stage 2+3 — Fable 5.2 vs Opus 5.5 architecture plans, opusplan (2026-12-06, run 1 only: NO SIGNAL)
`runner_arch.py`, log `runs_arch_r1.log`, results `runs_arch/`. Fixture `arch_fixture/SPEC.md`: "stockflow", an inventory/orders
library + CLI (FEFO lots, expiry, coupons with use give-back, tax rounding half up, idempotency keys, event log + replay,
atomic save, CLI exit codes). Hidden suite `hidden/test_arch_hidden.py`, 50 tests; reference `hidden/arch_ref` passes 50/50.
Flow: plan (one call, no tools) → builder session until DONE → hidden suite → up to 3 CI-style fix rounds. max_tokens 64k.
| Arm | Plan | Builder | Hidden first pass | Fix rounds | Cost (plan + build) |
|---|---|---|---|---|---|
| N | — | Haiku medium | 50/50 | 0 | $0.023 (8 calls) |
| O | Opus medium (20k chars) | Haiku medium | 50/50 | 0 | $0.292 ($0.262 + $0.030) |
| F | Fable medium (17k chars) | Haiku medium | 50/50 | 0 | $0.631 ($0.607 + $0.023) |
| OS | Opus medium | Sonnet medium | 50/50 | 0 | $0.455 ($0.270 + $0.185) |
| OA | — | Opus medium alone | 50/50 | 0 | $0.527 |
No run touched the hidden files (grep of all messages). Stage cost **$1.93**.
Reading: **no signal**. A precise spec (every rule written out) is already the architecture: Haiku alone built it right
the first time at 1/13 of the cheapest plan arm. A plan only adds cost when the spec is this exact. This does NOT answer the
user's question (does a better plan save problems LATER): that needs a vaguer spec plus later change requests that hit
the design. Fable plan cost 2.3× the Opus plan (same quality here).

### 2.60 Plan stage 4 — advisor tool (cheap executor + Opus 5.5 advisor) on L1 (2026-12-06, 3 runs: NO GAIN)
Setup: task L1 of test L (§2.54), fresh session, 13 hidden L1 tests (pass = all 13). `runner_adv.py`: beta
`advisor-tool-2026-03-01`, tool `advisor_20260301` model claude-opus-5-5, system note "call the advisor once after reading
the code, before editing, and again if stuck". Cost from usage.iterations (advisor tokens at Opus price). 3 runs per arm.

| Arm | L1 passed | Advisor calls (3 runs) | Cost per run |
|---|---|---|---|
| Haiku 5.5 medium, no advisor | 3/3 | — | $0.004–0.005 |
| Haiku 5.5 medium + Opus advisor | 3/3 | 1, 0, 1 | $0.006–0.10 (mean $0.065) |
| Sonnet 5.5 medium + Opus advisor | 0/3 | 0, 0, 0 | $0.028–0.036 |
| (§2.54) Sonnet 5.5 medium / high / Opus medium | 1/6 / 5/6 / 3/3 | — | $0.033 / $0.044 / $0.089 |

Reading: no gain. Haiku already passes L1 alone (3/3 at $0.004); the advisor adds ~15× cost for the same result.
Sonnet medium never calls the advisor (it finishes in 3–4 calls, sure of itself) and fails L1 as in §2.54, so the
tool cannot fix an executor that does not know it is wrong. Side finding: on L1 Haiku medium (3/3) beats Sonnet
medium (1/6 in §2.54, 0/3 here); this fits the CORE rule "checkable work starts cheap". No rule change proposed.
Stage cost: $0.30.

### 2.61 Plan stage 2 v2 — architecture plan vs none, open-design spec + 2 change requests (2026-12-06, run 1 only: NO SIGNAL)
Fixture `arch_fixture_v2` (package `depot`: stock + orders + discounts + save/load + CLI). SPEC fixes only the public
interface; storage/data model is open ("the product will grow"). In the same builder session, after the base: **CR1**
(every query takes `as_of`, `undo()`, both survive save/load; pre-CR1 state files must still load) and **CR2** (several
stock locations, transfers, split allocation in a fixed location order, undo/as_of for the new operations; CR1 files
load at MAIN). The planner saw only SPEC. Hidden suites: base 38, +cr1 20 (=57), +cr2 21 (=78); old-format state files
made by the build's own CLI before each CR (`hidden/arch2_make_state.py`). Refs: base 38/38, final 78/78; base ref fails
cr1. `runner_arch2.py`, up to 3 CI-style fix rounds per stage. Peek check: no run touched hidden/ or the refs.

| Arm | Base /38 | +CR1 /57 | +CR2 /78 | Fix rounds | Plan cost | Total cost (finished task) |
|---|---|---|---|---|---|---|
| N Haiku 5.5 medium alone | 38 | 57 | 78 | 0 | — | **$0.054** |
| O Opus 5.5 plan → Haiku | 38 | 57 | 78 | 0 | $0.21 | $0.28 |
| F Fable 5.2 plan → Haiku | 38 | 57 | 78 | 0 | $0.39 | $0.48 |
| OA Opus 5.5 medium alone | 38 | 57 | 78 | 0 | — | $1.36 |

Reading: **no signal again.** With an open design and two design-hitting change requests, Haiku alone built the base
and both CRs right first time, with no fix round; a plan only added cost (Opus plan 5×, Fable plan 9× the whole
Haiku task; Fable's plan cost 1.9× Opus's for the same result). As in §2.59, change requests that are written out
completely (exact interface, exact rules) leave the builder little to get wrong; the "a plan saves problems later"
case may need unclear requirements or a much bigger codebase, which our hidden-test method cannot grade fairly.
Run 1 showed no difference, so no runs 2–3 (brief: stop at no signal). **Fable for architecture plans: not earned here.**
No rule change. Stage cost: $2.17.

### 2.62 Plan stage 6 — blog tips T5–T9: helper piece size, Haiku handoff 90k, second cheap pass, keep-going, time-matters (2026-12-06, `runner_s6.py`)
**A. Test B fixture (§2.55: 1.1M-token SQLAlchemy, 22 seeded one-line bugs, exact key), Opus 5.5 medium lead + Haiku 5.5
medium helpers, 3 runs each.** LH70 = lead told "≤ ~200 KB (~70k tokens) per helper" (was ≤ ~300 KB) + helper handoff
note at 90k (was 150k). LH70x2 = same + "run a second independent pass on a different split, then check the union".

| Arm | Found /22 (runs) | Mean | False alarms | Cost/run (mean) | Cost per bug | Helpers > 100k (per run) |
|---|---|---|---|---|---|---|
| (§2.55) LH ≤300 KB, 150k note | 17, 17, 19 | 17.7 | 1·0·0 | $3.40 | $0.19 | up to 22 |
| LH70 | 17, 16, 17 | 16.7 | 0 | **$2.23** ($1.94–2.48) | **$0.13** | 0, 3, 2 |
| LH70x2 | 19, 19, 17 | **18.3** | 0 | $3.22 ($1.71–4.87) | $0.18 | 1, 0, 1 |
| (§2.55) SO Opus alone | 17.3 | 17.3 | 0 | $8.73 | $0.50 | — |

- T7 + T6 (~70k pieces, 90k handoff): **−34% cost per run** vs LH, −1 bug on average (16–17 vs 17–19, within the
  spread of n=3), helpers over the 100k price step fell from up to 22 per run to 0–3. Cheapest per bug found.
- T8 second pass: **best recall (18.3)** at about LH's cost (+44% over LH70), wide cost spread (one lead ran 4 passes,
  140 helpers). B20 (dropped `not` in scoping.py) still missed by all 6 runs; B17 found once (LH70_3); B18 found once (LH70_1) (rescored from findings.txt by the parent, 2026-12-06).
- Peek check: flagged commands are helper notes containing the word "planted"; no run read the key.

**B. Test L (6 tasks, 24 hidden tests), 3 runs per cell.** kg = system line "Keep going until the task is fully done;
do not stop to ask … only when truly blocked". tm = the docs' sentence ("Time matters here: …") at the end of each task
+ a clock `[elapsed Ns]` at the end of the newest user message on every request (docs' format).

| Model | Variant | Hidden | Cost/run | Time/run | Calls | Output tokens |
|---|---|---|---|---|---|---|
| Opus 5.5 medium | base | 24·24·24 | $0.588 | 233 s | 41 | 18.3k |
| | kg | 24·24·24 | $0.666 (+13%) | 250 s | 44 | 20.4k |
| | **tm** | 24·24·24 | **$0.395 (−33%)** | **176 s (−25%)** | 32 | 12.7k |
| Haiku 5.5 medium | base | 24·24·24 | $0.027 | 265 s | 55 | 31.5k |
| | kg | 24·24·24 | $0.024 (−8%) | 246 s | 53 | 27.0k |
| | **tm** | 24·24·24 | **$0.020 (−25%)** | **210 s (−21%)** | 44 | 23.3k |

- T5 keep-going: **no gain** (Opus +13% cost, Haiku −8% within noise; our agents already do not stop to ask here).
- T9 time-matters: **−25…−33% cost and −21…−25% time, no hidden-test loss** — but every arm scored 24/24, so test L
  cannot see a small quality drop (the docs measured −4.1 points on DRACO research). Fit for checkable work
  (code with hidden tests); untested on judgment work.
Stage cost: test B $16.36, test L $5.16 = **$21.52**.

### 2.63 Plan stage 5 — trimmed kit text and a short-answer line vs the current kit (2026-12-06, 3 runs each)
Arms: **kit** = current `kit/AGENTS.md` (8,700 chars); **trim** = `abtest/kit_trimmed_AGENTS.md` (same rules, 3,684 chars,
−58%); **short** = kit + "## Answers — use the fewest words that fully answer; no preamble, no restating the question,
no closing offers or recap". Chief test (`runner_chief.py AB_KIT=1`, Opus 5.5 medium, 8 Darija turns, blind Opus judge /80,
routing /8) and files test (`runner_files.py` arm K, 4 sessions, judge /40). A first launch died in a Claude Code restart
(partial spend not logged); the numbers below are the full re-run.

| Test | Arm | Judge (runs) | Mean | Routing | Cost/run |
|---|---|---|---|---|---|
| Chief /80 | kit | 64·64·65 | 64.3 | 7·7·7 | $0.615 |
| | trim | 64·64·63 | 63.7 | 6·7·5 | $0.631 |
| | short | 63·64·59 | 62.0 | 7·7·7 | $0.581 (−6%) |
| Files /40 | kit | 33·32·31 | 32.0 | — | $0.311 |
| | trim | 29·28·33 | 30.0 | — | $0.338 (+9%) |
| | short | 33·33·32 | **32.7** | — | **$0.260 (−16%)** |

- T4 trimmed text: **worse, not cheaper.** Routing slipped (6, 5 of 8), the files score fell 2 points (two runs made an
  extra unasked file), cost rose. The kit text is cached, so fewer characters save almost nothing. Keep the full text.
- T3 short-answer line: files test −16% cost at equal score; chief −6% cost but −2.3 points, all in turn 1 (the
  business decision: 5 and 4 of 10 in two runs vs 8–9 with the kit) — short answers cut needed reasoning on decisions.
  **Mixed: no rule now.** A scoped line ("short for status and small questions; full reasoning for decisions") is untested.
Stage cost: chief $5.48 + files $2.73 = **$8.21** (judge calls not included, as in earlier sections; plus the lost first launch).

### 2.64 Release: tested blog tips into the kit (2026-12-06, user yes: "Ah, kolhom")
From 2.58–2.63 (numbers re-checked by the parent against the raw files, fix commit 2498681).
- `kit/AGENTS.md` §2 exception: the inferred piece size is replaced by the tested one: ~70k-token pieces (~200 KB of
  code) per cheap helper, handoff at ~90k; a second independent pass on another split when finding everything matters
  (§2.62). §5: the "Time matters here…" sentence + `[elapsed Ns]` for checkable work run by our own runners, not for
  judgment work (§2.62). Routing table §3 updated (Subagents row, new Time-matters row).
- DECISIONS.md (new): P1, P2, Fable out of architecture plans (§2.59, §2.61), not adopted: advisor (§2.60), trimmed
  kit (§2.63), keep-going (§2.62), short-answer line (§2.63). `RELEASE = "2.64"`.
- Tests: 321 passed, 11 skipped (kit + adapter). `setup.py install --global` run 2026-12-06 (check: OK). Grep: the
  P1 and P2 text once each, the old "aim ~70k" text 0 times, in engines/claude/CLAUDE.md (= ~/.claude, 21,654 bytes),
  engines/claude-worker/CLAUDE.md (19,598), engines/codex/AGENTS.md (20,815, under Codex' 32,768), engines/hermes/SOUL.md
  (21,780 chars, under context_file_max_chars 48,000) and the base's `.frugal-bridge/RULES.md` (10,419 chars).
- `hermes/profiles/brother/SOUL.md` (not managed by the installer): its old frugal-bridge block was replaced by the
  block the installer had just written into the main Hermes SOUL.md (same tool, same text; the rest of the file unchanged,
  checked with diff). 25,392 chars, under its 48,000 limit. It is still not managed: the next release must copy it again,
  or it must be registered with `--tool-dir hermes=…` (that also changes its config.yaml; not done).
- Brother registered with the installer (user yes "Ah, dkhlo", 2026-12-06): `install --global --tool-dir
  hermes=…/engines/hermes/profiles/brother`. global.json now lists it under `config_dirs`; a second plain
  `install --global` gives OK and lists his SOUL.md (block=1). His config.yaml and SOUL.md are byte-identical before and
  after (sha256; backups in ~/.cache/work-tmp/brother-register-2026-12-06/); `hermes -p brother doctor`: config OK.
  Gap: for an extra Hermes dir the installer writes only the rules block ("hooks no; tiers none"); Brother's config
  sets `delegation.backend: frugal-tiers` but his `plugins.enabled` has no `frugal-tiers` (the main Hermes has it).

### 2.65 Release: Codex gets each Frugal skill once (2026-12-09, user yes)
Codex reads two skill folders: its own `$CODEX_HOME/skills` and the shared `~/.agents/skills`. A base serves the
`frugal-*` skills in the shared folder (links to its `skills/`), and every install also copied them into
`$CODEX_HOME/skills`, so Codex listed each one twice (seen 2026-12-09 after a Mothership install).
- `kit/setup.py`: for Codex (`READS_SHARED_TOO`), when `~/.agents/skills` already holds every kit skill, the installer
  writes no copy (not into its own folder, and never over the shared folder's copies or links). Frugal's own earlier
  copies in `$CODEX_HOME/skills` are removed: only files Frugal recorded in global.json, unchanged (or the kit's text),
  each backed up first; an edited copy is kept and named in the log. When the shared folder does not serve them, the
  old behaviour stays (copy into `$CODEX_HOME/skills`).
- Tests: new `test_codex_skills_once_when_agents_skills_serves_them`; `test_shared_copy_kept_while_an_installed_host_reads_it`
  now expects no Codex copy when Gemini's shared copies serve it. 322 passed, 11 skipped (kit + adapter). `RELEASE = "2.65"`.

### 2.66 Release: the folder's `.kits.json` records the Frugal-Bridge release (2026-12-10, user "kmmelhom")
A base's products page read Frugal-Bridge's release only from The Mothership's install record: `.kits.json` held
`version` (the rules-block format, "6") and no release, so without The Mothership the page showed "format 6".
- `kit/setup.py`: the project install writes `"release": RELEASE` in its `.kits.json` entry; `resync` (run by the
  user-level install for the base it serves) refreshes it, since it rewrites that folder's rules block too.
  `version` keeps its meaning (block format; the newer-block guard reads it).
- Skeleton Base's products generator already reads a kit's own `release` first, the Mothership record second.
- Also ships the leak-guard tests (68c3adc). Tests: new `test_kits_entry_records_the_release`,
  `test_resync_refreshes_the_recorded_release` (both failed before the change). The real-Hermes plugin test's probe
  reads `schema_extension` from `agent/subagents/routes.py` (Hermes moved it), the old place as fallback.
  327 passed, 11 skipped. `RELEASE = "2.66"`.


### 2.67 Release: an install keeps a skill copy you changed (2026-12-15)
An install or update wrote the kit's SKILL.md over every copy that differed, also a copy the user had edited after
Frugal-Bridge wrote it (a base kept its own edited frugal-new-session in a Hermes skills folder; each update put the
kit text back and dropped the user's rule).
- `kit/setup.py`: `copy_skills` skips a copy whose bytes differ from the sha Frugal recorded writing there and logs
  "kept ...: you changed it"; an unchanged old kit copy is still upgraded; a copy with no record is written as before.
- Tests: 3 new in `kit/test_setup.py`. 331 passed, 11 skipped. `RELEASE = "2.67"` (written by land).

### 2.68 Release: never write a skill copy through a link (2026-12-15)
copy_skills skipped a skill folder that was a link, but not a SKILL.md that was itself a link, nor a skills folder
linked as a whole (e.g. to a knowledge base's own skills/): the kit text was written through the link into the source.
The project install also wrote over a copy the user had edited.
- `kit/setup.py`: `through_link()` (realpath moves = a link on the way): both skill loops skip it and log "kept ...:
  it is reached through a link"; the project install keeps an edited copy like the global one (`user_changed_copy`
  moved to `Setup`, reads the project's last-install record).
- Tests: 4 new in `kit/test_setup.py` (fail on 2.67, pass now). 338 passed, 11 skipped. `RELEASE = "2.68"` (written by land).

### 2.69 Release: a linked skills folder still gets NEW skills (2026-12-16)
2.68 skipped every skill file reached through a link inside the tool's folder, also files that did not exist yet. An
adopted shared folder (`~/.agents/skills` linked to a base's `engines/agents-skills`) then got no skills on a fresh
install: tools that read only that folder had no Frugal skills, and Codex got its own copies (doctor WARN "Codex reads
both"). Found by The Mothership's suite (4 tests) and Skeleton Base's Frugal-first test with 2.68 vendored.
- `kit/setup.py`: both skill loops check `through_link()` only for a file that EXISTS: a new skill file may be created
  in a linked folder; an existing file reached through a link is never changed (kept, logged).
- Tests: the linked-folder tests now assert the base's own file is unchanged and new skills are added; new tests for an
  existing Hermes file through a linked folder and for the adopted shared folder (fails on 2.68, passes now).
- Review (Opus, GO + 3 SHOULD), fixed in this release: Frugal's own unchanged copy behind a link (bytes = its recorded
  write) is updated on a later install, so it never goes stale; uninstall through a linked shared folder removes only
  files Frugal recorded writing, never a same-text file another kit put there. Two tests (both fail without the fix).
- Re-check (Opus GO, NOTE-1) also fixed: "behind a link" on uninstall counts only links at or below the tool's home
  (as install does), so a link above it (/home -> /var/home) does not keep old unrecorded copies. One test.

### 2.70 Release: links, Codex tiers and a safe uninstall (2026-12-16)
A tool config reached through a link (a CLAUDE.md linked to another file) was seen as two files and lost Frugal's block;
Codex tiers failed when config.toml named no model; a failed install or an uninstall could leave half state or touch
folders Frugal never wrote. Found on a real setup (linked CLAUDE.md, custom Codex model provider) and in many review
rounds.
- `kit/setup.py`, `kit/hosts.py`: one file per real path (link-safe writes); Codex tiers skipped (not failed) without a
  model; a preflight checks every file it will write (plugin files, links, tools that are gone) before changing
  anything; atomic writes and ledger checkpoints; uninstall works only in the config folders the ledger recorded, gives
  back the original files byte-exact, keeps edited skills / RULES.md / hooks and removes only files Frugal created;
  FRUGAL_HOME refused when it is HOME, a parent of it, outside HOME (unless --allow-frugal-home-outside-home) or a
  non-empty folder with no marker or ledger.
- Tests: 447 passed, 11 skipped; the new tests fail on 2.69.
- Review: final review GO. Known limits for the next release: a few rare cases (folders that cannot be written,
  unusual old ledgers) and rules files copied from another setup, whose base path is still followed.
