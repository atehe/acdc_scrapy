import pandas as pd
from acdc_scrapy.parsers.base import BaseACDCParser


class FastMossParser(BaseACDCParser):
    def seller_details(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")

            fastmoss_data = {} or data.get("data", {})

            seller_id = fastmoss_data.get("seller_id")
            product_count = fastmoss_data.get("product_count")
            total_product_count = fastmoss_data.get("total_product_count")
            region = fastmoss_data.get("region")
            currency = fastmoss_data.get("currency")
            sold_count = fastmoss_data.get("sold_count")
            sale_amout = fastmoss_data.get("sale_amount")
            category_id = fastmoss_data.get("category_id")
            min_good_price_amount = fastmoss_data.get("min_good_price_amount")
            max_good_price_amount = fastmoss_data.get("max_good_price_amount")
            shop_name = fastmoss_data.get("shop_name")
            shop_category_name = fastmoss_data.get("shop_category_name")

            isshop = fastmoss_data.get("is_sshop")

            shop_rate = fastmoss_data.get("shop_rate", {})
            shop_rating = shop_rate.get("shop_rating")
            delivery_rate = shop_rate.get("delivery_rate")
            response_rate = shop_rate.get("response_rate")
            outperform_rate = shop_rate.get("outperform_rate")
            positive_feedback_rate = shop_rate.get("positive_feedback_rate")

            ctime = fastmoss_data.get("ctime")
            m_time = fastmoss_data.get("mtime")

            shop_authors = fastmoss_data.get("shop_author", {})
            if isinstance(shop_authors, dict):
                shop_authors = [shop_authors]

            for shop_author in shop_authors:
                user_id = shop_author.get("uid")
                username = shop_author.get("unique_id")
                follower_count = shop_author.get("follower_count")
                aweme_count = shop_author.get("aweme_count")
                user_region = shop_author.get("region")

                records.append(
                    {
                        "seller_id": seller_id,
                        "region": region,
                        "product_count": product_count,
                        "total_product_count": total_product_count,
                        "currency": currency,
                        "sold_count": sold_count,
                        "sale_amout": sale_amout,
                        "category_id": category_id,
                        "min_good_price_amount": min_good_price_amount,
                        "max_good_price_amount": max_good_price_amount,
                        "shop_name": shop_name,
                        "shop_category_name": shop_category_name,
                        "user_id": user_id,
                        "username": username,
                        "follower_count": follower_count,
                        "aweme_count": aweme_count,
                        "user_region": user_region,
                        "is_sshop": isshop,
                        "shop_rating": shop_rating,
                        "delivery_rate": delivery_rate,
                        "response_rate": response_rate,
                        "outperform_rate": outperform_rate,
                        "positive_feedback_rate": positive_feedback_rate,
                        "mtime": m_time,
                        "ctime": ctime,
                    }
                )
            if not shop_authors:
                records.append(
                    {
                        "seller_id": seller_id,
                        "region": region,
                        "product_count": product_count,
                        "total_product_count": total_product_count,
                        "currency": currency,
                        "sold_count": sold_count,
                        "sale_amout": sale_amout,
                        "category_id": category_id,
                        "min_good_price_amount": min_good_price_amount,
                        "max_good_price_amount": max_good_price_amount,
                        "shop_name": shop_name,
                        "shop_category_name": shop_category_name,
                        "user_id": None,
                        "username": None,
                        "follower_count": None,
                        "aweme_count": None,
                        "user_region": None,
                        "is_sshop": isshop,
                        "shop_rating": shop_rating,
                        "delivery_rate": delivery_rate,
                        "response_rate": response_rate,
                        "outperform_rate": outperform_rate,
                        "positive_feedback_rate": positive_feedback_rate,
                        "ctime": ctime,
                        "mtime": m_time,
                    }
                )

        df = pd.DataFrame(records)
        df.drop_duplicates(subset=["seller_id", "user_id"], inplace=True)
        return df
