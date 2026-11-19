import json
import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

QUERIES = [
    "What causes Dengue?",
    "How do people get Dengue?"
]

def scrape_answers():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new") 
    driver = webdriver.Chrome(options=options)
    
    dataset = {}

    try:
        driver.get("https://bioragent.samyateia.de/")
        long_wait = WebDriverWait(driver, 60)
        
        # Wait for input box
        WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#component-8 textarea")))

        for q in QUERIES:
            print(f"Scraping Answer for: {q}")
            
            # 1. Input & Search
            input_area = driver.find_element(By.CSS_SELECTOR, "#component-8 textarea")
            input_area.clear()
            input_area.send_keys(q)
            driver.find_element(By.ID, "component-12").click()

            # 2. Wait for Loading (The "component-13" loading bar)
            try:
                long_wait.until(EC.visibility_of_element_located((By.ID, "component-13")))
            except: pass
            long_wait.until(EC.invisibility_of_element_located((By.ID, "component-13")))

            # 3. Extract Precise Answer
            try:
                # XPATH Logic based on your image:
                # Find the span that says "Answer", go up to its parent (label), then find the textarea inside.
                xpath = "//span[contains(text(), 'Answer')]/ancestor::label//textarea"
                
                answer_box = driver.find_element(By.XPATH, xpath)
                
                # CRITICAL CHANGE: Use .get_attribute("value") for textareas!
                answer_text = answer_box.get_attribute("value").strip()
                
                dataset[q] = answer_text
                print(f" -> Found: {answer_text[:50]}...")
                
            except Exception as e:
                print(f" -> Error: {e}")
                dataset[q] = "Error extracting answer"

        # Save to JSON
        with open("rag_answers.json", "w", encoding="utf-8") as f:
            json.dump(dataset, f, indent=4)
        print("\nSuccess! Answers saved to rag_answers.json")

    finally:
        driver.quit()

if __name__ == "__main__":
    scrape_answers()