import pandas as pd
from acdc_scrapy.parsers.base import BaseACDCParser
from datetime import datetime


class EchotikParser(BaseACDCParser):
    def seller_details(self):
        records = []
        for item in self.zip_loader.process():
            data = item.get("data")
            meta = item.get("meta")

            props = data.get("props")
            page_props = props.get("pageProps")
            seller_detail = page_props.get("shopDetailFromSSR", {})
            region = meta.filename.split("/")[-1].split("_")[-1].strip(".json")

            seller_id = seller_detail.get("seller_id")
            seller_name = seller_detail.get("seller_name")
            seller_rating = seller_detail.get("seller_rating")
            seller_type = seller_detail.get("seller_type", {}).get("name")
            seller_flag = seller_detail.get("sales_flag", {}).get("name")

            first_time = seller_detail.get("first_time")
            first_time_in_dt = datetime.fromtimestamp(first_time).strftime(
                "%Y-%m-%d %H:%M:%S"
            )

            influencer = seller_detail.get("influencer", {})
            if isinstance(influencer, list):
                for influencer in influencer:
                    username = influencer.get("unique_id")
                    total_followers_cnt = influencer.get("total_followers_cnt")
                    total_video_cnt = influencer.get("total_video_cnt")
                    total_digg_cnt = influencer.get("total_digg_cnt")

                    records.append(
                        {
                            "seller_id": seller_id,
                            "region": region,
                            "seller_name": seller_name,
                            "seller_rating": seller_rating,
                            "seller_type": seller_type,
                            "seller_flag": seller_flag,
                            "username": username,
                            "total_followers_cnt": total_followers_cnt,
                            "total_video_cnt": total_video_cnt,
                            "total_digg_cnt": total_digg_cnt,
                            "first_time": first_time,
                            "formatted_first_time": first_time_in_dt,
                        }
                    )
            else:
                username = influencer.get("unique_id")
                total_followers_cnt = influencer.get("total_follower_cnt")
                total_video_cnt = influencer.get("total_video_cnt")
                total_digg_cnt = influencer.get("total_digg_cnt")

                records.append(
                    {
                        "seller_id": seller_id,
                        "region": region,
                        "seller_name": seller_name,
                        "seller_rating": seller_rating,
                        "seller_type": seller_type,
                        "seller_flag": seller_flag,
                        "username": username,
                        "total_followers_cnt": total_followers_cnt,
                        "total_video_cnt": total_video_cnt,
                        "total_digg_cnt": total_digg_cnt,
                        "first_time": first_time,
                        "formatted_first_time": first_time_in_dt,
                    }
                )

        df = pd.DataFrame(records)
        df.drop_duplicates(subset=["seller_id"], inplace=True)

        return df
