import json
import re
import time
from google import genai
from google.genai import types
import sys
import os

# Add parent directory to path to import from app
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.config.settings import settings

def get_keywords_generic(client, query):
    """
    Pure Generic Logic:
    1. Tries the configured Gemini API model.
    2. If API fails, falls back to simple English word extraction.
    No hardcoded topics.
    """
    print(f"\nAnalyzing topic: '{query}'...")
    
    # --- STRATEGY 1: API (The Smart Way) ---
    try:
        # Initial sleep to respect rate limits
        time.sleep(2)
        
        # Using the model from environment variables
        model_name = settings.gemini_model_name
        
        response = client.models.generate_content(
            model=model_name, 
            contents=f"List 20 distinct technical keywords and synonyms for: '{query}'. CSV format only. No intro.",
            config=types.GenerateContentConfig(
                max_output_tokens=100,
                temperature=0.0
            )
        )
        
        raw = response.text.replace("\n", ",").replace(".", "")
        keywords = [k.strip().lower() for k in raw.split(",") if len(k.strip()) > 2]
        print(f"   -> [API Success] Generated {len(keywords)} keywords using {model_name}.")
        return list(set(keywords))

    except Exception as e:
        # --- STRATEGY 2: GENERIC FALLBACK (The Safe Way) ---
        # No expert lists. Just extracts nouns/verbs from the query itself.
        print(f"   -> [API Failed] {e}")
        print("   -> [Fallback] Using generic word extraction.")
        
        q_lower = query.lower()
        
        # Standard stop words to ignore
        stop_words = {
            "what", "is", "are", "the", "most", "describe", "signs", "symptoms", 
            "of", "and", "in", "to", "a", "causes", "how", "do", "does", "explain",
            "list", "identify", "which", "could", "would", "should", "can"
        }
        
        # Regex split to get only words
        words = re.split(r'\W+', q_lower)
        return [w for w in words if w not in stop_words and len(w) > 3]

def evaluate_retrieval():
    client = genai.Client(api_key=settings.gemini_api_key)

    # 1. Load Data
    try:
        with open("rag_data.json", "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print("Error: rag_data.json not found.")
        return

    if not data: return

    # 2. Get Keywords
    original_query = list(data.keys())[0]
    keywords = get_keywords_generic(client, original_query)
    
    print(f"   -> Active Keywords: {keywords[:8]}... ({len(keywords)} total)")

    # 3. Evaluate Locally
    print("\nCalculating metrics...")
    
    unique_relevant_count = 0
    unique_ids = set()
    chunk_relevance = {}

    # Build Gold Set (Denominator)
    for query, chunks in data.items():
        for chunk in chunks:
            c_hash = hash(chunk)
            if c_hash not in unique_ids:
                unique_ids.add(c_hash)
                
                # Check match
                text_lower = chunk.lower()
                is_relevant = any(k in text_lower for k in keywords)
                
                chunk_relevance[chunk] = is_relevant
                if is_relevant:
                    unique_relevant_count += 1

    if unique_relevant_count == 0: unique_relevant_count = 1

    # 4. Print Results
    print(f"\n{'Query':<60} | {'Prec':<6} | {'Recall':<6}")
    print("-" * 80)

    for query, chunks in data.items():
        if not chunks:
            print(f"{query[:57]+'...':<60} | 0.00   | 0.00")
            continue
            
        true_positives = sum(1 for c in chunks if chunk_relevance.get(c, False))
        total_retrieved = len(chunks)

        precision = (true_positives / total_retrieved) if total_retrieved > 0 else 0
        recall = true_positives / unique_relevant_count

        print(f"{query[:57]+'...':<60} | {precision:.2f}   | {recall:.2f}")

    print("-" * 80)
    print(f"Total Relevant Chunks Found: {unique_relevant_count}")

if __name__ == "__main__":
    evaluate_retrieval()
