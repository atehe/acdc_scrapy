import os
import zipfile
import json
import logging
import urllib.parse

import pandas as pd

from acdc_scrapy.integrations.s3_handler import S3Handler

logger = logging.getLogger(__name__)


BUCKET = os.environ.get("S3_BUCKET")


class ZipLoader:
    def __init__(self, filepath, load_failed=False):
        self.filepath = filepath
        self.load_failed = load_failed

    def process(self):
        with zipfile.ZipFile(self.filepath, "r") as zip_ref:
            for member in zip_ref.infolist():
                if not member.filename.endswith(".json"):
                    continue

                if not self.load_failed:
                    if "failed" in member.filename:
                        continue

                with zip_ref.open(member) as file:
                    try:
                        data = json.load(file)
                    except json.decoder.JSONDecodeError:
                        logger.error(f"Error decoding {member.filename}")
                        continue

                    if not data:
                        continue

                    if "cube_metadata" in data:
                        data = data.get("data", {})

                    yield {"data": data, "meta": member}


class BaseACDCParser:
    def __init__(self, filepath: str):
        # If filepath not in local
        # - get filename without path
        # - check filename in s3 bucket
        # - download data from there and use that as filepath to parse
        if not os.path.exists(filepath):
            s3_client = S3Handler()

            if filepath.startswith("http"):
                filepath = urllib.parse.unquote(filepath)
                filename = filepath.split("&")[-1].replace("prefix=", "")

            else:
                filename = filepath.split("/")[-1]

            downloaded_files = s3_client.download_files(filename, bucket=BUCKET)
            if not downloaded_files:
                raise FileNotFoundError(
                    f"File {filename} not found in local and S3 bucket"
                )

            filepath = downloaded_files[0]

        self.filepath = filepath
        self.zip_loader = ZipLoader(filepath)

    def parse(self, download_method: str) -> pd.DataFrame:
        if not hasattr(self, download_method):
            raise NotImplementedError(
                f"Method {download_method} not implemented in {self.__class__.__name__}"
            )

        logger.info(f"Parsing {download_method} from {self.filepath.split('/')[-1]}...")
        return getattr(self, download_method)()

    # parse methods are gotten from available download methods
    def product_details(self):
        raise NotImplementedError("Function to parse product_details not Implemented")

    def product_reviews(self):
        raise NotImplementedError("Function to parse product_reviews not Implemented")

    def product_trend(self):
        raise NotImplementedError("Function to parse product_trend not Implemented")

    def product_category(self):
        raise NotImplementedError("Function to parse product_category not Implemented")

    def seller_category_products(self):
        raise NotImplementedError(
            "Function to parse seller_category_products not Implemented"
        )

    def username_products(self):
        raise NotImplementedError("Function to parse username_products not Implemented")

    def seller_products(self):
        raise NotImplementedError("Function to parse seller_products not Implemented")

    def seller_details(self):
        raise NotImplementedError("Function to parse seller_details not Implemented")

    def user_details(self):
        raise NotImplementedError("Function to parse user_details not Implemented")

    def keyword_products(self):
        raise NotImplementedError("Function to parse keyword_products not Implemented")
