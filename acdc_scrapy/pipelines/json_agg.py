import os
import json
import logging

from datetime import date

from acdc_scrapy import signals
from acdc_scrapy.items.core import ACDCRawResponseItem
from acdc_scrapy.spiders.base_spider import BaseACDCSpider
from acdc_scrapy.integrations.s3_handler import S3Handler

logger = logging.getLogger(__name__)

ACDC_DATA_DIR = os.environ.get("ACDC_DATA_DIR", "data")
JSONL_BUCKET = os.environ.get("JSONL_S3_BUCKET", "acdc-dev-env")
JSONL_MAX_SIZE = os.environ.get("JSONL_MAX_SIZE", 2 * 1024 * 1024 * 1024)
JSONL_DELETE = os.environ.get("JSONL_DELETE", 1)
JSONL_LOCAL_DIR = os.environ.get("JSONL_LOCAL_DIR", "jsonl_agg_files")
JSONL_LOCAL_DIR = os.path.join(ACDC_DATA_DIR, JSONL_LOCAL_DIR)


class S3JsonlPipeline:
    def __init__(
        self,
        s3_bucket: str,
        local_dir: str,
        max_file_size: int = 2 * 1024 * 1024 * 1024,
        delete_after_upload: bool = 0,
        date: str = str(date.today()),
    ):
        """
        :@param s3_bucket: The name of the S3 bucket where files will be uploaded
        :@param local_dir: The directory where JSONL files will be stored before uploading
        :@param max_file_size: The maximum file size in bytes (default is 2GB)
        """
        self.s3_client = S3Handler()
        self.s3_bucket = s3_bucket
        self.local_dir = local_dir
        self.max_file_size = max_file_size
        self.delete_after_upload = delete_after_upload
        self.date = date

    @classmethod
    def from_crawler(cls, crawler):
        """
        This method is called by Scrapy to instantiate the pipeline.

        :@param crawler: The Scrapy crawler object
        :return: An instance of S3JsonlPipeline with configurations from settings
        """
        pipeln = cls(
            s3_bucket=JSONL_BUCKET,
            local_dir=JSONL_LOCAL_DIR,
            delete_after_upload=JSONL_DELETE,
            max_file_size=JSONL_MAX_SIZE,
            date=str(date.today()),
        )
        crawler.signals.connect(
            pipeln.all_spider_closed, signal=signals.all_spider_closed
        )
        return pipeln

    def all_spider_closed(self, spider):
        self.get_latest_jsonl_file(spider, upload_latest=True)

    def process_item(
        self, item: ACDCRawResponseItem, spider: BaseACDCSpider
    ) -> ACDCRawResponseItem:
        jsonl_filepath = self.get_latest_jsonl_file(spider)

        # check that it item is successful
        if item.get("success"):
            logger.info(
                f"Addding item - {item.get('item_filepath')} to jsonl file: {jsonl_filepath}..."
            )

            with open(jsonl_filepath, "a") as file:
                line = json.dumps(dict(item)) + "\n"
                file.write(line)

        return item

    def get_latest_jsonl_file(
        self, spider: BaseACDCSpider, upload_latest: bool = False
    ):
        channel = spider.name.split("_")[0]
        download_type = spider.download_type
        year, month, day = self.date.split("-")

        jsonl_batch_folder = f"{self.date}/{channel}/{download_type}"
        jsonl_batch_folder = os.path.join(self.local_dir, jsonl_batch_folder)
        os.makedirs(jsonl_batch_folder, exist_ok=True)

        logger.info(f"Fetching Latest JSONL file in {jsonl_batch_folder}")

        jsonl_batch_files = [
            f for f in os.listdir(jsonl_batch_folder) if f.endswith(".jsonl")
        ]
        largest_file_number = max(
            [int(f.split("_file")[-1].split(".")[0]) for f in jsonl_batch_files],
            default=1,
        )
        jsonl_file = f"{jsonl_batch_folder}/{self.date}_file{largest_file_number}.jsonl"

        if upload_latest and os.path.exists(jsonl_file):
            s3_filepath = (
                f"request_type={download_type}/year={year}/month={month}/day={day}/"
            )
            self.s3_client.upload_to_s3(
                jsonl_file,
                bucket=self.s3_bucket,
                directory=s3_filepath,
            )
            return

        if os.path.exists(jsonl_file):
            current_file_size = os.path.getsize(jsonl_file)
        else:
            current_file_size = 0

        if current_file_size >= self.max_file_size:
            largest_file_number += 1
            new_jsonl_file = os.path.join(
                jsonl_batch_folder, f"{self.date}_file{largest_file_number}.jsonl"
            )
            open(new_jsonl_file, "a").close()

            s3_filepath = (
                f"request_type={download_type}/year={year}/month={month}/day={day}/"
            )
            successful_upload = self.s3_client.upload_to_s3(
                jsonl_file,
                bucket=self.s3_bucket,
                directory=s3_filepath,
            )
            # delete the old_jsonl_file if upload is successful
            if self.delete_after_upload and successful_upload:
                os.remove(jsonl_file)

            return new_jsonl_file

        return jsonl_file
