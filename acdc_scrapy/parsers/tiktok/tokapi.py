from datetime import datetime
from urllib.parse import urlparse, parse_qs
import logging

import pandas as pd
from acdc_scrapy.parsers.base import BaseACDCParser

logger = logging.getLogger(__name__)


def parser_main(data, username=None, region=None):
    product_details = []
    product_view_map = data.get("product_view_map", {})

    for key, value in product_view_map.items():
        product_list = value.get("product_list", [])

        for product in product_list:
            seller_id = None
            product_id = product.get("product_id")

            # some downloads have their product data in a string attribute `view`
            view = product.get("view")
            if not view:
                continue

            # we convert view to a dictionary so we can parse it
            view = view.replace("false", "False")  # replace false to python format
            view = eval(
                view
            )  # eval evaluates python expressions, in this case, convert string to dict,
            view = view.get("product_data")
            seller_id = view.get("seller_id", seller_id)

            # TODO: extract other attributes

            product_details.append(
                {
                    "username": username,
                    "seller_id": seller_id,
                    "product_id": product_id,
                    "region": region,
                }
            )
        return product_details


def parser_secondary(data, username=None, region=None):
    product_details = []
    product_list = data.get("products", {}).get("product_list", []) or data.get(
        "product_list", []
    )

    for product in product_list:
        seller_id = None

        product_id = product.get("product_id")

        pdp_schema = product.get("pdp_schema")
        if pdp_schema:
            parsed_url = urlparse(pdp_schema)
            query_params = parse_qs(parsed_url.query)
            visitors_params = query_params.get("visitReportParams", [None])[0]
            if visitors_params:
                visitors_params = eval(visitors_params)
                seller_id = visitors_params.get("seller_id")

        # TODO: extract other attributes

        product_details.append(
            {
                "username": username,
                "seller_id": seller_id,
                "product_id": product_id,
                "region": region,
            }
        )

    return product_details


class TokAPIParser(BaseACDCParser):
    def catalogue_products(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")
            meta = item.get("meta")

            product_list = data.get("data").get("productList")
            category_info = data.get("data", {}).get("category_info")
            category_id = category_info.get("category_id")
            category_level = category_info.get("category_level")
            is_leaf = category_info.get("is_leaf")
            parent_caregory_id = category_info.get("parent_category_id")
            category_name = category_info.get("category_name")
            category_name_en = category_info.get("category_name_en")
            region = meta.filename.split("/")[-3]
            catalogue_id = meta.filename.split("/")[-2]

            for product in product_list:
                product_id = product.get("product_id")
                title = product.get("title")

                product_price_info = product.get("product_price_info")
                sku_id = product_price_info.get("sku_id")
                currency_name = product_price_info.get("currency_name")
                currency_symbo = product_price_info.get("currency_symbol")
                sale_price_decimal = product_price_info.get("sale_price_decimal")
                origin_price_decimal = product_price_info.get("origin_price_decimal")
                discount_decimal = product_price_info.get("discount_decimal")
                discount_format = product_price_info.get("discount_format")

                rating = product.get("rate_info", {}).get("score")
                review_count = product.get("rate_info", {}).get("review_count")

                sold_count = product.get("sold_info").get("sold_count")

                seller_id = product.get("seller_info").get("seller_id")
                shop_name = product.get("seller_info").get("shop_name")

                canonical_url = product.get("seo_url").get("canonical_url")
                updated_at = product.get("seo_url").get("updated_at")

                records.append(
                    {
                        "catalogue_id": catalogue_id,
                        "region": region,
                        "product_id": product_id,
                        "title": title,
                        "sku_id": sku_id,
                        "currency_name": currency_name,
                        "currency_symbo": currency_symbo,
                        "sale_price_decimal": sale_price_decimal,
                        "origin_price_decimal": origin_price_decimal,
                        "discount_decimal": discount_decimal,
                        "discount_format": discount_format,
                        "rating": rating,
                        "review_count": review_count,
                        "sold_count": sold_count,
                        "seller_id": seller_id,
                        "shop_name": shop_name,
                        "canonical_url": canonical_url,
                        "updated_at": updated_at,
                        "category_id": category_id,
                        "category_level": category_level,
                        "is_leaf": is_leaf,
                        "parent_caregory_id": parent_caregory_id,
                        "category_name": category_name,
                        "category_name_en": category_name_en,
                    }
                )

        df = pd.DataFrame(records, dtype=str)
        df.drop_duplicates(
            subset=["catalogue_id", "region", "product_id"], inplace=True
        )

        return df

    def user_details(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")
            meta = item.get("meta")

            user = data.get("user")
            region = meta.filename.split("/")[-1].split("_")[-1].strip(".json")

            username = user.get("unique_id")
            follower_count = user.get("follower_count")
            following_count = user.get("following_count")
            category = user.get("category")
            total_favorited = user.get("total_favorited")
            signature = user.get("signature")
            user_id = user.get("uid")

            tab_settings = user.get("tab_settings", {})

            shop_tab = tab_settings.get("shop_tab", {})
            has_shop_tab = shop_tab.get("show_shop_tab")
            shop_schema = shop_tab.get("shop_schema_v2")

            if shop_schema:
                parsed_schema = urlparse(shop_schema)
                query_params = parse_qs(parsed_schema.query)
                seller_id = query_params.get("sellerId", [None])[0]
            else:
                seller_id = None

            records.append(
                {
                    "username": username,
                    "region": region,
                    "user_id": user_id,
                    "seller_id": seller_id,
                    "has_shop_tab": has_shop_tab,
                    "shop_tab_info": shop_tab,
                    "follower_count": follower_count,
                    "following_count": following_count,
                    "total_favorited": total_favorited,
                    "category": category,
                    "signature": signature,
                }
            )

        df = pd.DataFrame(records, dtype=str)
        df.drop_duplicates(subset=["user_id", "username"], inplace=True)

        return df

    def username_products_lite(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")
            meta = item.get("meta")

            username = meta.filename.split("/")[-2]

            region = meta.filename.split("/")[-1].split("_")[-1].strip(".json")

            data = data.get("data")
            file_data = parser_main(data, username, region) or parser_secondary(
                data, username, region
            )

            records += file_data

        df = pd.DataFrame(records, dtype=str)
        df.drop_duplicates(subset=["product_id", "username"], inplace=True)

        return df

    def product_skus(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")
            meta = item.get("meta")

            try:
                seller_id = data.get("seller_id")
                product_id = data.get("product_id")
                region = meta.filename.split("/")[-1].split("_")[-1].strip(".json")

                products = data.get("data", {}).get("products", [])
                product_details = products[0] if products else {}

                if not product_details:
                    product_details = data.get("product_details")
                    product_details = product_details[0] if product_details else {}

                product_id = product_details.get("product_id", product_id)
                seller_id = product_details.get("seller").get("seller_id")
                seller_name = product_details.get("seller").get("name")
                product_base = product_details.get("product_base")
                title = product_base.get("title")
                sold_count = product_base.get("sold_count")
                price = product_base.get("price", {})

                original_price = price.get("original_price")
                real_price = price.get("real_price")
                discount = price.get("discount")
                currency = price.get("currency")
                min_sku_price = price.get("min_sku_price")
                min_sku_original_price = price.get("min_sku_original_price")
                max_sku_price = price.get("max_sku_price")
                max_sku_original_price = price.get("max_sku_original_price")
                currency_symbol = price.get("currency_symbol")

                skus = product_details.get("skus")
                sku_count = len(skus)

                sales_prop = product_details.get("sale_props")
                sales_prop_count = len(sales_prop)

                product_detail_review = product_details.get("product_detail_review", {})
                review_count = product_detail_review.get("review_count")
                product_rating = product_detail_review.get("product_rating")

                category_info = product_details.get("category_info")

                cat_id_list = []
                cat_name_list = []

                for cat in category_info:
                    cat_level = cat.get("level")
                    cat_id = cat.get("category_id")
                    cat_name = cat.get("category_name")

                    cat_id_list.insert((int(cat_level) - 1), cat_id)
                    cat_name_list.insert((int(cat_level) - 1), cat_name)

                category_id_breadcrumb = " > ".join(cat_id_list)
                category_name_breadcrumb = " > ".join(cat_name_list)

                for sku in skus:
                    sku_id = sku.get("sku_id")
                    sku_specs = []
                    sku_sale_props = sku.get("sku_sale_props")
                    for sku_prop in sku_sale_props:
                        prop_name = sku_prop.get("prop_name")
                        prop_value = sku_prop.get("prop_value")

                        sku_spec = f"{prop_name}: {prop_value}"
                        sku_specs.append(sku_spec)

                    sku_specs_str = "; ".join(sku_specs)
                    price = sku.get("price")
                    if price:
                        original_price = price.get("original_price")
                        real_price = price.get("real_price", {}).get("price_str")
                        discount = price.get("discount")

                    records.append(
                        {
                            "seller_id": seller_id,
                            "seller_name": seller_name,
                            "region": region,
                            "product_id": product_id,
                            "title": title,
                            "sku_id": sku_id,
                            "sku_specs": sku_specs_str,
                            "sold_count": sold_count,
                            "original_price": original_price,
                            "real_price": real_price,
                            "discount": discount,
                            "currency": currency,
                            "min_sku_price": min_sku_price,
                            "min_sku_original_price": min_sku_original_price,
                            "max_sku_price": max_sku_price,
                            "max_sku_original_price": max_sku_original_price,
                            "currency_symbol": currency_symbol,
                            "sku_count": sku_count,
                            "sales_prop_count": sales_prop_count,
                            "review_count": review_count,
                            "product_rating": product_rating,
                            "category_id_breadcrumb": category_id_breadcrumb,
                            "category_name_breadcrumb": category_name_breadcrumb,
                        }
                    )
            except Exception as e:
                logger.info(f"Error processing {meta.filename}: {e}")

        df = pd.DataFrame(records, dtype=str)
        df.drop_duplicates(subset=["product_id", "seller_id", "sku_id"], inplace=True)

        return df

    def product_reviews(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")
            meta = item.get("meta")

            region = meta.filename.split("/")[2]
            product_id = meta.filename.split("/")[-1].split("_")[0]

            data = data.get("data")
            review_items = data.get("review_items", [])
            product_rating = data.get("product_rating")

            for item in review_items:
                review = item.get("review")
                review_id = review.get("review_id")
                rating = review.get("rating")
                display_text = review.get("display_text")
                review_timestamp = review.get("review_timestamp")
                review_timestamp_fmt = review.get("review_timestamp_fmt")
                review_timestamp_eng = datetime.fromtimestamp(
                    int(review_timestamp) / 1000
                ).strftime("%Y-%m-%d %H:%M:%S")
                has_origin_text = review.get("has_origin_text")

                sku_id = item.get("sku_id")
                sku_specification = item.get("sku_specification")
                digg_count = item.get("digg_count")
                review_source_name = item.get("review_source_name")
                product_id = item.get("product_id") or product_id
                is_anonymous = item.get("is_anonymous")
                is_local = item.get("is_local")

                review_user = item.get("review_user", {})
                review_username = review_user.get("name")
                review_user_id = review_user.get("user_id")

                records.append(
                    {
                        "product_id": product_id,
                        "region": region,
                        "review_id": review_id,
                        "sku_id": sku_id,
                        "sku_specification": sku_specification,
                        "rating": rating,
                        "display_text": display_text,
                        "review_timestamp": review_timestamp,
                        "review_timestamp_eng": review_timestamp_eng,
                        "review_timestamp_fmt": review_timestamp_fmt,
                        "has_origin_text": has_origin_text,
                        "digg_count": digg_count,
                        "review_username": review_username,
                        "review_user_id": review_user_id,
                        "review_source_name": review_source_name,
                        "is_anonymous": is_anonymous,
                        "is_local": is_local,
                        "product_rating": product_rating,
                    }
                )

        df = pd.DataFrame(records, dtype=str)
        df.drop_duplicates(
            subset=["product_id", "review_id"],
            inplace=True,
        )

        return df

    def seller_details(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")
            meta = item.get("meta")

            region = meta.filename.split("/")[2]
            seller_id = meta.filename.split("/")[-1].split("_")[0]

            data = data.get("data")
            shop = data.get("shop")

            shop_name = shop.get("shop_name")

            shop_rating = shop.get("shop_rating")
            sold_count = shop.get("sold_count")
            on_sell_product_count = shop.get("on_sell_product_count")
            review_count = shop.get("review_count")

            store_label = shop.get("store_label", {})
            official_label = store_label.get("official_label", {})
            official_label_text = official_label.get("label_type_str", "")
            is_mall_shop = "mall" in official_label_text
            display_sold_count = shop.get("display_sold_count")
            display_on_sell_product_count = shop.get("display_on_sell_product_count")
            exp_rate_percentile = shop.get("exp_rate_percentile")

            creator_list = data.get("creator_list", [])
            for creator in creator_list:
                user_id = creator.get("user_id")
                creator_name = creator.get("user_name")
                role = creator.get("role")
                records.append(
                    {
                        "seller_id": seller_id,
                        "region": region,
                        "shop_name": shop_name,
                        "sold_count": sold_count,
                        "shop_rating": shop_rating,
                        "review_count": review_count,
                        "on_sell_product_count": on_sell_product_count,
                        "official_label_text": official_label_text,
                        "is_mall_shop": is_mall_shop,
                        "display_sold_count": display_sold_count,
                        "display_on_sell_product_count": display_on_sell_product_count,
                        "exp_rate_percentile": exp_rate_percentile,
                        "user_id": user_id,
                        "creator_name": creator_name,
                        "role": role,
                    }
                )
            if not creator_list:
                records.append(
                    {
                        "seller_id": seller_id,
                        "region": region,
                        "shop_name": shop_name,
                        "sold_count": sold_count,
                        "shop_rating": shop_rating,
                        "review_count": review_count,
                        "on_sell_product_count": on_sell_product_count,
                        "official_label_text": official_label_text,
                        "is_mall_shop": is_mall_shop,
                        "display_sold_count": display_sold_count,
                        "display_on_sell_product_count": display_on_sell_product_count,
                        "exp_rate_percentile": exp_rate_percentile,
                        "user_id": None,
                        "creator_name": None,
                        "role": None,
                    }
                )

        df = pd.DataFrame(records, dtype=str)
        df.drop_duplicates(subset=["seller_id", "user_id"], inplace=True)
        return df

    def keyword_products(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")
            meta = item.get("meta")

            region = meta.filename.split("/")[-3]
            keyword = meta.filename.split("/")[-2]
            page = meta.filename.split("/")[-1].split("_")[-1].split(".")[0]

            ecom_items = data.get("e_com_items", [])
            if not ecom_items:
                continue

            for item in ecom_items:
                product_info = item.get("product_info", {})
                if not product_info:
                    continue

                product_id = product_info.get("product_id")
                title = product_info.get("title")

                source = product_info.get("source")
                seller_product_info = {} or product_info.get("seller_product_info", {})
                seller_id = seller_product_info.get("seller_id")
                seller_name = seller_product_info.get("seller_name")
                shop_creator_info = {} or seller_product_info.get(
                    "shop_creator_info", {}
                )
                user_id = shop_creator_info.get("user_id")

                sold_count = product_info.get("sold_count")
                global_sold_count = product_info.get("global_sold_count")
                price = product_info.get("price")
                currency = product_info.get("currency")
                currency_symbol = product_info.get("currency_symbol")
                format_price = product_info.get("format_price")
                celling_price = product_info.get("celling_price")
                floor_price = product_info.get("floor_price")
                discount = product_info.get("discount")
                product_rating = product_info.get("product_rating")
                review_count = product_info.get("review_count")
                sku_ids = product_info.get("sku_ids")

                records.append(
                    {
                        "keyword": keyword,
                        "region": region,
                        "product_id": product_id,
                        "title": title,
                        "seller_id": seller_id,
                        "seller_name": seller_name,
                        "user_id": user_id,
                        "sold_count": sold_count,
                        "global_sold_count": global_sold_count,
                        "price": price,
                        "currency": currency,
                        "currency_symbol": currency_symbol,
                        "format_price": format_price,
                        "celling_price": celling_price,
                        "floor_price": floor_price,
                        "discount": discount,
                        "product_rating": product_rating,
                        "review_count": review_count,
                        "sku_ids": sku_ids,
                        "source": source,
                        "page": page,
                    }
                )

        df = pd.DataFrame(records, dtype=str)
        df.drop_duplicates(
            subset=["keyword", "product_id", "seller_id", "user_id"],
            inplace=True,
        )

        df.sort_values(
            by=["region", "keyword", "sold_count"],
            inplace=True,
        )
        return df


if __name__ == "__main__":
    # /home/stephen/Documents/CUBE_ASIA/acdc_scrapy/data/tiktok_tokapi_downloads/Tiktok_Tokapi-Keyword_Products-Adhoc_2024-11-28_21_56.zip
    # Move to top if acdc_scrapy Module import error
    # import sys
    # from pathlib import Path

    # # Add the acdc_scrapy  path to sys.path
    # base_path = Path(__file__).resolve().parents[3]
    # sys.path.append(str(base_path))

    # Test out parsing code after inputing zip_filepath and download methon
    zip_filepath = input("Input the zip filepath you want to parse: ")
    download_method = input("Input the download method to parse:")

    parser = TokAPIParser(zip_filepath)
    df = parser.parse(download_method)
    df.to_csv(f"tokap-{download_method}-2.csv", index=None)
