from fastapi import APIRouter, Depends, HTTPException, status, Request
from app.schemas.retrieval_evaluation import (
    RetrievalEvaluationRequest, 
    RetrievalEvaluationResponse,
    SaveRetrievalEvaluationRequest,
    SaveRetrievalEvaluationResponse
)
from app.services.retrieval_evaluation_service import retrieval_evaluation_service
from app.utils.cost_estimator import CostTracker
from app.services.local_rag_service import local_rag_service
from app.middleware.rate_limiter import limiter
from app.core.security import get_current_user
from app.database.evaluation_report_repository import evaluation_report_repository
from datetime import datetime, timezone
import logging
from pydantic import BaseModel
from app.schemas.retrieval_evaluation import QueryVariation
from fastapi.responses import StreamingResponse
import json
import asyncio
from collections import Counter
from app.utils.helpers import simple_retrieve, dedupe_preserve_order, heuristic_verify_chunk, heuristic_classify_noise
from app.utils.corpus_retriever import retrieve_from_corpus
from app.scripts.bioragent_answers import scrape_answer
from app.scripts.hybrid_rag_client import get_hybrid_rag_chunks, get_hybrid_rag_answer, scrape_hybrid_rag_queries
from app.scripts import bioragent_scrape

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/evaluate-retrieval",
    response_model=RetrievalEvaluationResponse,
    summary="Evaluate RAG Retrieval Quality",
    description="""
    Evaluates the retrieval quality of a RAG system using pseudo-ground truth methodology.
    
    Process:
    1. Generate 10-15 query variations using LLM
    2. Build pseudo-ground truth collection from retrieved chunks
    3. Verify chunk relevance using LLM-as-a-judge
    4. Calculate Recall@K and Precision@K metrics
    
    Metrics:
    - Recall@K: Proportion of relevant information captured
    - Precision@K: Proportion of retrieved chunks that are relevant
    """
)
@limiter.limit("100/minute")
async def evaluate_retrieval(
    request: Request,
    evaluation_request: RetrievalEvaluationRequest,
    current_user: dict = Depends(get_current_user),
) -> RetrievalEvaluationResponse:
    """
    Evaluate retrieval quality of RAG system
    
    Args:
        request: FastAPI request object (for rate limiting)
        evaluation_request: Retrieval evaluation parameters
        
    Returns:
        RetrievalEvaluationResponse with metrics and analysis
    """
    try:
        logger.info(f"Received retrieval evaluation request for query: {evaluation_request.query[:50]}...")
        
        # Validate input
        if not evaluation_request.query.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Query cannot be empty"
            )
        
        if not evaluation_request.context.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Context cannot be empty"
            )
        
        # Perform evaluation
        result = await retrieval_evaluation_service.evaluate_retrieval(evaluation_request)
        
        if result.status == "error":
            logger.error(f"Retrieval evaluation failed: {result.error}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Evaluation failed: {result.error}"
            )
        
        logger.info(f"Retrieval evaluation completed successfully")
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in retrieval evaluation endpoint: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An unexpected error occurred: {str(e)}"
        )


@router.post("/save", response_model=SaveRetrievalEvaluationResponse, status_code=status.HTTP_201_CREATED)
async def save_retrieval_evaluation_report(
    save_request: SaveRetrievalEvaluationRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Save a Retrieval evaluation report for later viewing.
    
    Requires authentication. Saves the complete retrieval evaluation including:
    - Original query
    - Metrics (Recall@K, Precision@K, NDCG, Hit Rate, Noise Detection)
    - Ground truth collection and retrieved chunks analysis
    - Query variations used
    - User metadata (name, tags, notes)
    """
    try:
        logger.info(f"Saving Retrieval evaluation report for user {current_user['user_id']}")
        
        # Prepare report data
        report_data = {
            "user_id": current_user["user_id"],
            "report_name": save_request.report_name,
            "query": save_request.query,
            "metrics": save_request.metrics,
            "ground_truth_collection": save_request.ground_truth_collection,
            "retrieved_chunks_analysis": save_request.retrieved_chunks_analysis,
            "query_variations": save_request.query_variations or {},
            "tags": save_request.tags or [],
            "notes": save_request.notes or "",
            "created_at": datetime.now(timezone.utc),
            "report_type": "retrieval_evaluation"
        }
        
        # Save to database
        report_id = evaluation_report_repository.save_report(report_data)
        
        logger.info("Retrieval evaluation report saved successfully.")
        
        return SaveRetrievalEvaluationResponse(
            report_id=report_id,
            message="Report saved successfully",
            created_at=report_data["created_at"]
        )
        
    except RuntimeError as e:
        logger.error(f"Database error saving Retrieval evaluation report: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Error saving Retrieval evaluation report: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save report"
        )


class QueryExpansionRequest(BaseModel):
    query: str
    # `count` is number of variations to generate (excluding the original)
    count: int = 4


@router.post(
    "/generate-variations",
    response_model=QueryVariation,
    summary="Generate query variations using LLM",
)
@limiter.limit("60/minute")
async def generate_variations(request: Request, payload: QueryExpansionRequest, current_user: dict = Depends(get_current_user)):
    """Generate query variations (returns up to `count` variations including original)."""
    try:
        if not payload.query or not payload.query.strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Query cannot be empty")

        # Use the existing service method to generate variations
        generated = await retrieval_evaluation_service._generate_query_variations(payload.query)

        # Build final list: include original as the first element, then trim to requested count+1
        final_variations = [generated.original_query] + generated.variations
        # Keep original + `count` variations
        final_variations = final_variations[: (1 + max(0, payload.count)) ]

        return QueryVariation(original_query=payload.query, variations=final_variations)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating query variations: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to generate query variations")



@router.post(
    "/run-benchmark",
    summary="Run full retrieval benchmark and stream progress",
)
@limiter.limit("30/minute")
async def run_benchmark(request: Request, evaluation_request: RetrievalEvaluationRequest, current_user: dict = Depends(get_current_user)):
    """Run full retrieval-accuracy algorithm and stream progress back as SSE.

    Uses simple heuristics for retrieval and verification (no LLM judge).
    Expects `evaluation_request.context` to contain candidate chunks separated by newlines.
    """
    async def event_stream():
        try:
            # Step 0: validate
            q = evaluation_request.query.strip()
            if not q:
                yield f"data: {json.dumps({'step':'error','message':'Query cannot be empty'})}\n\n"
                return

            yield f"data: {json.dumps({'step':'start','message':'Starting benchmark'})}\n\n"
            await asyncio.sleep(0.05)

            cost_tracker = CostTracker()

            # Step 1: generate variations
            yield f"data: {json.dumps({'step':'variations_start','message':'Generating query variations (LLM)'} )}\n\n"
            variations_obj = await retrieval_evaluation_service._generate_query_variations(q, cost_tracker=cost_tracker)
            variations = [variations_obj.original_query] + variations_obj.variations
            # limit to original + requested (default count enforced elsewhere)
            variations = variations[:5]
            yield f"data: {json.dumps({'step':'variations_done','message':'Variations generated','count':len(variations)})}\n\n"
            await asyncio.sleep(0.05)

            # Step 2: retrieve for each variation either via provided context or BioRAGent
            yield f"data: {json.dumps({'step':'retrieval_start','message':'Running retrieval for each variation'})}\n\n"
            provided_raw = (evaluation_request.context or "").strip()
            all_found = []
            per_variation_found = {}

            if provided_raw:
                # use provided chunks
                provided = [c.strip() for c in provided_raw.split('\n') if c.strip()]
                for i, var in enumerate(variations, 1):
                    found = simple_retrieve(provided, var, top_k=50)
                    per_variation_found[var] = found
                    all_found.extend(found)
                    yield f"data: {json.dumps({'step':'retrieval_progress','message':f'Processed variation {i}/{len(variations)}','found_for_variation':len(found)})}\n\n"
                    await asyncio.sleep(0.02)
            else:
                # call appropriate scraper based on rag_source
                rag_source = evaluation_request.rag_source or "hybrid"
                
                # Determine which scraper to use
                if rag_source == "bioragent":
                    scrape_msg = "No context provided; retrieving via BioRAGent for each variation"
                    is_local_rag = False
                elif rag_source == "hybrid":
                    scrape_msg = "No context provided; retrieving via Hybrid RAG for each variation"
                    is_local_rag = False
                else:
                    # Treat as local RAG ID
                    rag_config = local_rag_service.get_local_rag(rag_source)
                    if not rag_config:
                        err_msg = f'Local RAG "{rag_source}" not found'
                        yield f"data: {json.dumps({'step':'error','message': err_msg})}\n\n"
                        return
                    scrape_msg = f"No context provided; retrieving via local RAG '{rag_source}' for each variation"
                    is_local_rag = True
                
                yield f"data: {json.dumps({'step':'scrape_start','message':scrape_msg})}\n\n"
                try:
                    if rag_source == "bioragent":
                        scrape_map = bioragent_scrape.scrape_queries(variations)
                    elif rag_source == "hybrid":
                        scrape_map = scrape_hybrid_rag_queries(variations)
                    else:
                        # Local RAG
                        scrape_map = local_rag_service.scrape_local_rag_queries(rag_source, variations)
                except Exception as e:
                    logger.error(f"Scraper failed: {e}", exc_info=True)
                    yield f"data: {json.dumps({'step':'error','message':f'Scraper failed: {str(e)}'})}\n\n"
                    return

                # collect results
                for i, var in enumerate(variations, 1):
                    found = scrape_map.get(var, [])
                    per_variation_found[var] = found
                    all_found.extend(found)
                    yield f"data: {json.dumps({'step':'retrieval_progress','message':f'Scraped variation {i}/{len(variations)}','found_for_variation':len(found)})}\n\n"
                    await asyncio.sleep(0.02)

            # Expand the candidate pool with BM25 hits over an independent
            # corpus, if one was supplied. Corpus-only candidates are what
            # surface systemic misses by the RAG under test.
            corpus_chunks = retrieval_evaluation_service._prepare_corpus_chunks(evaluation_request.corpus_source)
            corpus_origin = set()
            if corpus_chunks:
                try:
                    corpus_hits = retrieve_from_corpus(corpus_chunks, variations, top_k_per_query=10)
                    new_from_corpus = [c for c in corpus_hits if c not in all_found]
                    all_found.extend(new_from_corpus)
                    corpus_origin = set(corpus_hits)
                    yield f"data: {json.dumps({'step':'corpus_expand','message':f'Added {len(new_from_corpus)} candidates from independent corpus','corpus_candidates':len(corpus_hits)})}\n\n"
                    await asyncio.sleep(0.02)
                except Exception as e:
                    logger.warning(f"Corpus retrieval failed: {e}")

            # dedupe
            unique_chunks = dedupe_preserve_order(all_found)
            yield f"data: {json.dumps({'step':'dedupe_done','message':'Collected unique chunks','unique_count':len(unique_chunks)})}\n\n"
            await asyncio.sleep(0.05)

            # Step 3: verify candidates with the LLM judge. We batch to keep
            # individual prompts under token limits and stream progress
            # between batches so the SSE consumer stays responsive.
            yield f"data: {json.dumps({'step':'verify_start','message':'Verifying candidate chunks with LLM judge'})}\n\n"
            ground_truth = []
            verification_map = {}
            noise_map = {}
            BATCH_SIZE = 20
            for batch_start in range(0, len(unique_chunks), BATCH_SIZE):
                batch = unique_chunks[batch_start:batch_start + BATCH_SIZE]
                try:
                    batch_results = await retrieval_evaluation_service._verify_chunks_batch(
                        query=q,
                        chunks=batch,
                        cost_tracker=cost_tracker,
                    )
                except Exception as ve:
                    logger.warning(f"LLM batch verification failed, falling back to heuristic: {ve}")
                    batch_results = {}
                    for c in batch:
                        is_rel, just = heuristic_verify_chunk(q, c)
                        n_type, n_just = heuristic_classify_noise(q, c) if not is_rel else (None, None)
                        batch_results[c] = (is_rel, just, n_type, n_just)
                verification_map.update(batch_results)
                yield f"data: {json.dumps({'step':'verify_progress','message':f'Verified {min(batch_start + BATCH_SIZE, len(unique_chunks))}/{len(unique_chunks)} chunks'})}\n\n"
                await asyncio.sleep(0.01)

            rag_origin_chunks = {c for lst in per_variation_found.values() for c in lst}

            # Absorb corpus-only candidates that are substrings of a RAG chunk
            # (e.g. a single sentence from a retrieved paragraph). Without this,
            # the same information gets counted twice: once as a RAG hit and
            # once as a "missed by RAG" corpus hit, inflating the denominator
            # and producing misleading coverage warnings.
            relevant_now = [c for c, (r, *_rest) in verification_map.items() if r]
            rag_relevant = [c for c in relevant_now if c in rag_origin_chunks]
            absorbed_corpus: set = set()
            def _norm(t: str) -> str:
                return " ".join(t.lower().split())
            for c in relevant_now:
                if c in rag_origin_chunks:
                    continue
                if c not in corpus_origin:
                    continue
                c_norm = _norm(c)
                if len(c_norm) < 20:
                    continue
                for parent in rag_relevant:
                    if parent == c:
                        continue
                    p_norm = _norm(parent)
                    if c_norm in p_norm or p_norm in c_norm:
                        absorbed_corpus.add(c)
                        break

            for chunk, (is_rel, justification, n_type, n_just) in verification_map.items():
                if is_rel:
                    if chunk in absorbed_corpus:
                        continue
                    from_rag = chunk in rag_origin_chunks
                    from_corpus = chunk in corpus_origin
                    if from_rag and from_corpus:
                        origin = 'both'
                    elif from_corpus:
                        origin = 'corpus'
                    else:
                        origin = 'rag'
                    ground_truth.append({
                        'chunk_text': chunk,
                        'relevance_score': 1.0,
                        'llm_verification': True,
                        'verification_justification': justification,
                        'origin': origin,
                    })
                else:
                    noise_map[chunk] = (n_type or "off_topic", n_just or justification)

            yield f"data: {json.dumps({'step':'verify_done','message':'Verification complete','ground_truth_size':len(ground_truth)})}\n\n"
            await asyncio.sleep(0.05)

            # Compute noise metrics for the benchmark
            total_evaluated = len(unique_chunks)
            total_noise = len(noise_map)
            total_signal = total_evaluated - total_noise
            noise_rate = round(total_noise / total_evaluated, 4) if total_evaluated > 0 else 0.0
            snr = round(total_signal / total_noise, 2) if total_noise > 0 else 99.0
            noise_type_counts = dict(Counter(nt for nt, _ in noise_map.values()))
            noise_type_pct = {k: round(v / total_noise * 100, 1) for k, v in noise_type_counts.items()} if total_noise > 0 else {}
            benchmark_noise_metrics = {
                'noise_rate': noise_rate,
                'signal_to_noise_ratio': snr,
                'noise_distribution': noise_type_counts,
                'noise_distribution_pct': noise_type_pct,
                'total_noise_chunks': total_noise,
                'total_signal_chunks': total_signal,
            }
            yield f"data: {json.dumps({'step':'noise_analysis_done','message':f'Noise analysis complete: {total_noise} noise chunks found','noise_rate':noise_rate})}\n\n"
            await asyncio.sleep(0.05)

            # Step 4: evaluate original query top-K.
            # If the caller supplied chunks_with_scores, those already reflect
            # the RAG-under-test's own ranking — use them verbatim. Otherwise
            # fall back to the keyword-overlap ranker and emit a warning so
            # the consumer knows the baseline is heuristic.
            top_k = evaluation_request.k or 10
            chunks_with_scores = evaluation_request.chunks_with_scores or []
            baseline_is_heuristic = False

            if chunks_with_scores:
                original_top = [
                    sc.get("chunk", "") for sc in chunks_with_scores if sc.get("chunk")
                ][:top_k]
            else:
                baseline_is_heuristic = True
                if provided_raw:
                    collection_for_evaluation = [c.strip() for c in provided_raw.split('\n') if c.strip()]
                else:
                    collection_for_evaluation = unique_chunks
                original_top = simple_retrieve(collection_for_evaluation, q, top_k=top_k)
                yield f"data: {json.dumps({'step':'baseline_warning','message':'No chunks_with_scores provided; using keyword-overlap baseline for top-K'})}\n\n"

            relevant_found = sum(1 for c in original_top if any(gt['chunk_text'] == c for gt in ground_truth))
            recall = (relevant_found / len(ground_truth)) if ground_truth else 0.0
            precision = (relevant_found / len(original_top)) if original_top else 0.0

            # ── Score-based metrics (NDCG, MRR, Hit Rate) ────────────────────
            # Ground-truth text set for fast lookup.
            ground_texts = {gt['chunk_text'] for gt in ground_truth}

            ndcg_val: float | None = None
            mrr_val: float | None = None
            hit_rate_val: float | None = None

            if chunks_with_scores:
                # Build binary relevance list in retrieval rank order
                relevance_labels = []
                for scored_chunk in chunks_with_scores:
                    chunk_text = scored_chunk.get("chunk", "")
                    # Fuzzy match: strip & check exact, then substring
                    is_relevant = (
                        chunk_text in ground_texts
                        or any(chunk_text.strip() == gt.strip() for gt in ground_texts)
                    )
                    relevance_labels.append(1.0 if is_relevant else 0.0)

                ndcg_val = retrieval_evaluation_service.compute_ndcg(relevance_labels, top_k)
                mrr_val = retrieval_evaluation_service.compute_mrr(relevance_labels)
                hit_rate_val = retrieval_evaluation_service.compute_hit_rate(relevance_labels)

                yield f"data: {json.dumps({'step':'scoring','message':'Computing NDCG/MRR/HitRate from scored chunks'})}\n\n"
                await asyncio.sleep(0.03)

            # Per-variation metrics: precision and retrieved counts
            per_variation_metrics = []
            for var in variations:
                found_list = per_variation_found.get(var, [])
                retrieved_count = len(found_list)
                relevant_in_retrieved = sum(1 for c in found_list if c in ground_texts)
                var_precision = (relevant_in_retrieved / retrieved_count) if retrieved_count > 0 else 0.0
                per_variation_metrics.append({
                    'query': var,
                    'retrieved_count': retrieved_count,
                    'relevant_in_retrieved': relevant_in_retrieved,
                    'precision': round(var_precision, 4),
                    # include the actual retrieved chunks so the frontend can display them
                    'retrieved': found_list
                })

            # Build per-chunk analysis with noise classification for retrieved top-K
            retrieved_chunks_analysis = []
            for idx, chunk in enumerate(original_top, 1):
                is_rel = chunk in ground_texts
                entry = {
                    'chunk_number': idx,
                    'chunk_text': chunk,
                    'is_relevant': is_rel,
                    'in_ground_truth': is_rel,
                    'status': 'Relevant' if is_rel else 'Not in ground truth',
                    'noise_type': None,
                    'noise_justification': None,
                }
                if not is_rel and chunk in noise_map:
                    entry['noise_type'] = noise_map[chunk][0]
                    entry['noise_justification'] = noise_map[chunk][1]
                retrieved_chunks_analysis.append(entry)

            coverage_warnings: list[str] = []
            rag_src = evaluation_request.rag_source
            if not rag_src and not corpus_chunks:
                coverage_warnings.append(
                    "recall_bounded_by_input: no rag_source or corpus_source was supplied, "
                    "so Recall@K is mechanically inflated."
                )
            elif not corpus_chunks:
                coverage_warnings.append(
                    "recall_bounded_by_rag: ground truth was built exclusively from the RAG "
                    "under test; supply corpus_source to detect systemic retrieval misses."
                )
            corpus_only_count = sum(1 for gt in ground_truth if gt.get('origin') == 'corpus')
            if corpus_only_count > 0:
                coverage_warnings.append(
                    f"coverage_gap_detected: {corpus_only_count} ground-truth chunk(s) "
                    "came only from the independent corpus — the RAG missed them."
                )
            if baseline_is_heuristic:
                coverage_warnings.append(
                    "baseline_is_heuristic: top-K was computed by keyword-overlap because "
                    "chunks_with_scores was not provided."
                )

            result = {
                'status': 'success',
                'metrics': {
                    'recall_at_k': round(recall, 4),
                    'precision_at_k': round(precision, 4),
                    'k': top_k,
                    'relevant_chunks_found': relevant_found,
                    'total_ground_truth_chunks': len(ground_truth),
                    'total_retrieved_chunks': len(original_top),
                    # Score-based metrics — present only when chunks_with_scores were supplied
                    'ndcg_at_k': ndcg_val,
                    'mrr': mrr_val,
                    'hit_rate': hit_rate_val,
                    # Noise detection metrics
                    'noise_metrics': benchmark_noise_metrics,
                },
                'query_variations': variations,
                'ground_truth_collection': ground_truth,
                'retrieved_top_k': original_top,
                'retrieved_chunks_analysis': retrieved_chunks_analysis,
                'per_variation_metrics': per_variation_metrics,
                'cost_estimate': cost_tracker.get_summary(),
                'coverage_warnings': coverage_warnings or None,
            }

            yield f"data: {json.dumps({'step':'done','message':'Benchmark complete','result':result})}\n\n"

        except Exception as e:
            logger.error(f"Error in run_benchmark stream: {e}", exc_info=True)
            yield f"data: {json.dumps({'step':'error','message':str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


class BioRAGentAnswerRequest(BaseModel):
    query: str


@router.post("/get-bioragent-answer")
@limiter.limit("30/minute")
async def get_bioragent_answer(request: Request, req: BioRAGentAnswerRequest, current_user: dict = Depends(get_current_user)):
    """Get the LLM-generated answer from BioRAGent for a query.
    
    Args:
        req: Request containing the query
        
    Returns:
        JSON with answer text or error message
    """
    try:
        if not req.query.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Query cannot be empty"
            )
        
        logger.info(f"Fetching BioRAGent answer for query: {req.query[:50]}...")
        
        # Scrape the answer from BioRAGent
        answer = await asyncio.to_thread(scrape_answer, req.query.strip())
        
        if answer is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve answer from BioRAGent. Please try again."
            )
        
        logger.info("Successfully retrieved BioRAGent answer")
        return {"status": "success", "answer": answer}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching BioRAGent answer: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching answer: {str(e)}"
        )


# ── Hybrid RAG Endpoints ──────────────────────────────────────────────────────

class HybridRAGRequest(BaseModel):
    query: str
    top_k: int = 5
    alpha: float = 0.6


@router.post("/get-hybrid-rag-chunks")
@limiter.limit("30/minute")
async def get_hybrid_rag_chunks_endpoint(request: Request, req: HybridRAGRequest, current_user: dict = Depends(get_current_user)):
    """Retrieve chunks from the local hybrid RAG API (BM25 + dense).

    Returns context string and per-chunk scores (combined, bm25, dense).
    Use the returned context with POST /api/v1/retrieval/evaluate-retrieval.
    """
    try:
        if not req.query.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Query cannot be empty"
            )

        logger.info(f"Fetching Hybrid RAG chunks for: {req.query[:50]}...")
        result = await asyncio.to_thread(
            get_hybrid_rag_chunks, req.query.strip(), req.top_k, req.alpha
        )

        if result["error"]:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=result["error"]
            )

        logger.info(f"Hybrid RAG returned {len(result['chunks'])} chunks")
        return {
            "status": "success",
            "query": req.query,
            "context": result["context"],
            "chunks": result["chunks"],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching Hybrid RAG chunks: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching Hybrid RAG chunks: {str(e)}"
        )


@router.post("/get-hybrid-rag-answer")
@limiter.limit("30/minute")
async def get_hybrid_rag_answer_endpoint(request: Request, req: HybridRAGRequest, current_user: dict = Depends(get_current_user)):
    """Query the local hybrid RAG end-to-end and return query, context, and answer.

    The three returned fields (query, context, llm_output) map directly to
    POST /api/v1/rag/evaluate for faithfulness evaluation.
    """
    try:
        if not req.query.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Query cannot be empty"
            )

        logger.info(f"Querying Hybrid RAG for: {req.query[:50]}...")
        result = await asyncio.to_thread(
            get_hybrid_rag_answer, req.query.strip(), req.top_k, req.alpha
        )

        if result["error"]:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=result["error"]
            )

        answer = result["answer"]
        if not answer or not answer.strip():
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Hybrid RAG returned an empty answer. The LLM may have blocked the response (safety filter) or the model failed. Check that your RAG's Gemini API key is valid and the document is loaded."
            )

        logger.info("Hybrid RAG answer retrieved successfully")
        return {
            "status": "success",
            # These three fields feed directly into POST /api/v1/rag/evaluate
            "query": req.query,
            "context": result["context"],
            "llm_output": answer,
            # Bonus: raw chunk scores for retrieval evaluation
            "chunks": result["chunks"],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error querying Hybrid RAG: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error querying Hybrid RAG: {str(e)}"
        )


# ── Local RAG Endpoints ──────────────────────────────────────────────────────

class LocalRAGRequest(BaseModel):
    query: str
    rag_id: str
    top_k: int = 5
    alpha: float = 0.6


@router.post("/get-local-rag-chunks")
@limiter.limit("30/minute")
async def get_local_rag_chunks_endpoint(request: Request, req: LocalRAGRequest, current_user: dict = Depends(get_current_user)):
    """Retrieve chunks from a registered local RAG API.

    Returns context string and per-chunk data.
    Use the returned context with POST /api/v1/retrieval/evaluate-retrieval.
    """
    try:
        if not req.query.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Query cannot be empty"
            )

        if not req.rag_id.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="RAG ID cannot be empty"
            )

        logger.info(f"Fetching chunks from local RAG '{req.rag_id}' for: {req.query[:50]}...")
        result = local_rag_service.get_local_rag_chunks(
            req.rag_id, req.query.strip(), req.top_k, req.alpha
        )

        if result["error"]:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=result["error"]
            )

        logger.info(f"Local RAG '{req.rag_id}' returned {len(result['chunks'])} chunks")
        return {
            "status": "success",
            "query": req.query,
            "rag_id": req.rag_id,
            "context": result["context"],
            "chunks": result["chunks"],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching chunks from local RAG: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching chunks: {str(e)}"
        )


@router.post("/get-local-rag-answer")
@limiter.limit("30/minute")
async def get_local_rag_answer_endpoint(request: Request, req: LocalRAGRequest, current_user: dict = Depends(get_current_user)):
    """Query a registered local RAG end-to-end and return query, context, and answer.

    The three returned fields (query, context, llm_output) map directly to
    POST /api/v1/rag/evaluate for faithfulness evaluation.
    """
    try:
        if not req.query.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Query cannot be empty"
            )

        if not req.rag_id.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="RAG ID cannot be empty"
            )

        logger.info(f"Querying local RAG '{req.rag_id}' for: {req.query[:50]}...")
        result = local_rag_service.get_local_rag_answer(
            req.rag_id, req.query.strip(), req.top_k, req.alpha
        )

        if result["error"]:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=result["error"]
            )

        answer = result["answer"]
        if not answer or not answer.strip():
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Local RAG '{req.rag_id}' returned an empty answer."
            )

        logger.info(f"Local RAG '{req.rag_id}' answer retrieved successfully")
        return {
            "status": "success",
            "query": req.query,
            "rag_id": req.rag_id,
            "context": result["context"],
            "llm_output": answer,
            "chunks": result["chunks"],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error querying local RAG: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error querying local RAG: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Error fetching Hybrid RAG chunks: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching Hybrid RAG chunks: {str(e)}"
        )


@router.post("/get-hybrid-rag-answer")
@limiter.limit("30/minute")
async def get_hybrid_rag_answer_endpoint(request: Request, req: HybridRAGRequest, current_user: dict = Depends(get_current_user)):
    """Query the local hybrid RAG end-to-end and return query, context, and answer.

    The three returned fields (query, context, llm_output) map directly to
    POST /api/v1/rag/evaluate for faithfulness evaluation.
    """
    try:
        if not req.query.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Query cannot be empty"
            )

        logger.info(f"Querying Hybrid RAG for: {req.query[:50]}...")
        result = await asyncio.to_thread(
            get_hybrid_rag_answer, req.query.strip(), req.top_k, req.alpha
        )

        if result["error"]:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=result["error"]
            )

        answer = result["answer"]
        if not answer or not answer.strip():
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Hybrid RAG returned an empty answer. The LLM may have blocked the response (safety filter) or the model failed. Check that your RAG's Gemini API key is valid and the document is loaded."
            )

        logger.info("Hybrid RAG answer retrieved successfully")
        return {
            "status": "success",
            # These three fields feed directly into POST /api/v1/rag/evaluate
            "query": req.query,
            "context": result["context"],
            "llm_output": answer,
            # Bonus: raw chunk scores for retrieval evaluation
            "chunks": result["chunks"],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error querying Hybrid RAG: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error querying Hybrid RAG: {str(e)}"
        )
