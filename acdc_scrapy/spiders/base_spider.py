import os
import re
import pandas as pd
from datetime import datetime

import scrapy
from scrapy.exceptions import IgnoreRequest

from acdc_scrapy import signals
from acdc_scrapy.utils.helpers import is_float
from acdc_scrapy.items.core import ACDCRawResponseItem
from acdc_scrapy.utils.input import read_input_data


class BaseACDCSpider(scrapy.Spider):
    def __init__(
        self,
        *args,
        download_type: str,
        download_prefix: str = None,
        project: str = None,
        mail_subject: str = None,
        regions: str = None,
        gsheet_url: str = None,
        gsheet_name: str = "Sheet1",
        input_s3_url: str = None,
        request_type: str = "Adhoc",
        task_id: str = datetime.now().strftime("%Y-%m-%d_%H_%M"),
        concurrency: int = 16,
        hermes_batch_id: int = 0,
        requested_by: str = None,
        stats_file: str = None,
        coverage_limit: float = None,
        requests_per_minute: int = None,
        parse_download: int = 0,
        frequency: str = None,
        multiprocessing_input: dict = {},
        check_availability: int = 0,
        **kwargs,
    ):
        """
        Base spider containing collection of methods used for ACDC

        @param download_type: Type of download to run
        @param gsheet_url: Input data gotten from Google sheet
        @param request_type: Recurring or adhoc request
        @param project: Project for which download is for
        @param mail_subject: Mail subject of the download request
        @param download_prefix: Prefix name of download
        @param task_id: Unique identifier of the initiated download
        @param hermes_batch_id: Heremes batch ID containing input Data, scraper picks from hermes rather tha gsheet if it is more than 0
        @param coverage_limit: coverage percentage at whish spider should delete the downloaded data
        @param stats_file: File to store the download details as a json
        @param requested_by: User whom requested the download
        @param concurrency: Concurrency to use for the download
        @param regions: Regions the download is for
        @param requests_per_minute: Requests per minute which the provider accepts (prevents ratelimiting)
        @param multiprocessing_input: Dictionary containing input dataframe and input count and pool size of multiprocessing run
        """
        self.download_methods = {
            "product_skus": self.fetch_product_skus,
            "product_reviews": self.fetch_product_reviews,
            "product_trend": self.fetch_product_trend,
            "product_category": self.fetch_product_category,
            "seller_category_products": self.fetch_seller_category_products,
            "username_products": self.fetch_username_products,
            "seller_products": self.fetch_seller_products,
            "seller_details": self.fetch_seller_details,
            "user_details": self.fetch_user_details,
            "keyword_products": self.fetch_keyword_products,
            "catalogue_products": self.fetch_catalogue_products,
        }
        all_download_types = "\n-" + "\n-".join(self.download_methods.keys())

        if download_type not in self.download_methods:
            raise NotImplementedError(
                f"Invalid download_type provided - {download_type}.\nPlease specify a download_type from: {all_download_types}"
            )

        super(BaseACDCSpider, self).__init__(*args, **kwargs)

        self.input_count = 0
        self.download_type = download_type
        self.task_id = task_id
        self.project = project.strip("[]").upper() if project else None
        self.mail_subject = mail_subject
        self.regions = regions or ""

        self.request_type = request_type

        if self.request_type.lower() == "adhoc":
            self.frequency = "adhoc"
        elif not frequency:
            raise Exception("Frequency is needed for Recurring download")
        else:
            self.frequency = frequency

        # loading data attributes
        self.gsheet_url = gsheet_url
        self.gsheet_name = gsheet_name
        self.hermes_batch_id = hermes_batch_id
        self.input_s3_url = input_s3_url

        self.requested_by = requested_by
        self.stats_file = stats_file
        self.coverage_limit = (
            float(coverage_limit)
            if coverage_limit and is_float(coverage_limit)
            else None
        )
        self.coverage = None
        self.requests_per_minute = requests_per_minute
        self.concurrency = concurrency

        # Needed by raw response pipeline to know where to store the downloads
        self.download_prefix = download_prefix or self.generate_download_prefix()

        data_folder = os.environ.get("ACDC_DATA_DIR", "./data")
        self.base_dir = f"{data_folder}/{self.name}_downloads"
        self.download_folder = f"{self.download_prefix}_{self.task_id}"  # unique folder to store download based on task_id
        self.download_folder = os.path.join(
            self.base_dir,
            self.download_folder,
        )
        self.download_dir = os.path.join(self.download_folder, self.download_type)
        self.tracking_file = f"{self.download_folder}/scraped.csv"
        os.makedirs(self.download_dir, exist_ok=True)

        # Used by parsing extension
        self.parse_download = int(parse_download)
        self.parsed_data_url = None

        self.download_archive = None
        self.s3_url = None

        self.check_abailability = int(check_availability)

        # muliprocessing variables
        self.multiprocessing_input = multiprocessing_input
        self.multiprocessing_pool_size = multiprocessing_input.get("pool_size", 1)
        self.multiprocessing_task_file = (
            f"{self.download_prefix}_processes_{self.task_id}"
        )
        self.multiprocessing_task_file = os.path.join(
            self.base_dir, self.multiprocessing_task_file
        )
        if os.path.exists(self.multiprocessing_task_file):
            os.remove(self.multiprocessing_task_file)

    def generate_download_prefix(self):
        channel = self.name.split("_")[0].title()
        provider = self.name.split("_")[1].lower()
        request_type = self.request_type.lower()
        download_type = self.download_type.lower().replace("_", "-")

        regions = re.sub(r"[\[\]\s+]", "", self.regions).upper().split(",")
        regions = "-".join(regions)

        prefix = (
            f"{channel}_{download_type}_one-time_{regions}_1x_{provider}_{request_type}"
        )
        return prefix

    def start_requests(self):
        """
        Entry point of fetcher, typically, it reads the input to a df from any
        source (gsheet, hermes, csv)
        Routes input to appropraite download method
        """

        if self.multiprocessing_input:
            input_df = self.multiprocessing_input.get("input_df")
            self.input_count = self.multiprocessing_input.get("input_count")
            self.region_input_count = self.multiprocessing_input.get(
                "region_input_count"
            )
            self.logger.info(
                f"Fetching data from multiprocessing input with {self.input_count} records, each batch with {len(input_df)} items"
            )

        else:
            input_df = read_input_data(
                self.hermes_batch_id,
                self.gsheet_url,
                self.gsheet_name,
                self.input_s3_url,
            )

            input_df.drop_duplicates(inplace=True)
            self.input_count = len(input_df)
            self.region_input_count = input_df["region"].value_counts().to_dict()

        if self.download_type in self.download_methods:
            yield from self.download_methods[self.download_type](input_df)

        else:
            raise Exception(
                f"Invalid download_type provided - {self.download_type}. Please specify a valid download_type argument."
            )

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)

        # Scrapy settings for current spider run
        if "concurrency" in kwargs:
            spider.settings.set(
                "CONCURRENT_REQUESTS", kwargs["concurrency"], priority="spider"
            )

        if "requests_per_minute" in kwargs and kwargs["requests_per_minute"]:
            spider.settings.set(
                "DOWNLOAD_DELAY",
                60 / int(kwargs["requests_per_minute"]),
                priority="spider",
            )

        # Enable/Disable MetadataPipeline dynamically
        enable_metadata = kwargs.get("enable_metadata", "true").lower() == "true"
        item_pipelines = spider.settings.getdict("ITEM_PIPELINES")

        if enable_metadata:
            item_pipelines["acdc_scrapy.pipelines.metadata.MetadataPipeline"] = 200
        else:
            item_pipelines.pop("acdc_scrapy.pipelines.metadata.MetadataPipeline", None)

        spider.settings.set("ITEM_PIPELINES", item_pipelines, priority="spider")

        return spider

    def all_spider_closed(self):
        # Send the custom signal to trigger extensions
        self.crawler.signals.send_catch_log(
            signal=signals.all_spider_closed, spider=self
        )

    def generate_item_filepath(self, item: ACDCRawResponseItem):
        """
        Generate the file path to save downloads based on the success status and item.
        """
        item_filepath = item.get("item_filepath")

        if not item_filepath:
            raise Exception("Item filepath can't be empty")

        # Determine the file path based on the success status of the item
        filepath = (
            os.path.join(
                self.download_dir,
                "output",
                item_filepath,
            )
            if item.get("success")
            else os.path.join(
                self.download_dir,
                "failed",
                item_filepath,
            )
        )

        return filepath

    def add_to_scraped(self, unique_id: str, region: str = "all"):
        """
        Add unique_id to the tracking file, used to get download coverage
        """

        scraped_df = pd.DataFrame([{"unique_id": unique_id, "region": region}])
        scraped_df.to_csv(
            self.tracking_file,
            mode="a",
            index=None,
            header=not os.path.exists(self.tracking_file),
        )

    def handle_error(self, failure):
        request = failure.request

        if failure.check(IgnoreRequest) and request.meta.get("already_scraped"):
            self.logger.debug(f"Ignoring request: {request.url}")
        else:
            self.logger.error(f"Request to {request.url} failed: {failure}")

    def fetch_product_skus(self, input_df: pd.DataFrame):
        raise NotImplementedError(
            f"Method to fetch product details not implemented in {self.name}"
        )

    def fetch_product_reviews(self, input_df: pd.DataFrame):
        raise NotImplementedError(
            f"Method to fetch product reviews not implemented in {self.name}"
        )

    def fetch_username_products(self, input_df: pd.DataFrame):
        raise NotImplementedError(
            f"Method to fetch username product not implemented in {self.name}"
        )

    def fetch_seller_products(self, input_df: pd.DataFrame):
        raise NotImplementedError(
            f"Method to fetch seller products not implemented in {self.name}"
        )

    def fetch_product_trend(self, input_df: pd.DataFrame):
        raise NotImplementedError(
            f"Method to fetch product trend not implemented in {self.name}"
        )

    def fetch_seller_category_products(self, input_df: pd.DataFrame):
        raise NotImplementedError(
            f"Method to category products not implemented in {self.name}"
        )

    def fetch_product_category(self, input_df: pd.DataFrame):
        raise NotImplementedError(
            f"Method to fetch product category not implemented in {self.name}"
        )

    def fetch_seller_details(self, input_df):
        raise NotImplementedError(
            f"Method to fetch seller details not implemented in {self.name}"
        )

    def fetch_user_details(self, input_df):
        raise NotImplementedError(
            f"Method to fetch user details not implemented in {self.name}"
        )

    def fetch_keyword_products(self, input_df):
        raise NotImplementedError(
            f"Method to fetch keyword products not implemented in {self.name}"
        )

    def fetch_catalogue_products(self, input_df):
        raise NotImplementedError(
            f"Method to fetch catalogue products not implemented in {self.name}"
        )
