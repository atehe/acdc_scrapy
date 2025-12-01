import os
import json
import scrapy
from pandas import DataFrame

from acdc_scrapy.spiders.base_spider import BaseACDCSpider
from acdc_scrapy.utils.helpers import cookie_to_dict


COOKIES = os.environ.get("ECHOTIK_COOKIES")


class TiktokEchotikSpider(BaseACDCSpider):
    name = "tiktok_echotik"

    def fetch_product_category(self, input_df: DataFrame):
        raise Exception(
            f"{self.spider.name} product category download requires login, hence failing...."
        )

        for _, row in input_df.iterrows():
            product_id = row.product_id
            region = row.region
            product_url = f"https://echotik.live/products/{product_id}"

            yield scrapy.Request(
                url=product_url,
                method="GET",
                callback=self.parse_product_category,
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
        product_data = response.xpath('//script[@id="__NEXT_DATA__"]/text()').get()

        product_data = product_data.replace("true", "True")
        product_data = product_data.replace("false", "False")
        product_data = eval(product_data)
        props = product_data.get("props")

        page_props = props.get("pageProps")
        product_detail = page_props.get("productDetailFromSSR")
        product_id = product_detail.get("product_id")

        product_id = response.meta.get("product_id")
        region = response.meta.get("region")

        if not product_id:
            yield {
                "raw_response": product_data,
                "item_filepath": f"{region}/{product_id}_{region}.json",
                "success": False,
            }

        else:
            yield {
                "raw_response": product_data,
                "item_filepath": f"{region}/{product_id}_{region}.json",
                "success": True,
            }

    def fetch_seller_details(self, input_df: DataFrame):
        for _, row in input_df.iterrows():
            seller_id = row.seller_id
            region = row.region
            product_url = f"https://echotik.live/shops/{seller_id}"

            yield scrapy.Request(
                url=product_url,
                method="GET",
                callback=self.parse_seller_details,
                meta={
                    "seller_id": seller_id,
                    "region": region,
                    "zyte_api_automap": {
                        "httpResponseBody": True,
                        "httpResponseHeaders": True,
                        "geolocation": region.upper(),
                    },
                    "item_filepath": f"{region}/{seller_id}_{region}.json",
                },
            )

    def parse_seller_details(self, response):
        try:
            seller_data = response.xpath('//script[@id="__NEXT_DATA__"]/text()').get()
        except ValueError:
            seller_data = response.text

        seller_data = json.loads(seller_data)

        props = seller_data.get("props")
        page_props = props.get("pageProps")
        seller_detail = page_props.get("shopDetailFromSSR", {})

        seller_id = seller_detail.get("seller_id")
        if seller_id:
            yield {
                "raw_response": seller_data,
                "item_filepath": response.meta.get("item_filepath"),
                "success": True,
            }
            self.add_to_scraped(seller_id)

        else:
            yield {
                "raw_response": seller_data,
                "item_filepath": response.meta.get("item_filepath"),
                "success": False,
            }
