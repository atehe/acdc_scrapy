import os
import json
import time
import uuid
import scrapy

from pandas import DataFrame
from acdc_scrapy.spiders.base_spider import BaseACDCSpider


KRATOS_WEB_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
}
KRATOS_WEB_SCHEMA = {
    "US": "https://www.tiktok.com/shop/pdp/(product_name_slug$)",
    "GB": "https://www.tiktok.com/shop/gb/pdp",
    "ES": "https://www.tiktok.com/shop/gb/pdp",
    "ID": "https://shop-id.tokopedia.com/pdp/(name$)",
    "PH": "https://www.tiktok.com/shop/ph/pdp/(name$)",
    "SG": "https://www.tiktok.com/shop/sg/pdp/(name$)",
    "TH": "https://www.tiktok.com/shop/th/pdp/(name$)",
    "MY": "https://www.tiktok.com/shop/my/pdp/(name$)",
    "VN": "https://www.tiktok.com/shop/vn/pdp/(name$)",
}


CATALOGUE_API_URLS = {
    "ID": "https://shop-id.tokopedia.com/api/shop/id/homepage_desktop/products_by_category",
    "SG": "https://www.tiktok.com/api/shop/sg/homepage_desktop/products_by_category",
    "MY": "https://www.tiktok.com/api/shop/my/homepage_desktop/products_by_category",
    "PH": "https://www.tiktok.com/api/shop/ph/homepage_desktop/products_by_category",
    "TH": "https://www.tiktok.com/api/shop/th/homepage_desktop/products_by_category",
    "VN": "https://www.tiktok.com/api/shop/vn/homepage_desktop/products_by_category",
    "GB": "https://www.tiktok.com/api/shop/gb/homepage_desktop/products_by_category",
    "ES": "https://www.tiktok.com/api/shop/gb/homepage_desktop/products_by_category",
    "US": "https://www.tiktok.com/api/shop/us/homepage_desktop/products_by_category",
}
CATALOGUE_WEB_SCHEMA = {
    "US": "https://www.tiktok.com/shop/c/(category_name$)",
    "GB": "https://www.tiktok.com/shop/gb/pdp",
    "ES": "https://www.tiktok.com/shop/gb/pdp",
    "ID": "https://shop-id.tokopedia.com/c/(category_name$)",
    "PH": "https://www.tiktok.com/shop/ph/c/(category_name$)",
    "SG": "https://www.tiktok.com/shop/sg/c/(category_name$)",
    "TH": "https://www.tiktok.com/shop/th/c/(category_name$)",
    "MY": "https://www.tiktok.com/shop/my/c/(category_name$)",
    "VN": "https://www.tiktok.com/shop/vn/c/(category_name$)",
}

CATALOGUE_HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Cookie": "ttwid=1%7C7vh25xWN6jz_mdHI5vNhWwqS2uOWk71CYGFAGghbpLQ%7C1761545628%7C220b50e39ea399b9a3e40bcf7de15da803e97f28cbd7157b4c28ea2607495c56",
}
MAX_KRATOS_RETRY = int(os.environ.get("MAX_KRATOS_RETRY", 0))


def extract_product_data(loader_data):
    component_maps = loader_data.get("page_config", {}).get("components_map", {})
    product_info_component = [
        component.get("component_data", {})
        for component in component_maps
        if component.get("component_type", "") == "product_info"
    ]
    product_info_component = product_info_component[0] if product_info_component else {}
    category_info = product_info_component.get("categories")
    product_info = product_info_component.get("product_info")

    return product_info, category_info


class TiktokKratosSpider(BaseACDCSpider):
    name = "tiktok_kratos"

    def fetch_product_skus(self, input_df: DataFrame):
        for _, row in input_df.iterrows():
            product_id = str(row.product_id).lower().strip("a")
            region = row.region
            proxy_region = region
            schema_type = row.get("schema_type", "id_schema")
            # options for the schema_type are are id_schema and main_schema.
            # id_schema means using the ID domain to load the product page, while
            # main_schema means using the respective region schema to load the pages

            if (schema_type == "id_schema") and region in [
                "ID",
                "MY",
                "PH",
                "SG",
                "TH",
                "VN",
            ]:
                product_url = f"https://shop-id.tokopedia.com/pdp/(name$)/{str(product_id)}?source=ecommerce_category&enter_from=ecommerce_category&enter_method=category_product_feed_category_products"
                proxy_region = "ID"
            else:
                product_url = f"{KRATOS_WEB_SCHEMA.get(region)}/{str(product_id)}?source=ecommerce_category&enter_from=ecommerce_category&enter_method=category_product_feed_category_products"

            yield scrapy.Request(
                url=product_url,
                callback=self.parse_product_skus,
                headers=KRATOS_WEB_HEADERS,
                meta={
                    "product_id": product_id,
                    "region": region,
                    "item_filepath": f"{region}/{product_id}_{region}.json",
                    "zyte_api_automap": {
                        "httpResponseBody": True,
                        "httpResponseHeaders": True,
                        "geolocation": proxy_region.upper(),
                        "tags": {
                            "platform": self.name.split("_")[0],
                            "download_type": self.download_type,
                            "provider": self.name.split("_")[-1],
                        },
                    },
                    "num_retry": 1,
                },
            )

    def parse_product_skus(self, response):
        product_id = response.meta.get("product_id")
        region = response.meta.get("region")

        response_text = str(response.text)

        response_text = (
            {} or response.xpath('//script[@id="__MODERN_ROUTER_DATA__"]/text()').get()
        )

        try:
            resp_json = json.loads(response_text)
        except Exception:
            resp_json = {}  # so script does not fail and we can retry / catch failed json

        schema = None
        loader_data = {}

        # Determine schema key for loaderData
        if "loaderData" in resp_json:
            for key, value in resp_json["loaderData"].items():
                if value:
                    schema = key
                    break
            if schema:
                loader_data = resp_json["loaderData"].get(schema, {})

        # Extract product and category info
        product_info = {}
        category_info = {}
        if "initialData" in loader_data:
            product_info = loader_data.get("initialData", {}).get("productInfo", [])
            category_info = loader_data.get("categoryInfo", {})

        elif "initialData" in resp_json:  # Api structure
            product_info = resp_json.get("initialData", {}).get("productInfo", [])
            category_info = resp_json.get("categoryInfo", {})

        else:
            product_info, category_info = extract_product_data(loader_data)

        if product_info and product_info.get("seller"):
            product_info["category_info"] = category_info
            modified_json = {
                "username": None,
                "shop_name": product_info.get("seller", {}).get("name"),
                "seller_id": product_info.get("seller", {}).get("seller_id"),
                "product_id": product_info.get("product_id"),
                "product_details": [product_info],
            }
            self.logger.info(
                f"Scraped {product_id} at the {response.meta.get('num_retry')}"
            )
            yield {
                "raw_response": modified_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": True,
            }
            self.add_to_scraped(product_id, region)

        elif int(response.meta.get("num_retry", 1)) <= int(MAX_KRATOS_RETRY):
            self.logger.info(
                f"Retrying {response.url} for the {response.meta.get('num_retry')} "
            )

            yield scrapy.Request(
                url=response.url,
                callback=self.parse_product_skus,
                headers=KRATOS_WEB_HEADERS,
                meta={
                    "product_id": product_id,
                    "region": region,
                    "item_filepath": response.meta.get("item_filepath"),
                    "zyte_api_automap": {
                        "httpResponseBody": True,
                        "httpResponseHeaders": True,
                        "geolocation": region.upper(),
                        "tags": {
                            "platform": self.name.split("_")[0],
                            "download_type": self.download_type,
                            "provider": self.name.split("_")[-1],
                        },
                    },
                    "num_retry": response.meta.get("num_retry") + 1,
                },
            )
        else:
            yield {
                "raw_response": resp_json,
                "item_filepath": response.meta.get("item_filepath"),
                "cube_metadata": {"country": region},
                "success": False,
            }

    def fetch_catalogue_products(self, input_df: DataFrame):
        for _, row in input_df.iterrows():
            catalogue_id = str(row.catalogue_id).lower().strip("a")
            region = row.region
            product_limit = row.get("product_limit", 1000)

            catalogue_url = f"{CATALOGUE_WEB_SCHEMA.get(region.upper())}/{catalogue_id}?source=product_detail&enter_from=product_detail&enter_method=bread_crumbs"

            extracted_product_ids = []
            session = str(uuid.uuid4())  # create separate browser ID

            yield scrapy.Request(
                url=catalogue_url,
                method="GET",
                headers=CATALOGUE_HEADERS,
                callback=self.parse_catalogue_products,
                meta={
                    "catalogue_id": catalogue_id,
                    "region": region,
                    "extracted_product_ids": extracted_product_ids,
                    "product_limit": product_limit,
                    "selenium": {
                        "selenium": True,
                        "action": "load",
                        "session_id": session,
                    },
                    "request_type": "html",
                },
            )

    def get_catalogue_from_html(self, response):
        # get catalogue data from HTML response
        response_text = str(response.text)
        response_text = (
            {} or response.xpath('//script[@id="__MODERN_ROUTER_DATA__"]/text()').get()
        )

        try:
            resp_json = json.loads(response_text)
        except Exception:
            resp_json = {}  # so script does not fail and we can retry / catch failed json

        schema = None
        loader_data = {}

        # Determine schema key for loaderData
        if "loaderData" in resp_json:
            for key, value in resp_json["loaderData"].items():
                if value:
                    schema = key
                    break
            if schema:
                loader_data = resp_json["loaderData"].get(schema, {})

        components_map = loader_data.get("page_config", {}).get("components_map", [])

        bread_crumbs = {}
        categories_tab = {}
        homepage_products = {}

        component_dicts = {
            "bread_crumbs": bread_crumbs,
            "categories_tab": categories_tab,
            "homepage_products": homepage_products,
        }
        for component in components_map:
            if not isinstance(component, dict):
                continue

            component_type = component.get("component_type")
            if component_type in component_dicts:
                component_dicts[component_type].update(component.get("component_data"))

        category_info = homepage_products.get("categoryInfo")
        category_products = homepage_products.get("categoryProductsData")
        category_products["category_info"] = category_info
        category_products["bread_crumbs"] = bread_crumbs
        category_products["categories_tab"] = categories_tab

        resp_json = {"data": category_products}
        return resp_json

    def parse_catalogue_products(self, response):
        region = response.meta.get("region")
        catalogue_id = response.meta.get("catalogue_id")
        product_limit = response.meta.get("product_limit", 1000)

        api_pattern_response = response.meta.get("pattern_response", {})

        if response.meta.get("request_type") == "html":
            resp_json = self.get_catalogue_from_html(response)
            yield self.build_catalogue_item(resp_json, response)

        if api_pattern_response:
            resp_json = api_pattern_response
            yield self.build_catalogue_item(resp_json, response)

        if response.meta.get("no_more_pagination"):
            return

        yield scrapy.Request(
            url=response.url,
            method="GET",
            headers=CATALOGUE_HEADERS,
            callback=self.parse_catalogue_products,
            meta={
                "catalogue_id": catalogue_id,
                "region": region,
                "extracted_product_ids": response.meta.get("extracted_product_ids"),
                "product_limit": product_limit,
                "selenium": {
                    "selenium": True,
                    "action": "load_more",
                    "session_id": response.meta.get("selenium", {}).get("session_id"),
                },
                "request_type": "html",
            },
        )

    def build_catalogue_item(self, resp_json, response):
        # add list of product_ids in response to payload for pagination
        data = resp_json.get("data")
        product_list = data.get("productList")
        for product in product_list:
            product_id = product.get("product_id")
            response.meta.get("extracted_product_ids", []).append(product_id)

        region = response.meta.get("region")
        catalogue_id = response.meta.get("catalogue_id")
        item_filepath = f"{region}/{catalogue_id}/{catalogue_id}_{region}_{len(response.meta.get('extracted_product_ids'))}.json"

        # save data
        if data:
            return {
                "raw_response": resp_json,
                "item_filepath": item_filepath,
                "cube_metadata": {
                    "country": region,
                    "catalog_id": catalogue_id,
                },
                "success": True,
            }

        else:
            return {
                "raw_response": resp_json,
                "item_filepath": item_filepath,
                "cube_metadata": {
                    "country": region,
                    "catalog_id": catalogue_id,
                },
                "success": False,
            }
