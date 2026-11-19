#!/usr/bin/env python3
"""
Test script for RAG Evaluation API
This script tests the RAG evaluation functionality without requiring a real Gemini API key.
"""

import json
import sys
import os

# Add the backend app directory to Python path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

def test_fact_decomposition():
    """Test the fact decomposition functionality"""
    print("Testing fact decomposition functionality...")
    
    from app.services.generation_evaluation_service import RAGEvaluationService
    
    # Create service instance
    service = RAGEvaluationService()
    
    # Test case: sentence with multiple independent facts
    test_text = """To declare a major in Electrical Engineering at SBASSE, students need a CGPA of 2.00 or better in the following subjects: MATH 101/MATH 101H, MATH 120/MATH 120H/MATH 121, PHY 101, PHY 104, and CS 100."""
    
    facts = service._smart_sentence_splitter(test_text)
    
    print(f"Original text: {test_text}")
    print(f"Decomposed into {len(facts)} atomic facts:")
    for i, fact in enumerate(facts, 1):
        print(f"   {i}. {fact}")
    
    return len(facts) > 0

def test_fact_decomposition_with_mixed_truth():
    """Test that facts can separate true from hallucinated claims in one sentence"""
    print("\nTesting mixed truth/hallucination detection capability...")
    
    from app.services.generation_evaluation_service import RAGEvaluationService
    
    service = RAGEvaluationService()
    
    # Sentence with both true and false information
    test_text = "John was born in 1990 in New York but he also invented the internet in 1995."
    
    facts = service._smart_sentence_splitter(test_text)
    
    print(f"Original: {test_text}")
    print(f"Decomposed into {len(facts)} facts:")
    for i, fact in enumerate(facts, 1):
        print(f"   {i}. {fact}")
    
    # Should ideally separate the birth info from the internet invention claim
    assert len(facts) >= 2, f"Expected at least 2 separate facts, got {len(facts)}"
    print("✅ Mixed truth/hallucination can be separated into independent facts")
    return True

def test_prompt_building():
    """Test the prompt building functionality"""
    print("\nTesting prompt building functionality...")
    
    from app.services.generation_evaluation_service import RAGEvaluationService
    
    service = RAGEvaluationService()
    
    test_query = "What did the fox do?"
    test_context = "A quick brown fox named Vixey jumps over the lazy dog."
    # These are now atomic facts, not sentences
    test_facts = [
        "The fox was brown.",
        "The fox jumped over the dog.",
        "The fox's name was Vixey."
    ]
    
    prompt = service.build_batch_judge_prompt(test_query, test_context, test_facts)
    
    print("Prompt generated successfully!")
    print(f"Prompt length: {len(prompt)} characters")
    # Verify prompt mentions "Atomic Claims" and facts
    assert "Atomic Claims" in prompt, "Prompt should mention Atomic Claims"
    assert "verifiable fact" in prompt, "Prompt should reference facts"
    print(f"Sample (first 300 chars): {prompt[:300]}...")
    
    return len(prompt) > 0

def test_pydantic_models():
    """Test the Pydantic models"""
    print("\nTesting Pydantic models...")
    
    from app.schemas.rag_evaluation import RAGEvaluationRequest, RAGEvaluationResponse
    
    # Test request model
    test_request = RAGEvaluationRequest(
        query="What did the fox do?",
        context="A quick brown fox named Vixey jumps over the lazy dog.",
        llm_output="The fox jumped over the dog and ran away."
    )
    
    print("RAGEvaluationRequest created successfully!")
    print(f"Query: {test_request.query}")
    print(f"Context length: {len(test_request.context)} chars")
    print(f"Output length: {len(test_request.llm_output)} chars")
    
    # Test response model (success case)
    test_response_data = {
        "status": "success",
        "aggregate_metrics": {
            "faithfulness_rate": 0.67,
            "hallucination_rate": 0.33,
            "inferred_rate": 0.0,
            "extrapolated_rate": 0.0,
            "total_sentences": 3,
            "faithful_count": 2,
            "hallucination_count": 1,
            "inferred_count": 0,
            "extrapolated_count": 0
        },
        "sentence_evaluations": [
            {
                "sentence_number": 1,
                "sentence_text": "The fox jumped over the dog.",
                "classification": "faithful",
                "justification": "Directly supported by context.",
                "supporting_chunk": "fox named Vixey jumps over the lazy dog"
            }
        ]
    }
    
    test_response = RAGEvaluationResponse(**test_response_data)
    print("RAGEvaluationResponse created successfully!")
    print(f"Status: {test_response.status}")
    
    return True

def main():
    """Main test function"""
    print("RAG Evaluation API - Fact-Based Testing")
    print("=" * 50)
    
    try:
        # Test individual components
        test1 = test_fact_decomposition()
        test2 = test_fact_decomposition_with_mixed_truth()
        test3 = test_prompt_building()  
        test4 = test_pydantic_models()

        print("\nTest Results Summary:")
        print(f"   • Fact Decomposition: {'✅ PASS' if test1 else '❌ FAIL'}")
        print(f"   • Mixed Truth Detection: {'✅ PASS' if test2 else '❌ FAIL'}")
        print(f"   • Prompt Building: {'✅ PASS' if test3 else '❌ FAIL'}")
        print(f"   • Pydantic Models: {'✅ PASS' if test4 else '❌ FAIL'}")
        
        if all([test1, test2, test3, test4]):
            print("\nAll tests passed! Fact-based RAG evaluation is ready.")
            print("\nNext steps:")
            print("   1. Add your Gemini API key to the .env file")
            print("   2. Start the FastAPI server: uvicorn app.main:app --reload")
            print("   3. Test the API endpoint: POST /api/v1/rag/evaluate")
            return True
        else:
            print("\nSome tests failed. Please check the implementation.")
            return False
            
    except Exception as e:
        print(f"\n💥 Error during testing: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)