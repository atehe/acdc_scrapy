import os
import json
import scrapy
from datetime import datetime
from pandas import DataFrame

from acdc_scrapy.spiders.base_spider import BaseACDCSpider

TOKEN = os.environ.get("TOKAPI_TOKEN")
HEADERS = {"x-project-name": "tokapi", "x-api-key": TOKEN}
HOST_URL = "https://api.tokapi.online/v1"


class TiktokTokAPISpider(BaseACDCSpider):
    name = "tiktok_tokapi"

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
                    "item_filepath": f"{region}/{product_id}_{region}.json",
                },
            )

    def parse_product_skus(self, response):
        resp_json = json.loads(response.text)

        product_id = response.meta.get("product_id")
        region = response.meta.get("region")
        product_details = resp_json.get("data", {}).get("products", [])

        if product_details and product_details[0]:
            product_info = product_details[0]
            # format tokapi to kratos
            modified_json = {
                "username": None,
                "shop_name": product_info.get("seller", {}).get("name"),
                "seller_id": product_info.get("seller", {}).get("seller_id"),
                "product_id": product_info.get("product_id"),
                "product_details": [product_info],
            }
            yield {
                "raw_response": modified_json,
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
        self.logger.info(f"Getting secuid for {response.meta.get('username')}")
        resp_json = json.loads(response.text)

        sec_uid = resp_json.get("sec_uid")
        shop_products_url = f"{HOST_URL}/shop/products/{sec_uid}"

        offset = "0"
        region = response.meta.get("region")
        username = response.meta.get("username")
        params = {
            "count": "10",
            "region": response.meta.get("region"),
            "offset": offset,
        }
        response.meta["offset"] = offset
        response.meta["item_filepath"] = (
            f"{region}/{username}/{username}_{region}_{offset}.json"
        )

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
        region = response.meta.get("region")
        username = response.meta.get("username")
        offset = response.meta.get("offset")
        self.logger.info(f"Fetching username products for {username} - offset {offset}")

        data = resp_json.get("data")
        if data:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": True,
            }
            self.add_to_scraped(
                username
            )  # should be added after pagination is completed, but since that is not working now, we are adding it here
        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": False,
            }

        return  # pagination below returns duplicates so ending here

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
            date_limit = row.get("date_limit")

            product_reviews_url = f"{HOST_URL}/shop/product/{product_id}/reviews"
            offset = "0"
            params = {
                "sort_type": "2",  # by newest
                "count": "10",
                "offset": offset,
                "region": region,
            }
            meta = {
                "offset": offset,
                "region": region,
                "date_limit": date_limit,
                "product_id": str(product_id),
                "item_filepath": f"{region}/{product_id}/{product_id}_{region}_{offset}.json",
            }
            self.logger.info(
                f"Fetching product reviews for {product_id} - offset {offset}"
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
        date_limit = response.meta.get("date_limit")

        data = resp_json.get("data")
        if data.get("review_items"):
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": True,
            }
        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": False,
            }

        if date_limit:
            review_items = data.get("review_items", [])
            for item in review_items:
                review_timestamp = item.get("review", {}).get("review_timestamp")
                review_timestamp = datetime.fromtimestamp(int(review_timestamp) / 1000)

                is_limit = review_timestamp < datetime.strptime(date_limit, "%Y-%m-%d")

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
                f"Fetching product reviews for {product_id} - offset {offset}..."
            )

            yield scrapy.FormRequest(
                url=product_reviews_url,
                method="GET",
                formdata=params,
                headers=HEADERS,
                callback=self.parse_product_reviews,
                meta=response.meta,
            )

        else:
            # review for item is completed, add to scraped list
            self.add_to_scraped(product_id)

    def fetch_seller_details(self, input_df):
        for _, row in input_df.iterrows():
            seller_id = row.seller_id
            region = row.region

            sellerid_product_url = f"{HOST_URL}/shop/seller/details"

            params = {
                "seller_id": str(seller_id),
                "region": region,
            }
            meta = {
                "region": region,
                "seller_id": str(seller_id),
                "item_filepath": f"{region}/{seller_id}_{region}.json",
            }
            self.logger.info(f"Fetching seller id details for {seller_id}...")

            yield scrapy.FormRequest(
                url=sellerid_product_url,
                method="GET",
                formdata=params,
                callback=self.parse_sellerid_details,
                headers=HEADERS,
                meta=meta,
            )

    def parse_sellerid_details(self, response):
        resp_json = json.loads(response.text)

        region = response.meta.get("region")

        if resp_json.get("data"):  # no data for seller id
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": True,
            }
            self.add_to_scraped(response.meta.get("seller_id"))
        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": False,
            }

    def fetch_user_details(self, input_df):
        user_keys = ["user_id", "sec_user_id", "username"]
        for key in user_keys:
            if key in input_df.columns:
                user_key_name = key
                break
        else:
            raise ValueError(
                f"No valid user key from {','.join(user_keys)} found in input DataFrame"
            )

        for _, row in input_df.iterrows():
            user_value = row[user_key_name]
            region = row.region

            user_product_url = f"{HOST_URL}/user/"

            params = {
                user_key_name: str(user_value),
                "region": region,
            }
            meta = {
                "region": region,
                "user_value": str(user_value),
                "item_filepath": f"{region}/{user_value}_{region}.json",
            }
            self.logger.info(f"Fetching user id details for {user_value}...")

            yield scrapy.FormRequest(
                url=user_product_url,
                method="GET",
                formdata=params,
                callback=self.parse_userid_details,
                headers=HEADERS,
                meta=meta,
            )

    def parse_userid_details(self, response):
        resp_json = json.loads(response.text)
        region = response.meta.get("region")

        if resp_json.get("user"):
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": True,
            }
            self.add_to_scraped(response.meta.get("user_value"))

        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": False,
            }

    def fetch_seller_products(self, input_df):
        for _, row in input_df.iterrows():
            seller_id = row.seller_id
            region = row.region

            sellerid_product_url = f"{HOST_URL}/shop/seller/products/list"

            params = {
                "seller_id": str(seller_id),
                "region": region,
            }
            next_scroll_param = None
            meta = {
                "region": region,
                "seller_id": str(seller_id),
                "item_filepath": f"{region}/{seller_id}/{seller_id}_{region}_{next_scroll_param}.json",
            }
            self.logger.info(f"Fetching seller id products for {seller_id}")

            yield scrapy.FormRequest(
                url=sellerid_product_url,
                method="GET",
                formdata=params,
                callback=self.parse_sellerid_products,
                headers=HEADERS,
                meta=meta,
            )

    def parse_sellerid_products(self, response):
        resp_json = json.loads(response.text)

        region = response.meta.get("region")
        seller_id = response.meta.get("seller_id")
        next_scroll_param = response.meta.get("next_scroll_param")

        # todo: vaidate successful rsponse and yield/add to success else mark as failed
        yield {
            "raw_response": resp_json,
            "item_filepath": response.meta.get("item_filepath"),
            "cube_metadata": {"country": region},
            "success": True,
        }
        self.add_to_scraped(
            seller_id
        )  # adding to scraped here as pagination does not work well

        return  # pagination below returns duplicate so not necessary

        data = resp_json.get("data")
        has_more = data.get("has_more")
        next_scroll_param = data.get("next_scroll_param")

        if has_more:
            sellerid_product_url = f"{HOST_URL}/shop/seller/products/list"

            params = {
                "seller_id": str(seller_id),
                "region": region,
                "next_scroll_param": next_scroll_param,
            }

            response.meta["next_scroll_param"] = next_scroll_param
            response.meta["item_filepath"] = (
                f"{region}/{seller_id}/{seller_id}_{region}_{next_scroll_param}.json",
            )

            yield scrapy.FormRequest(
                url=sellerid_product_url,
                method="GET",
                formdata=params,
                callback=self.parse_sellerid_products,
                headers=HEADERS,
                meta=response.meta,
            )

    def fetch_seller_category_products(self, input_df):
        for _, row in input_df.iterrows():
            seller_id = row.seller_id
            region = row.region

            categories_url = f"{HOST_URL}/shop/seller/categories"

            meta = {
                "region": region,
                "seller_id": str(seller_id),
                "item_filepath": f"{region}/{seller_id}/{seller_id}_{region}_categories.json",
            }
            self.logger.info(f"Fetching categories for {seller_id}")

            yield scrapy.FormRequest(
                url=categories_url,
                method="GET",
                formdata=meta,
                callback=self.parse_category_products,
                headers=HEADERS,
                meta=meta,
            )

    def parse_category_products(self, response):
        resp_json = json.loads(response.text)

        region = response.meta.get("region")
        seller_id = response.meta.get("seller_id")

        # todo: vaidate successful rsponse and yield/add to success else mark as failed
        yield {
            "raw_response": resp_json,
            "item_filepath": response.meta.get("item_filepath"),
            "success": True,
        }

        data = resp_json.get("data")
        category_list = data.get("category_list", [])

        for category in category_list:
            category_id = category.get("category_id")
            category_name = category.get("category_english_name") or category.get(
                "category_name"
            )

            product_source_type = category.get("product_source_type")
            product_source_value = category.get("product_source_value")

            scroll_param = ""
            params = {
                "seller_id": str(seller_id),
                "region": region,
                "category_id": str(product_source_value),
                "product_source_type": str(product_source_type),
                "scroll_param": scroll_param,
                "count": "20",
            }
            meta = {
                "region": region,
                "seller_id": str(seller_id),
                "item_filepath": f"{region}/{seller_id}/{category_name}/{seller_id}_{region}_{category_id}_{scroll_param}.json",
                "category_name": category_name,
                "category_id": category_id,
                "params": params,
            }
            self.logger.info(
                f"Fetching seller category products for in {category_name} for {seller_id} - {scroll_param}"
            )

            sellerid_category_product_url = f"{HOST_URL}/shop/seller/category/products"
            yield scrapy.FormRequest(
                url=sellerid_category_product_url,
                method="GET",
                formdata=params,
                callback=self.parse_sellerid_category_products,
                headers=HEADERS,
                meta=meta,
            )

    def parse_sellerid_category_products(self, response):
        resp_json = json.loads(response.text)

        region = response.meta.get("region")
        seller_id = response.meta.get("seller_id")
        scroll_param = response.meta.get("scroll_param")

        data = resp_json.get("data")
        product_view_map = data.get("product_view_map")

        # todo: vaidate successful rsponse and yield/add to success else mark as failed
        if product_view_map:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": True,
            }

        # return  # pagination below returns duplicate so not necessary

        has_more = data.get("has_more")
        scroll_param = data.get("next_scroll_param")

        if has_more:
            params = response.meta.get("params")
            params["scroll_param"] = scroll_param

            category_name = response.meta.get("category_name")
            category_id = response.meta.get("category_id")

            response.meta["item_filepath"] = (
                f"{region}/{seller_id}/{category_name}/{seller_id}_{region}_{category_id}_{scroll_param}.json"
            )

            self.logger.info(
                f"Fetching seller category products for in {category_name} for {seller_id} - {scroll_param}"
            )

            sellerid_category_product_url = f"{HOST_URL}/shop/seller/category/products"
            yield scrapy.FormRequest(
                url=sellerid_category_product_url,
                method="GET",
                formdata=params,
                callback=self.parse_sellerid_category_products,
                headers=HEADERS,
                meta=response.meta,
            )
        else:
            self.add_to_scraped(seller_id)  # adding to scraped here as no next page

    def fetch_keyword_products(self, input_df):
        for _, row in input_df.iterrows():
            keyword = row.keyword
            region = row.region
            sort_by = row.get(
                "sort_by", "BEST_SELLERS"
            )  #  options are: PRICE_ASC, PRICE_DESC, BEST_SELLERS, RELEVANCE

            keyword_product_url = f"{HOST_URL}/shop/search"

            offset = "0"
            params = {
                "keyword": str(keyword),
                "sort_by": sort_by,
                "filters_data": "",
                "count": "20",
                "region": region,
                "offset": str(offset),
            }

            meta = {
                "region": region,
                "keyword": str(keyword),
                "item_filepath": f"{sort_by}/{region}/{keyword}/{keyword}_{region}_{offset}.json",
                "params": params,
            }

            self.logger.info(
                f"Fetching keyword search products for {keyword} - {offset}"
            )

            yield scrapy.FormRequest(
                url=keyword_product_url,
                method="GET",
                formdata=params,
                callback=self.parse_keyword_products,
                headers=HEADERS,
                meta=meta,
            )

    def parse_keyword_products(self, response):
        resp_json = json.loads(response.text)

        region = response.meta.get("region")
        keyword = response.meta.get("keyword")

        # todo: vaidate successful rsponse and yield/add to success else mark as failed

        successful = resp_json.get("e_com_items")

        if successful:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region, "keyword": keyword},
                "success": True,
            }
        else:
            {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region, "keyword": keyword},
                "success": False,
            }

        has_more = resp_json.get("has_more")
        offset = resp_json.get("cursor")
        if has_more:
            self.logger.info(
                f"Fetching keyword search products for {keyword} - {offset}"
            )

            keyword_product_url = f"{HOST_URL}/shop/search"

            params = response.meta.get("params")
            params["offset"] = str(offset)

            sort_by = params.get("sort_by")

            response.meta["item_filepath"] = (
                f"{sort_by}/{region}/{keyword}/{keyword}_{region}_{offset}.json"
            )
            yield scrapy.FormRequest(
                url=keyword_product_url,
                method="GET",
                formdata=params,
                callback=self.parse_keyword_products,
                headers=HEADERS,
                meta=response.meta,
            )
        else:
            self.add_to_scraped(f"{keyword}_{region}")
