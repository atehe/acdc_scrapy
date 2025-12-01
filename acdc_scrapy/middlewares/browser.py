import gzip
import time
import json
import logging

from scrapy import signals
from scrapy.http import HtmlResponse
from scrapy.exceptions import NotConfigured

from seleniumwire import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    ElementClickInterceptedException,
    WebDriverException,
)

import chromedriver_binary


logger = logging.getLogger(__name__)
logging.getLogger("seleniumwire").setLevel(logging.CRITICAL)


class SeleniumWireMiddleware:
    def __init__(self):
        self.browsers = {}  # holds multiple webdriver instances

    @classmethod
    def from_crawler(cls, crawler):
        return cls()

    def get_browser(self, session_id):
        if session_id not in self.browsers:
            logger.info(
                f"🧪 Starting new Selenium Wire browser for session: {session_id}"
            )
            # options = {"disable_encoding": True}
            driver = webdriver.Chrome()  # seleniumwire_options=options
            # driver.maximize_window()
            self.browsers[session_id] = driver
        return self.browsers[session_id]

    def process_request(self, request, spider):
        if request.meta.get("selenium"):
            selenium_meta = request.meta.get("selenium", {})
            session_id = selenium_meta["session_id"]
            driver = self.get_browser(session_id)
            wait_for = WebDriverWait(driver, 10)

            action = selenium_meta.get("action", "load")

            if action == "load":
                driver.get(request.url)
                time.sleep(4)
            elif action == "load_more":
                try:
                    load_more_btn = wait_for.until(
                        EC.element_to_be_clickable(
                            (By.XPATH, "//button[contains(., 'View more')]")
                        )
                    )
                    driver.execute_script("arguments[0].click();", load_more_btn)
                    logger.info("Clicked: Load More")

                    wait_for.until_not(EC.staleness_of(load_more_btn))

                except TimeoutException:
                    logger.info(
                        "⛔ No more Load More button found. Stopping pagination."
                    )
                    request.meta["no_more_pagination"] = True

            # ---- Capture network request response ----
            api_data = {}
            logger.info(f"Capturing network requests for session: {session_id}")
            for browser_request in driver.requests:
                if (
                    browser_request.response
                    and "products_by_category" in browser_request.url
                ):
                    logger.info(f"🎯 Found API:{browser_request.url}")
                    # try:
                    body = browser_request.response.body
                    try:
                        body = gzip.decompress(body)  # Decompress gzipped content
                    except OSError:
                        pass  # already decompressed
                    api_data = json.loads(body)
                    with open(
                        f"test_catalog{session_id}.json", "w", encoding="utf-8"
                    ) as f:
                        json.dump(api_data, f, indent=2)

                    break
                    # except Exception as e:
                    #     logger.info("Failed to parse JSON:", e)

            # Clear requests list to avoid logger.infoing duplicates
            driver.requests.clear()

            request.meta["pattern_response"] = api_data
            html = driver.page_source
            return HtmlResponse(
                driver.current_url, body=html, encoding="utf-8", request=request
            )
        return None
