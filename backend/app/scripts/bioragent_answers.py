import os
import logging
from typing import Optional
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service

logger = logging.getLogger(__name__)


def scrape_answer(query: str, headless: bool = True, timeout: int = 60) -> Optional[str]:
    """Scrape BioRAGent answer for a single query.
    
    Returns the answer text if found, None otherwise.
    """
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    options.add_argument('--log-level=3')
    service = Service(log_path=os.devnull)
    driver = webdriver.Chrome(service=service, options=options)

    try:
        driver.get("https://bioragent.samyateia.de/")
        long_wait = WebDriverWait(driver, timeout)
        
        # Wait for input box
        WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#component-8 textarea")))

        logger.debug(f"Scraping answer for: {query}")
        
        # 1. Input & Search
        input_area = driver.find_element(By.CSS_SELECTOR, "#component-8 textarea")
        input_area.clear()
        input_area.send_keys(query)
        driver.find_element(By.ID, "component-12").click()

        # 2. Wait for Loading (The "component-13" loading bar)
        try:
            long_wait.until(EC.visibility_of_element_located((By.ID, "component-13")))
        except Exception:
            pass
        
        try:
            long_wait.until(EC.invisibility_of_element_located((By.ID, "component-13")))
        except Exception:
            pass

        # 3. Extract Answer
        try:
            # Find the span that says "Answer", go up to its parent (label), then find the textarea inside.
            xpath = "//span[contains(text(), 'Answer')]/ancestor::label//textarea"
            
            answer_box = driver.find_element(By.XPATH, xpath)
            
            # Use .get_attribute("value") for textareas
            answer_text = answer_box.get_attribute("value").strip()
            
            logger.debug(f"Found answer: {answer_text[:50]}...")
            return answer_text
            
        except Exception as e:
            logger.warning(f"Error extracting answer for '{query}': {e}")
            return None

    except Exception as e:
        logger.exception(f"Error scraping BioRAGent for '{query}': {e}")
        return None
    finally:
        try:
            driver.quit()
        except Exception:
            pass
