import json
import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

QUERIES = [
"What causes Dengue?",
"How do people get Dengue?",
"What is the etiological agent of Dengue fever?",
"What is responsible for causing Dengue?",
"Explain the cause of Dengue."
]

def scrape_data():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new") 
    driver = webdriver.Chrome(options=options)
    
    # Dictionary to store: { "query_text": ["chunk1", "chunk2"] }
    dataset = {}

    try:
        driver.get("https://bioragent.samyateia.de/")
        long_wait = WebDriverWait(driver, 60)
        WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#component-8 textarea")))

        for q in QUERIES:
            print(f"Scraping: {q}")
            
            # Input & Search
            input_area = driver.find_element(By.CSS_SELECTOR, "#component-8 textarea")
            input_area.clear()
            input_area.send_keys(q)
            driver.find_element(By.ID, "component-12").click()

            # Wait for Loading
            try:
                long_wait.until(EC.visibility_of_element_located((By.ID, "component-13")))
            except: pass
            long_wait.until(EC.invisibility_of_element_located((By.ID, "component-13")))

            # Extract Lines
            text_area = driver.find_element(By.CSS_SELECTOR, "#component-21 .prose")
            raw_lines = text_area.text.split('\n')
            
            # Clean and store chunks for this specific query
            found_chunks = []
            for line in raw_lines:
                clean = line.strip()
                if clean and "Example Snippet" not in clean and len(clean) > 20:
                    found_chunks.append(clean)
            
            dataset[q] = found_chunks

        # Save to JSON
        with open("rag_data.json", "w", encoding="utf-8") as f:
            json.dump(dataset, f, indent=4)
        print("Data saved to rag_data.json")

    finally:
        driver.quit()

if __name__ == "__main__":
    scrape_data()