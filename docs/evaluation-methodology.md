# Evaluation Methodology

This document describes the algorithms implemented in RAG Pipeline Evaluator and, equally importantly, the claims they do **not** support. It is not a claim of benchmark equivalence, human-ground-truth validation, or scientific calibration.

## Evaluation units and inputs

| Evaluation | Required input | Primary unit judged | Output |
|---|---|---|---|
| Retrieval | Query and retrieved context; optional RAG source, ranked chunks, and independent corpus | Retrieved text chunk | Pseudo-ground-truth pool, relevance/noise analysis, Recall@K, Precision@K, and warnings. |
| Generation | Query, retrieved context, generated answer; optional custom rubric | Atomic claim preferred; sentence/clause fallback | Claim classifications, aggregate grounding rates, optional second-judge comparison. |

The evaluator can call an external RAG to collect chunks and answers, but it never treats an external RAG's own score as an evaluator result. External RAGs remain systems under test.

## Retrieval evaluation

### Implemented pipeline

```text
[Query + retrieved chunks] --> [Original top-K chunks]
[Query + retrieved chunks] --> [Query reformulation] --> [RAG candidate collection]
[Optional supplied corpus] --> [Independent Okapi BM25 candidate collection]

[RAG candidate collection] + [BM25 candidate collection]
    --> [Candidate union and de-duplication]
    --> [Gemini relevance and noise judge]
    --> [Verified pseudo-ground-truth pool]

[Original top-K chunks] + [Verified pseudo-ground-truth pool]
    --> [Compare chunks with pool]
    --> [Metrics, analysis, and coverage warnings]
```

### 1. Original result set

`RetrievalEvaluationRequest.context` is parsed into chunks by newline. If it contains one chunk with `source:` markers, the service has a fallback parser for those markers. The regular evaluator treats the first *K* parsed chunks as the original result set.

The service can also receive `chunks_with_scores`, but its regular `/evaluate-retrieval` path does not calculate rank-aware metrics from those scores. The streaming `/run-benchmark` path does, as described below.

### 2. Query reformulation

[`_generate_query_variations`](../backend/app/services/retrieval_evaluation_service.py) asks Gemini for semantically distinct reformulations covering synonym substitution, paraphrase, generalization, specialization, and negation or inverse perspectives. It removes exact duplicates and rejects variations whose token-set Jaccard similarity is at least `0.85` to the original or an already accepted variation. If the LLM request or JSON parsing fails, it uses simple string-based fallback formulations.

### 3. Candidate pool and pseudo-ground truth

The candidate pool begins with the original chunks. When `rag_source` is supplied, the evaluator asks that RAG source for chunks for each variation and adds them. If `corpus_source` is supplied, it also adds independent candidates:

- raw corpus text is split near paragraph/sentence boundaries at approximately 800 characters; a pre-chunked list is accepted unchanged;
- the internal retriever is Okapi BM25 with `k1 = 1.5` and `b = 0.75`;
- it retrieves up to 10 candidates for each original/variation query and orders unique results by best achieved rank.

Candidate chunks are SHA-256-deduplicated. Relevant corpus-only chunks that are textually contained in a relevant RAG-returned chunk (or vice versa) are merged with that RAG chunk rather than counted twice. Provenance is retained as `rag`, `corpus`, or `both`.

The complete candidate union is sent to Gemini in a batch prompt. Each chunk is labelled relevant/not relevant with a justification; irrelevant chunks are assigned one of:

- `off_topic`
- `tangentially_related`
- `redundant`
- `too_generic`
- `wrong_entity`
- `outdated`

Only chunks judged relevant become the **pseudo-ground-truth** collection. This is automatically constructed evidence, not a human gold standard.

### 4. Retrieval metrics

Let \(G\) be the verified pseudo-ground-truth chunk set, and \(R_K\) be the original query's first *K* chunks. The regular evaluator uses exact chunk-text membership:

\[
\operatorname{Recall@K} = \frac{|R_K \cap G|}{|G|}
\]

\[
\operatorname{Precision@K} = \frac{|R_K \cap G|}{|R_K|}
\]

If a denominator is zero, the code returns `0.0` rather than an undefined value. It also reports the numerator, total pseudo-ground-truth chunks, and total retrieved chunks.

Noise metrics are computed from the top-*K* chunk analysis:

\[
\operatorname{Noise\ rate} = \frac{\text{irrelevant chunks}}{\text{evaluated chunks}}
\]

The signal-to-noise ratio is relevant chunks divided by noise chunks; when there are no noise chunks the implementation caps it at `99.0`.

### 5. Ranking metrics in the streaming benchmark

`POST /api/v1/retrieval/run-benchmark` is an SSE workflow distinct from the regular evaluator. When it receives `chunks_with_scores`, it preserves their retrieval order and creates binary relevance labels from pseudo-ground-truth membership. It then computes:

\[
\operatorname{DCG@K} = \sum_{i=1}^{K}\frac{rel_i}{\log_2(i+1)}
\]

\[
\operatorname{NDCG@K} = \frac{\operatorname{DCG@K}}{\operatorname{IDCG@K}}
\]

- **MRR**: reciprocal of the rank of the first relevant chunk, or `0.0` if none is relevant.
- **Hit Rate**: `1.0` if any ranked chunk is relevant, otherwise `0.0`.

Without `chunks_with_scores`, that endpoint uses a simple keyword-overlap baseline and emits `baseline_is_heuristic`. The current React pages call the normal `/evaluate-retrieval` endpoint rather than this SSE route, so rank metrics should not be assumed to be present in normal UI results.

### 6. Coverage warnings and human annotation

The evaluator explicitly exposes caveats:

| Warning | Meaning |
|---|---|
| `recall_bounded_by_input` | No RAG source or independent corpus was supplied. Ground truth is a subset of supplied chunks, so recall is mechanically optimistic. |
| `recall_bounded_by_rag` | Variations came only from the RAG being tested. Its systematic blind spots remain outside the denominator. |
| `coverage_gap_detected` | Relevant candidates appeared only through the independent corpus retriever. |
| `baseline_is_heuristic` | The streaming benchmark lacked ranked chunks and used keyword-overlap ordering. |

Users can annotate displayed chunks and call `/annotations/recalculate`. That recalculation treats user relevance labels as overrides, but without external ground truth it calculates both its recalculated recall and precision as the proportion of relevant displayed chunks. It is therefore a correction of the displayed-set analysis, not an independently measured corpus recall.

## Generation evaluation

### Implemented pipeline

```text
[Query + context + generated answer]
                 |
                 v
       [Sanitise and size-limit input]
                 |
                 v
    [Gemini atomic-fact decomposition]
                 |
        +--------+--------+
        |                 |
 claims available      unavailable
        |                 |
        |                 v
        |       [Groq fallback decomposition]
        |                 |
        |        +--------+--------+
        |        |                 |
        |   claims available    unavailable
        |        |                 |
        |        |                 v
        |        |      [Sentence and clause splitting]
        |        |                 |
        +--------+-----------------+
                 |
                 v
          [Claim-judge prompt]
                 |
        +--------+--------+
        |                 |
        v                 v
[Gemini JSON judge] [Optional Groq judge]
        |                 |
        +--------+--------+
                 |
                 v
    [Aggregate rates and claim evidence]
```

### Atomic claims versus sentences

Generation evaluation does **both**, in a hierarchy:

1. The preferred unit is an **atomic fact/claim**. Gemini is prompted to decompose the answer into one self-contained, verifiable fact per item.
2. If that step is unavailable or fails, Groq is tried when configured.
3. If neither decomposition path returns usable JSON, the service uses a smart sentence/clause splitter. It first splits at sentence boundaries and additionally splits long sentences on selected conjunctions.

The response field remains named `sentence_evaluations` for backwards compatibility, but callers should interpret its items as atomic claims whenever LLM decomposition succeeds. It is therefore inaccurate to describe the implementation as sentence-only classification.

### Default claim rubric

Gemini's primary judge receives the query, context, and all claims in one JSON-only prompt. It returns a classification, justification, and supporting context quote for each claim.

| Class | Implementation meaning |
|---|---|
| `faithful` | Directly supported or clearly paraphrased by context. |
| `inferred` | Not explicit, but logically inferable from context. |
| `extrapolated` | Related new information not present in context. |
| `hallucinated` | Contradicts context or is absent and unrelated. |

Custom rubrics may replace those classes. Built-in templates exist for medical, legal, and technical contexts; custom category positivity controls the custom-rubric aggregate.

### Aggregate metrics

For the default rubric and \(N\) judged claims:

\[
\operatorname{Faithfulness\ rate} = \frac{\#faithful}{N}
\]

\[
\operatorname{Hallucination\ rate} = \frac{\#hallucinated}{N}
\]

\[
\operatorname{Precision} = \frac{\#faithful}{N}
\]

\[
\operatorname{Recall} = \frac{\#faithful + \#inferred}{N}
\]

\[
F1 = \frac{2 \cdot Precision \cdot Recall}{Precision + Recall}
\]

These `precision` and `recall` names are **grounding-class proportions over judged answer claims**, not conventional retrieval precision/recall and not reference-answer correctness metrics. Under a custom rubric, positive-category proportion is assigned to both precision and recall, so F1 is the same proportion when non-zero.

### Optional second judge

When `GROQ_API_KEY` is configured and the Groq SDK is available, Groq receives the same judge prompt at temperature `0.0`. The service returns its evaluations plus:

- positional classification agreement across the shorter returned evaluation list; and
- simple arithmetic averages of primary/secondary faithfulness, hallucination, and F1 values labelled as consensus metrics.

This is an agreement aid, not an adjudicated consensus or a substitute for human review. If Groq fails, Gemini-primary results remain available.

## Methodological limitations

### Pseudo-ground truth is not gold ground truth

Query variations can improve coverage, but they are generated by an LLM and may omit relevant interpretations. When the candidate pool is built only from the evaluated RAG, every unreturned document is invisible and recall is optimistic by construction. An independent supplied corpus helps, but only to the extent that it is complete, correctly chunked, and searchable by lexical BM25.

### LLM-as-a-Judge is fallible

Gemini/Groq classifications depend on the prompt, model availability, provider behaviour, and supplied context. A relevance or faithfulness label is model-generated evidence, not a human annotation. The retrieval verifier has a particularly important fallback: if batch parsing/calling fails, it marks missing or failed-verification chunks relevant. This avoids discarding evidence during an outage but biases results toward optimistic relevance and should be reported as degraded evaluation quality.

### Ranking and chunk-boundary effects

The regular retrieval metric uses exact chunk-text matching. Different chunk boundaries or text normalization can create apparent misses/hits. The code handles simple textual containment between corpus and RAG chunks, but not semantic duplicate matching. NDCG/MRR/Hit Rate are only meaningful when the RAG's real ranked `chunks_with_scores` are supplied to the streaming benchmark.

### Generation evaluation is context-grounding, not global truth

A claim may be true in the world but be judged extrapolated or hallucinated if context does not support it. Conversely, a claim can be faithful to incorrect supplied context. The evaluator measures support relative to the provided context; it does not fact-check against an external authoritative corpus.

### Reproducibility and cost

Provider calls and LLM decomposition can vary over time. Gemini generation parameters are not fully fixed by the service, and the static cost table is only an estimate; unlisted models, including the configured generation default, use fallback pricing. Record configured model names, input corpus/chunks, RAG settings, date, and raw evaluation response when conducting a study.

### Appropriate use

Use this system to inspect RAG evidence, compare controlled configurations, locate possible retrieval gaps, and prioritize human review. Do not use its automatically generated metrics alone for high-stakes medical, legal, safety, or scientific claims.
