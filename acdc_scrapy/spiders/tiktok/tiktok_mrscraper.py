import os
import json
import scrapy
from datetime import datetime
from pandas import DataFrame

from acdc_scrapy.spiders.base_spider import BaseACDCSpider

TOKEN = os.environ.get("MR_SCRAPER_TOKEN")
HEADERS = {"Authorization": TOKEN}
HOST_URL = "https://scraper.mrscraper.com/api/tiktok/async"


class TiktokTokAPISpider(BaseACDCSpider):
    name = "tiktok_mrscaper"

    def fetch_product_skus(self, input_df: DataFrame):
        for _, row in input_df.iterrows():
            product_id = row.product_id
            region = row.region

            product_url = f"{HOST_URL}/demo"
            params = {"region": region}

            yield scrapy.FormRequest(
                url=product_url,
                method="POST",
                formdata=params,
                callback=self.parse_product_skus,
                headers=HEADERS,
                meta={
                    "product_id": product_id,
                    "region": region,
                    "item_filepath": f"{region}/{product_id}_{region}.json",
                },
            )

    def parse_product_skus(self, response):
        resp_json = json.loads(response.text)

        product_id = response.meta.get("product_id")
        region = response.meta.get("region")
        data = resp_json.get("data")

        if data:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": True,
            }
            self.add_to_scraped(product_id)
        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": False,
            }
