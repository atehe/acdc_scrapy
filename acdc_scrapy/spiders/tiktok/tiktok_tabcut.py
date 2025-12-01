import os
import json
import scrapy
from pandas import DataFrame

from acdc_scrapy.spiders.base_spider import BaseACDCSpider
from acdc_scrapy.utils.helpers import cookie_to_dict


TREND_URL = "https://www.tabcut.com/api/ranking/goods/trend"
PRODUCT_URL = "https://www.tabcut.com/en/ranking/goods/detail"
COOKIES = os.environ.get("TABCUT_COOKIES")


class TiktokTabCutSpider(BaseACDCSpider):
    name = "tiktok_tabcut"

    def fetch_product_trend(self, input_df: DataFrame):
        raise Exception(
            f"{self.spider.name} product trend download requires login, hence failing..."
        )
        for _, row in input_df.iterrows():
            product_id = row.product_id

            # TODO: get start and enddate using 30 days from current date
            start_date = "20240617" or row.start_date
            end_date = "20240717" or row.end_date

            params = {
                "itemId": str(product_id),
                "startDs": start_date,
                "endDs": end_date,
            }

            yield scrapy.FormRequest(
                url=TREND_URL,
                method="GET",
                formdata=params,
                callback=self.parse_product_trend,
                cookies=cookie_to_dict(COOKIES),
                meta={
                    "product_id": product_id,
                    "zyte_api_automap": {
                        "httpResponseBody": True,
                        "httpResponseHeaders": True,
                    },
                },
            )

    def parse_product_trend(self, response):
        resp_json = json.loads(response.text)

        yield {
            "raw_response": resp_json,
            "item_filepath": f"{response.meta.get('product_id')}.json",
            "success": True,
        }

    def fetch_product_category(self, input_df: DataFrame):
        raise Exception(
            f"{self.spider.name} product category download requires login, hence failing..."
        )

        for _, row in input_df.iterrows():
            product_id = row.product_id
            region = row.region

            params = {"id": str(product_id), "region": region}

            yield scrapy.FormRequest(
                url=PRODUCT_URL,
                method="GET",
                callback=self.parse_product_category,
                formdata=params,
                meta={
                    "product_id": product_id,
                    "region": region,
                    "zyte_api_automap": {
                        "httpResponseBody": True,
                        "httpResponseHeaders": True,
                        "geolocation": region.upper(),
                    },
                },
                cookies=cookie_to_dict(COOKIES),
            )

    def parse_product_category(self, response):
        script_tag = response.xpath('//*[@id="__NEXT_DATA__"]/text()').get()

        html_json = json.loads(script_tag)

        product_id = response.meta.get("product_id")
        region = response.meta.get("region")

        yield {
            "raw_response": html_json,
            "item_filepath": f"{region}/{product_id}_{region}.json",
            "success": True,
        }
