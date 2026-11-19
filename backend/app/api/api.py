from fastapi import APIRouter
from app.api import auth
from app.api import rag_evaluation, evaluation_reports, system_logs, retrieval_evaluation, user_management, local_rag, ab_testing, rubrics, annotations

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(rag_evaluation.router, prefix="/rag", tags=["RAG Evaluation"])
api_router.include_router(retrieval_evaluation.router, prefix="/retrieval", tags=["Retrieval Evaluation"])
api_router.include_router(local_rag.router, prefix="/local-rag", tags=["Local RAG Management"])
api_router.include_router(evaluation_reports.router, prefix="/reports", tags=["Evaluation Reports"])
api_router.include_router(system_logs.router, prefix="/admin", tags=["System Logs"])
api_router.include_router(user_management.router, prefix="/admin", tags=["User Management"])
api_router.include_router(ab_testing.router, prefix="/ab-test", tags=["A/B Testing"])
api_router.include_router(rubrics.router, prefix="/rubrics", tags=["Rubrics"])
api_router.include_router(annotations.router, prefix="/annotations", tags=["Annotations"])
