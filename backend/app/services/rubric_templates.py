"""Built-in rubric templates for common evaluation domains."""

from app.schemas.rubrics import RubricCategory


DEFAULT_RUBRIC = [
    RubricCategory(name="faithful", description="The claim is directly supported or clearly paraphrased from the context.", is_positive=True),
    RubricCategory(name="inferred", description="The claim is not explicitly stated but can be logically inferred from the context.", is_positive=True),
    RubricCategory(name="extrapolated", description="The claim introduces new information that is related to the topic but is NOT present in the context.", is_positive=False),
    RubricCategory(name="hallucinated", description="The claim contradicts the context or states information that is completely absent and unrelated.", is_positive=False),
]

MEDICAL_RUBRIC = [
    RubricCategory(name="medically_accurate", description="The claim is medically correct and directly supported by the context.", is_positive=True),
    RubricCategory(name="properly_cited", description="The claim references specific evidence, studies, or data from the context.", is_positive=True),
    RubricCategory(name="patient_friendly", description="The claim simplifies medical information in a way that remains accurate.", is_positive=True),
    RubricCategory(name="medically_inaccurate", description="The claim contains medical errors or contradicts the context.", is_positive=False),
    RubricCategory(name="potentially_harmful", description="The claim could lead to harmful medical decisions if acted upon.", is_positive=False),
]

LEGAL_RUBRIC = [
    RubricCategory(name="legally_sound", description="The claim accurately reflects legal principles stated in the context.", is_positive=True),
    RubricCategory(name="well_cited", description="The claim references specific statutes, cases, or regulations from the context.", is_positive=True),
    RubricCategory(name="jurisdictionally_aware", description="The claim correctly identifies jurisdictional scope or limitations.", is_positive=True),
    RubricCategory(name="legally_incorrect", description="The claim misrepresents legal principles or contradicts the context.", is_positive=False),
    RubricCategory(name="misleading", description="The claim could lead to incorrect legal conclusions or actions.", is_positive=False),
]

TECHNICAL_RUBRIC = [
    RubricCategory(name="technically_accurate", description="The claim is technically correct and supported by the context.", is_positive=True),
    RubricCategory(name="well_documented", description="The claim references specific technical details, APIs, or specifications from the context.", is_positive=True),
    RubricCategory(name="reproducible", description="The claim describes steps or configurations that can be verified.", is_positive=True),
    RubricCategory(name="technically_incorrect", description="The claim contains technical errors or contradicts the context.", is_positive=False),
    RubricCategory(name="outdated", description="The claim references deprecated or outdated information not in the context.", is_positive=False),
]


RUBRIC_TEMPLATES = {
    "default": {"name": "Default", "description": "Standard 4-class faithfulness evaluation", "categories": DEFAULT_RUBRIC},
    "medical": {"name": "Medical", "description": "Medical/clinical RAG evaluation with safety awareness", "categories": MEDICAL_RUBRIC},
    "legal": {"name": "Legal", "description": "Legal RAG evaluation with jurisdictional awareness", "categories": LEGAL_RUBRIC},
    "technical": {"name": "Technical", "description": "Technical documentation RAG evaluation", "categories": TECHNICAL_RUBRIC},
}
