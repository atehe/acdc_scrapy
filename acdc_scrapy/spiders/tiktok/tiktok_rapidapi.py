import os
import json
import scrapy
from datetime import datetime
from pandas import DataFrame

from acdc_scrapy.spiders.base_spider import BaseACDCSpider


HEADERS = {
    "x-rapidapi-key": os.environ.get("TOKAPI_KEY"),
    "x-rapidapi-host": os.environ.get("TOKAPI_HOST"),
}
HOST_URL = "https://tokapi-mobile-version.p.rapidapi.com/v1"
REVIEW_DATE_LIMIT = os.environ.get("REVIEW_DATE_LIMIT")


class TiktokRapidAPISpider(BaseACDCSpider):
    name = "tiktok_rapidapi"

    def fetch_product_skus(self, input_df: DataFrame):
        for _, row in input_df.iterrows():
            product_id = row.product_id
            region = row.region

            product_url = f"{HOST_URL}/shop/product/{product_id}"
            params = {"region": region}

            yield scrapy.FormRequest(
                url=product_url,
                method="GET",
                formdata=params,
                callback=self.parse_product_skus,
                headers=HEADERS,
                meta={
                    "product_id": product_id,
                    "region": region,
                },
            )

    def parse_product_skus(self, response):
        resp_json = json.loads(response.text)

        region = response.meta.get("region")
        product_id = response.meta.get("product_id")

        yield {
            "raw_response": resp_json,
            "item_filepath": f"{region}/{product_id}_{region}.json",
            "success": True,
        }

    def fetch_username_products(self, input_df: DataFrame):
        for _, row in input_df.iterrows():
            username = row.username
            region = row.region

            username_url = f"{HOST_URL}/user/username/{username}"

            yield scrapy.Request(
                url=username_url,
                callback=self.parse_username_secuid,
                headers=HEADERS,
                meta={"username": username, "region": region},
            )

    def parse_username_secuid(self, response):
        resp_json = json.loads(response.text)

        sec_uid = resp_json.get("sec_uid")
        if not sec_uid:
            region = response.meta.get("region")
            username = response.meta.get("username")
            offset = 0
            self.logger.error(f"secuid for {username} not found")
            yield {
                "raw_response": {"message": "Secuid not found"},
                "item_filepath": f"{region}/{username}/{username}_{region}_{offset}.json",
                "success": False,
            }
        else:
            shop_products_url = f"{HOST_URL}/shop/products/{sec_uid}"

            offset = "0"
            params = {
                "count": "10",
                "region": response.meta.get("region"),
                "offset": offset,
            }
            response.meta["offset"] = offset

            yield scrapy.FormRequest(
                url=shop_products_url,
                method="GET",
                formdata=params,
                headers=HEADERS,
                callback=self.parse_username_products,
                meta=response.meta,
            )

    def parse_username_products(self, response):
        resp_json = json.loads(response.text)

        # parse the response data
        data = resp_json.get("data")
        region = response.meta.get("region")
        username = response.meta.get("username")
        offset = response.meta.get("offset")

        if not data:
            yield {
                "raw_response": resp_json,
                "item_filepath": f"{region}/{username}/{username}_{region}_{offset}.json",
                "success": False,
            }
        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": f"{region}/{username}/{username}_{region}_{offset}.json",
                "success": True,
            }
        return  # pagination block below returns duplicate

        products = data.get("products")
        has_more = products.get("has_more")
        offset = products.get("next_scroll_param")
        if has_more:
            shop_products_url = response.url
            params = {
                "count": "10",
                "offset": offset,
                "region": region,
            }
            response.meta["offset"] = offset

            self.logger.info(
                f"fetching username products for {username} - offset {offset}"
            )

            yield scrapy.FormRequest(
                url=shop_products_url,
                method="GET",
                formdata=params,
                headers=HEADERS,
                callback=self.parse_username_products,
                meta=response.meta,
            )

    def fetch_product_reviews(self, input_df: DataFrame):
        for _, row in input_df.iterrows():
            product_id = row.product_id
            region = row.region

            product_reviews_url = f"{HOST_URL}/shop/product/{product_id}/reviews"
            offset = "0"
            params = {
                "sort_type": "2",
                "count": "10",
                "offset": offset,
                "region": region,
            }
            meta = {
                "offset": offset,
                "region": region,
                "product_id": str(product_id),
                "item_filepath": f"{region}/{product_id}/{product_id}_{region}_{offset}.json",
            }
            self.logger.info(
                f"fetching product reviews for {product_id} - offset {offset}"
            )

            yield scrapy.FormRequest(
                url=product_reviews_url,
                method="GET",
                formdata=params,
                callback=self.parse_product_reviews,
                headers=HEADERS,
                meta=meta,
            )

    def parse_product_reviews(self, response):
        resp_json = json.loads(response.text)
        is_limit = False

        region = response.meta.get("region")
        product_id = response.meta.get("product_id")
        offset = response.meta.get("offset")

        data = resp_json.get("data", {})
        if data.get("review_items"):
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "success": True,
            }

        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "success": False,
            }

        if REVIEW_DATE_LIMIT:
            review_items = data.get("review_items", [])
            for item in review_items:
                review_timestamp = item.get("review", {}).get("review_timestamp")
                review_timestamp = datetime.fromtimestamp(review_timestamp / 1000)

                date_limit = datetime.strptime(REVIEW_DATE_LIMIT, "%Y-%m-%d")

                is_limit = review_timestamp < date_limit
                if is_limit:
                    break

        has_more = data.get("has_more")
        offset = data.get("next_cursor")
        if has_more and not is_limit:
            product_reviews_url = response.url
            params = {
                "count": "10",
                "sort_type": "2",
                "offset": str(offset),
                "region": region,
            }
            response.meta["offset"] = str(offset)
            response.meta["item_filepath"] = (
                f"{region}/{product_id}/{product_id}_{region}_{offset}.json"
            )

            self.logger.info(
                f"fetching product reviews for {product_id} - offset {offset}"
            )

            yield scrapy.FormRequest(
                url=product_reviews_url,
                method="GET",
                formdata=params,
                headers=HEADERS,
                callback=self.parse_product_reviews,
                meta=response.meta,
            )
