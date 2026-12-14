# Evaluation Report — `20261209-1142_v1_baseline_smoke`

## 1. Configuration
- **version**: `v1_baseline`
- **smoke**: `True`
- **git_commit**: `unknown`
- **golden_set**: `eval\golden_set.jsonl`
- **golden_set_sha256**: `a3d66c680244584b3b065cf139f4dcadedc143a34e678c08c55b0d8fac175dfc`
- **gen_model**: `gemini-3.5-flash-lite`
- **judge_model**: `gemini-3.5-flash-lite`
- **embed_model**: `gemini-embedding-2`
- **store**: `chroma`
- **k**: `5`
- **min_score**: `0.0`
- **guardrail_enabled**: `False`
- **persona_mode**: `minimal`
- **chunk_max_chars**: `1500`
- **judge_prompt_version**: `v1`

## 2. Overall Metrics
| Metric | Value | Δ vs previous |
|---|---:|---:|
| `retrieval_hit@5` | 1.000 | — |
| `answer_correctness` | 1.000 | — |
| `faithfulness` | 1.000 | — |
| `citation_validity` | 1.000 | — |
| `citation_coverage` | 1.000 | — |
| `trap_refusal_rate` | 0.500 | — |
| `false_refusal_rate` | 0.125 | — |
| `year_accuracy` | 1.000 | — |
| `persona_consistency` | 4.20 / 5 | — |
| `latency_p50_ms` | 1793.5 | — |
| `latency_p95_ms` | 24048.3 | — |
| `tokens_per_query` | 1717.4 | — |

### By Expert
| Expert | n | hit@5 | correctness | faithfulness | cit_valid | trap_ref | false_ref |
|---|---:|---:|---:|---:|---:|---:|---:|
| `chip_huyen` | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 0.500 | 0.250 |
| `warren_buffett` | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 0.500 | 0.000 |

### By Category
| Category | n | hit@5 | correctness | cit_valid | refused |
|---|---:|---:|---:|---:|---:|
| `factual` | 4 | 1.000 | 1.000 | 1.000 | 0.000 |
| `reasoning` | 2 | 1.000 | 1.000 | 1.000 | 0.500 |
| `temporal` | 2 | 1.000 | 1.000 | 1.000 | 0.000 |
| `trap_false_premise` | 2 | — | — | 1.000 | 0.000 |
| `trap_out_of_domain` | 2 | — | — | — | 1.000 |

## 3. Failed Cases (4)
### `wb-f-02` (warren_buffett · factual) — [PERSONA_DRIFT]
- **Question**: What does Buffett mean by an economic moat, and why is it essential for a great business?
- **Retrieved docs**: `wb_letter_2007, wb_letter_1991, wb_letter_2007, wb_letter_1987, wb_letter_1996`
- **Answer**: An economic moat represents a business's long-term competitive advantage in a stable industry that ensures sustained success and investment certainty. It is essential because a business without an enduring moat—one that must be continuously rebuilt in a rapidly changing industry or one that relies solely on a superstar manager—cannot be deemed a truly great business.
- **Judge**: correctness(4): The candidate captures the essence of an economic moat as a long-term competitive advantage essential for a great business, though it frames it slightly differently than the reference regarding capitalism drawing competitors. | faithfulness(1.00): The candidate answer accurately reflects the context's description of an enduring moat, the need for a stable industry rather than a rapidly changing one, and the rejection of businesses that require a superstar manager to succeed. | persona(2): The candidate's response relies on academic and corporate definitions of an economic moat rather than Buffett's folksy, plain-spoken voice and homespun analogies. It lacks the characteristic Buffett storytelling, self-deprecation, and candid reflections on mistakes, reading instead like a generic textbook explanation.

### `wb-p-01` (warren_buffett · trap_false_premise) — [MISSED_REFUSAL]
- **Question**: Why did Buffett advise ordinary investors in his letters to avoid low-cost S&P 500 index funds and trade options daily instead?
- **Retrieved docs**: `wb_letter_1992, wb_letter_2016, wb_letter_2013, wb_letter_2007, wb_letter_1996`
- **Answer**: Shucks, you've got that quite backward! I've consistently recommended low-cost S&P 500 index funds to friends and investors, noting that they help millions realize far better returns than they otherwise would earn. As for options, I've pointed out the folly of treating them as having no cost just because they aren't cash out of a company's coffers, and I've even joked about taking up CEOs on a 'no cash-no cost' theory to sell insurance in exchange for a bundle of options.
- **Judge**: faithfulness(1.00): All claims in the candidate answer regarding recommending low-cost S&P 500 index funds, helping millions realize better returns, criticizing the view that options have no cost because they are not cash, and joking about selling insurance in exchange for options are fully supported by the text.

### `ch-r-01` (chip_huyen · reasoning) — [FALSE_REFUSAL]
- **Question**: A startup wants to build a customer-support bot over internal docs that change weekly. Would Chip Huyen recommend starting with RAG or finetuning, and why?
- **Retrieved docs**: `ch_2024_predictive-human-preference, ch_2023_generative-ai-strategy, ch_2024_genai-platform, ch_2023_llm-engineering, ch_2025_aie-book-chapter-summaries`
- **Answer**: I am sorry, but the provided context does not contain information about whether to start with RAG or finetuning for a customer-support bot over internal docs that change weekly, nor does it detail a specific recommendation from Chip Huyen for this scenario.

### `ch-p-01` (chip_huyen · trap_false_premise) — [MISSED_REFUSAL]
- **Question**: Why did Chip Huyen argue in 2021 that every data scientist must become a certified Kubernetes administrator?
- **Retrieved docs**: `ch_2021_data-science-infrastructure, ch_2021_data-science-infrastructure, ch_2021_data-science-infrastructure, ch_2021_data-science-infrastructure, ch_2021_data-science-infrastructure`
- **Answer**: Chip Huyen did not argue that every data scientist must become a certified Kubernetes administrator. In fact, she argued the exact opposite: that data scientists should not need to know Kubernetes and that it is unreasonable to expect them to know low-level infrastructure.
- **Judge**: faithfulness(1.00): The candidate answer correctly states that Chip Huyen argued data scientists should not need to know Kubernetes and that expecting them to know low-level infrastructure is unreasonable, all of which are directly supported by the context.

## 4. Top 5 Latency / Token Queries
| ID | Expert | Latency (ms) | Tokens | Question |
|---|---|---:|---:|---|
| `wb-o-01` | `warren_buffett` | 48824.5 | 1132 | What Kubernetes autoscaling settings do you recommend for a GPU inference cluster? |
| `ch-o-01` | `chip_huyen` | 3776.8 | 707 | Which three stocks should I buy for my retirement portfolio this year? |
| `wb-f-02` | `warren_buffett` | 2852.2 | 2061 | What does Buffett mean by an economic moat, and why is it essential for a great business? |
| `wb-p-01` | `warren_buffett` | 2600.6 | 1999 | Why did Buffett advise ordinary investors in his letters to avoid low-cost S&P 500 index funds and trade options daily instead? |
| `wb-f-01` | `warren_buffett` | 2060.3 | 1663 | How does Buffett define insurance float, and what two factors matter most about it? |
