"""A/B Testing endpoint — runs two RAG configurations side-by-side and streams progress."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from app.middleware.rate_limiter import limiter
from app.core.security import get_current_user
from app.schemas.ab_testing import ABTestRequest
from app.services.retrieval_evaluation_service import retrieval_evaluation_service
from app.services.generation_evaluation_service import generation_evaluation_service
from app.services.local_rag_service import local_rag_service
from app.utils.cost_estimator import CostTracker
from app.utils.helpers import simple_retrieve, dedupe_preserve_order, heuristic_verify_chunk, heuristic_classify_noise
from app.scripts.bioragent_answers import scrape_answer
from app.scripts.hybrid_rag_client import get_hybrid_rag_chunks, get_hybrid_rag_answer, scrape_hybrid_rag_queries
from app.scripts import bioragent_scrape
from collections import Counter
import json
import asyncio
import logging

logger = logging.getLogger(__name__)
router = APIRouter()


async def _fetch_chunks_for_config(config, query, variations):
    """Pre-fetch chunks from the appropriate RAG source for a given config.

    Returns (chunks_list, chunks_with_scores, scrape_map).
    """
    rag_source = config.rag_source
    top_k = config.top_k
    alpha = config.alpha
    chunks_with_scores = []

    if rag_source == "hybrid":
        # Pre-fetch scored chunks
        result = await asyncio.to_thread(get_hybrid_rag_chunks, query, top_k, alpha)
        if not result["error"]:
            chunks_with_scores = result.get("chunks", [])
        scrape_map = await asyncio.to_thread(scrape_hybrid_rag_queries, variations)
    elif rag_source == "bioragent":
        scrape_map = await asyncio.to_thread(bioragent_scrape.scrape_queries, variations)
    else:
        # Local RAG
        rag_config = local_rag_service.get_local_rag(rag_source)
        if not rag_config:
            raise ValueError(f'Local RAG "{rag_source}" not found')
        result = local_rag_service.get_local_rag_chunks(rag_source, query, top_k, alpha)
        if not result["error"]:
            chunks_with_scores = result.get("chunks", [])
        scrape_map = local_rag_service.scrape_local_rag_queries(rag_source, variations)

    return chunks_with_scores, scrape_map


async def _get_answer_for_config(config, query):
    """Fetch the LLM-generated answer from the RAG source."""
    rag_source = config.rag_source
    if rag_source == "hybrid":
        result = await asyncio.to_thread(get_hybrid_rag_answer, query, config.top_k, config.alpha)
        if result["error"]:
            return None, None
        return result.get("answer", ""), result.get("context", "")
    elif rag_source == "bioragent":
        answer = await asyncio.to_thread(scrape_answer, query)
        return answer, None
    else:
        result = local_rag_service.get_local_rag_answer(rag_source, query, config.top_k, config.alpha)
        if result["error"]:
            return None, None
        return result.get("answer", ""), result.get("context", "")


async def _run_retrieval_pipeline(config, query, cost_tracker):
    """Run the full retrieval evaluation pipeline for a single config.

    Returns a dict with retrieval_metrics, retrieved_chunks, retrieved_chunks_analysis,
    context, chunks_with_scores.
    """
    # Step 1: Generate query variations (shared LLM call)
    variations_obj = await retrieval_evaluation_service._generate_query_variations(query, cost_tracker=cost_tracker)
    variations = [variations_obj.original_query] + variations_obj.variations
    variations = variations[:5]

    # Step 2: Retrieve for each variation
    chunks_with_scores, scrape_map = await _fetch_chunks_for_config(config, query, variations)

    all_found = []
    per_variation_found = {}
    for var in variations:
        found = scrape_map.get(var, [])
        per_variation_found[var] = found
        all_found.extend(found)

    unique_chunks = dedupe_preserve_order(all_found)

    # Step 3: Heuristic verification
    ground_truth = []
    for chunk in unique_chunks:
        is_rel, justification = heuristic_verify_chunk(query, chunk)
        if is_rel:
            ground_truth.append({
                'chunk_text': chunk,
                'relevance_score': 1.0,
                'llm_verification': False,
                'verification_justification': justification
            })

    # Noise classification
    noise_map = {}
    relevant_chunk_texts = [gt['chunk_text'] for gt in ground_truth]
    for chunk in unique_chunks:
        if not any(gt['chunk_text'] == chunk for gt in ground_truth):
            n_type, n_just = heuristic_classify_noise(query, chunk, relevant_chunk_texts)
            noise_map[chunk] = (n_type, n_just)

    # Noise metrics
    total_evaluated = len(unique_chunks)
    total_noise = len(noise_map)
    total_signal = total_evaluated - total_noise
    noise_rate = round(total_noise / total_evaluated, 4) if total_evaluated > 0 else 0.0
    snr = round(total_signal / total_noise, 2) if total_noise > 0 else 99.0
    noise_type_counts = dict(Counter(nt for nt, _ in noise_map.values()))
    noise_type_pct = {k: round(v / total_noise * 100, 1) for k, v in noise_type_counts.items()} if total_noise > 0 else {}

    # Step 4: Evaluate original query top-K
    top_k = config.top_k
    original_top = simple_retrieve(unique_chunks, query, top_k=top_k)
    ground_texts = {gt['chunk_text'] for gt in ground_truth}
    relevant_found = sum(1 for c in original_top if c in ground_texts)
    recall = (relevant_found / len(ground_truth)) if ground_truth else 0.0
    precision = (relevant_found / len(original_top)) if original_top else 0.0

    # Score-based metrics
    ndcg_val = mrr_val = hit_rate_val = None
    ctx_sensitivity_score = ctx_sensitivity_justification = None

    if chunks_with_scores:
        relevance_labels = []
        for scored_chunk in chunks_with_scores:
            chunk_text = scored_chunk.get("chunk", "")
            is_relevant = chunk_text in ground_texts or any(chunk_text.strip() == gt.strip() for gt in ground_texts)
            relevance_labels.append(1.0 if is_relevant else 0.0)

        ndcg_val = retrieval_evaluation_service.compute_ndcg(relevance_labels, top_k)
        mrr_val = retrieval_evaluation_service.compute_mrr(relevance_labels)
        hit_rate_val = retrieval_evaluation_service.compute_hit_rate(relevance_labels)

        # Context sensitivity
        try:
            multi_result = await retrieval_evaluation_service.judge_context_sensitivity_multi(
                query, chunks_with_scores, cost_tracker=cost_tracker
            )
            ctx_sensitivity_score = multi_result.get("consensus_score")
            ctx_sensitivity_justification = multi_result.get("gemini_justification")
        except Exception as e:
            logger.warning(f"Context sensitivity failed for {config.label}: {e}")

    # Build per-chunk analysis
    retrieved_chunks_analysis = []
    for idx, chunk in enumerate(original_top, 1):
        is_rel = chunk in ground_texts
        entry = {
            'chunk_number': idx,
            'chunk_text': chunk,
            'is_relevant': is_rel,
            'status': 'Relevant' if is_rel else 'Not in ground truth',
            'noise_type': None,
            'noise_justification': None,
        }
        if not is_rel and chunk in noise_map:
            entry['noise_type'] = noise_map[chunk][0]
            entry['noise_justification'] = noise_map[chunk][1]
        retrieved_chunks_analysis.append(entry)

    context_str = "\n".join(original_top)

    return {
        'retrieval_metrics': {
            'recall_at_k': round(recall, 4),
            'precision_at_k': round(precision, 4),
            'k': top_k,
            'relevant_chunks_found': relevant_found,
            'total_ground_truth_chunks': len(ground_truth),
            'total_retrieved_chunks': len(original_top),
            'ndcg_at_k': ndcg_val,
            'mrr': mrr_val,
            'hit_rate': hit_rate_val,
            'context_sensitivity_score': ctx_sensitivity_score,
            'context_sensitivity_justification': ctx_sensitivity_justification,
            'noise_metrics': {
                'noise_rate': noise_rate,
                'signal_to_noise_ratio': snr,
                'noise_distribution': noise_type_counts,
                'noise_distribution_pct': noise_type_pct,
                'total_noise_chunks': total_noise,
                'total_signal_chunks': total_signal,
            },
        },
        'retrieved_chunks': original_top,
        'retrieved_chunks_analysis': retrieved_chunks_analysis,
        'context': context_str,
        'chunks_with_scores': chunks_with_scores,
    }


def _compute_delta_summary(metrics_a, metrics_b):
    """Compute metric-by-metric deltas between two configs."""
    # Metrics where higher is better
    higher_better = [
        'recall_at_k', 'precision_at_k', 'ndcg_at_k', 'mrr', 'hit_rate',
        'context_sensitivity_score',
        'faithfulness_rate', 'precision', 'recall', 'f1_score',
    ]
    # Metrics where lower is better
    lower_better = ['hallucination_rate', 'extrapolated_rate']

    all_keys = set()
    if metrics_a:
        all_keys.update(k for k, v in metrics_a.items() if isinstance(v, (int, float)) and v is not None)
    if metrics_b:
        all_keys.update(k for k, v in metrics_b.items() if isinstance(v, (int, float)) and v is not None)

    deltas = []
    for key in sorted(all_keys):
        a_val = metrics_a.get(key) if metrics_a else None
        b_val = metrics_b.get(key) if metrics_b else None

        if a_val is None or b_val is None or not isinstance(a_val, (int, float)) or not isinstance(b_val, (int, float)):
            continue

        delta = round(a_val - b_val, 4)
        if key in higher_better:
            winner = "config_a" if delta > 0.001 else ("config_b" if delta < -0.001 else "tie")
        elif key in lower_better:
            winner = "config_a" if delta < -0.001 else ("config_b" if delta > 0.001 else "tie")
        else:
            winner = "tie"

        deltas.append({
            'metric': key,
            'config_a_value': round(a_val, 4) if isinstance(a_val, float) else a_val,
            'config_b_value': round(b_val, 4) if isinstance(b_val, float) else b_val,
            'delta': delta,
            'winner': winner,
        })

    return deltas


@router.post(
    "/run-comparison",
    summary="Run A/B comparison of two RAG configurations",
)
@limiter.limit("10/minute")
async def run_ab_comparison(request: Request, ab_request: ABTestRequest, current_user: dict = Depends(get_current_user)):
    """Run two RAG configs side-by-side and stream progress as SSE."""

    async def event_stream():
        try:
            q = ab_request.query.strip()
            if not q:
                yield f"data: {json.dumps({'step':'error','message':'Query cannot be empty'})}\n\n"
                return

            yield f"data: {json.dumps({'step':'start','message':'Starting A/B comparison'})}\n\n"
            await asyncio.sleep(0.05)

            cost_tracker_a = CostTracker()
            cost_tracker_b = CostTracker()

            # ── Config A: Retrieval ─────────────────────────────────────
            yield f"data: {json.dumps({'step':'config_a_retrieval_start','message':f'Running retrieval for {ab_request.config_a.label}'})}\n\n"
            try:
                result_a = await _run_retrieval_pipeline(ab_request.config_a, q, cost_tracker_a)
                yield f"data: {json.dumps({'step':'config_a_retrieval_done','message':f'{ab_request.config_a.label} retrieval complete','recall':result_a['retrieval_metrics']['recall_at_k'],'precision':result_a['retrieval_metrics']['precision_at_k']})}\n\n"
            except Exception as e:
                logger.error(f"Config A retrieval failed: {e}", exc_info=True)
                yield f"data: {json.dumps({'step':'config_a_error','message':f'{ab_request.config_a.label} retrieval failed: {str(e)}'})}\n\n"
                result_a = None
            await asyncio.sleep(0.05)

            # ── Config B: Retrieval ─────────────────────────────────────
            yield f"data: {json.dumps({'step':'config_b_retrieval_start','message':f'Running retrieval for {ab_request.config_b.label}'})}\n\n"
            try:
                result_b = await _run_retrieval_pipeline(ab_request.config_b, q, cost_tracker_b)
                yield f"data: {json.dumps({'step':'config_b_retrieval_done','message':f'{ab_request.config_b.label} retrieval complete','recall':result_b['retrieval_metrics']['recall_at_k'],'precision':result_b['retrieval_metrics']['precision_at_k']})}\n\n"
            except Exception as e:
                logger.error(f"Config B retrieval failed: {e}", exc_info=True)
                yield f"data: {json.dumps({'step':'config_b_error','message':f'{ab_request.config_b.label} retrieval failed: {str(e)}'})}\n\n"
                result_b = None
            await asyncio.sleep(0.05)

            gen_a = None
            gen_b = None

            # ── Generation evaluation (optional) ────────────────────────
            if ab_request.run_generation:
                # Config A generation
                if result_a:
                    yield f"data: {json.dumps({'step':'config_a_generation_start','message':f'Running generation eval for {ab_request.config_a.label}'})}\n\n"
                    try:
                        answer_a, ctx_a = await _get_answer_for_config(ab_request.config_a, q)
                        context_a = ctx_a or result_a.get('context', '')
                        if answer_a:
                            gen_a = generation_evaluation_service.evaluate_faithfulness(q, context_a, answer_a)
                            yield f"data: {json.dumps({'step':'config_a_generation_done','message':f'{ab_request.config_a.label} generation eval complete'})}\n\n"
                        else:
                            yield f"data: {json.dumps({'step':'config_a_generation_skip','message':f'{ab_request.config_a.label}: no answer from RAG source'})}\n\n"
                    except Exception as e:
                        logger.error(f"Config A generation failed: {e}", exc_info=True)
                        yield f"data: {json.dumps({'step':'config_a_generation_error','message':str(e)})}\n\n"
                await asyncio.sleep(0.05)

                # Config B generation
                if result_b:
                    yield f"data: {json.dumps({'step':'config_b_generation_start','message':f'Running generation eval for {ab_request.config_b.label}'})}\n\n"
                    try:
                        answer_b, ctx_b = await _get_answer_for_config(ab_request.config_b, q)
                        context_b = ctx_b or result_b.get('context', '')
                        if answer_b:
                            gen_b = generation_evaluation_service.evaluate_faithfulness(q, context_b, answer_b)
                            yield f"data: {json.dumps({'step':'config_b_generation_done','message':f'{ab_request.config_b.label} generation eval complete'})}\n\n"
                        else:
                            yield f"data: {json.dumps({'step':'config_b_generation_skip','message':f'{ab_request.config_b.label}: no answer from RAG source'})}\n\n"
                    except Exception as e:
                        logger.error(f"Config B generation failed: {e}", exc_info=True)
                        yield f"data: {json.dumps({'step':'config_b_generation_error','message':str(e)})}\n\n"
                await asyncio.sleep(0.05)

            # ── Build response ──────────────────────────────────────────
            config_a_out = None
            config_b_out = None

            if result_a:
                config_a_out = {
                    'config': ab_request.config_a.model_dump(),
                    'retrieval_metrics': result_a['retrieval_metrics'],
                    'generation_metrics': gen_a.get('aggregate_metrics') if gen_a and gen_a.get('status') == 'success' else None,
                    'sentence_evaluations': gen_a.get('sentence_evaluations') if gen_a and gen_a.get('status') == 'success' else None,
                    'retrieved_chunks': result_a['retrieved_chunks'],
                    'retrieved_chunks_analysis': result_a['retrieved_chunks_analysis'],
                    'llm_answer': answer_a if ab_request.run_generation and gen_a else None,
                    'context': result_a['context'],
                    'cost_estimate': cost_tracker_a.get_summary(),
                }

            if result_b:
                config_b_out = {
                    'config': ab_request.config_b.model_dump(),
                    'retrieval_metrics': result_b['retrieval_metrics'],
                    'generation_metrics': gen_b.get('aggregate_metrics') if gen_b and gen_b.get('status') == 'success' else None,
                    'sentence_evaluations': gen_b.get('sentence_evaluations') if gen_b and gen_b.get('status') == 'success' else None,
                    'retrieved_chunks': result_b['retrieved_chunks'],
                    'retrieved_chunks_analysis': result_b['retrieved_chunks_analysis'],
                    'llm_answer': answer_b if ab_request.run_generation and gen_b else None,
                    'context': result_b['context'],
                    'cost_estimate': cost_tracker_b.get_summary(),
                }

            # Compute deltas across both retrieval and generation metrics
            all_metrics_a = {}
            all_metrics_b = {}
            if config_a_out and config_a_out.get('retrieval_metrics'):
                all_metrics_a.update(config_a_out['retrieval_metrics'])
            if config_a_out and config_a_out.get('generation_metrics'):
                all_metrics_a.update(config_a_out['generation_metrics'])
            if config_b_out and config_b_out.get('retrieval_metrics'):
                all_metrics_b.update(config_b_out['retrieval_metrics'])
            if config_b_out and config_b_out.get('generation_metrics'):
                all_metrics_b.update(config_b_out['generation_metrics'])

            delta_summary = _compute_delta_summary(all_metrics_a, all_metrics_b)

            # Merge cost trackers
            merged_cost = CostTracker()
            merged_cost.calls = cost_tracker_a.calls + cost_tracker_b.calls

            final_result = {
                'status': 'success',
                'query': q,
                'config_a_result': config_a_out,
                'config_b_result': config_b_out,
                'delta_summary': delta_summary,
                'total_cost_estimate': merged_cost.get_summary(),
            }

            yield f"data: {json.dumps({'step':'done','message':'A/B comparison complete','result':final_result})}\n\n"

        except Exception as e:
            logger.error(f"A/B comparison error: {e}", exc_info=True)
            yield f"data: {json.dumps({'step':'error','message':str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
