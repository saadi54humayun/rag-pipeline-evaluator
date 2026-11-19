import json
import time
import os
import logging
from typing import List, Dict
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service

logger = logging.getLogger(__name__)


def scrape_queries(queries: List[str], headless: bool = True, timeout: int = 60) -> Dict[str, List[str]]:
    """Scrape BioRAGent for each query and return mapping query -> list of chunks.

    This uses Selenium and assumes ChromeDriver is available on PATH.
    Returns an empty list for queries that failed.
    """
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
    # reduce noisy Chrome logs
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    options.add_argument('--log-level=3')
    service = Service(log_path=os.devnull)
    driver = webdriver.Chrome(service=service, options=options)
    dataset: Dict[str, List[str]] = {}

    try:
        driver.get("https://bioragent.samyateia.de/")
        long_wait = WebDriverWait(driver, timeout)
        # wait for input area
        WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#component-8 textarea")))

        for q in queries:
            try:
                logger.debug(f"Scraping: {q}")
                # Input & Search
                input_area = driver.find_element(By.CSS_SELECTOR, "#component-8 textarea")
                input_area.clear()
                input_area.send_keys(q)
                driver.find_element(By.ID, "component-12").click()

                # Wait for loading indicator to appear/disappear
                try:
                    long_wait.until(EC.visibility_of_element_located((By.ID, "component-13")))
                except Exception:
                    pass
                try:
                    long_wait.until(EC.invisibility_of_element_located((By.ID, "component-13")))
                except Exception:
                    pass

                # Extract Lines
                text_area = driver.find_element(By.CSS_SELECTOR, "#component-21 .prose")
                raw_lines = text_area.text.split('\n')

                # Clean and store chunks for this specific query
                found_chunks: List[str] = []
                for line in raw_lines:
                    clean = line.strip()
                    if clean and "Example Snippet" not in clean and len(clean) > 20:
                        found_chunks.append(clean)

                dataset[q] = found_chunks
            except Exception as e:
                logger.exception(f"Error scraping query '{q}': {e}")
                dataset[q] = []

        return dataset
    finally:
        try:
            driver.quit()
        except Exception:
            pass
