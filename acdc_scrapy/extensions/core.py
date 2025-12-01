import os
import json
import shutil
import logging
from datetime import datetime, date

import pandas as pd
from scrapy.exceptions import NotConfigured

from acdc_scrapy import signals
from acdc_scrapy.spiders.base_spider import BaseACDCSpider
from acdc_scrapy.integrations.gsheet_handler import SheetHandler
from acdc_scrapy.integrations.s3_handler import S3Handler

logger = logging.getLogger(__name__)

DOWNLOAD_TRACKER_SHEET = os.environ.get("DOWNLOAD_TRACKER_SHEET")
S3_BUCKET = os.environ.get("S3_BUCKET")


class ACDCDownloadToS3:
    """
    Extension to zip and send download to S3 once it is completed
    """

    def __init__(self):
        self.s3 = S3Handler()

    @classmethod
    def from_crawler(cls, crawler):
        ext = cls()
        crawler.signals.connect(ext.all_spider_closed, signal=signals.all_spider_closed)
        return ext

    def all_spider_closed(self, spider: BaseACDCSpider):
        download_folder = getattr(spider, "download_folder", None)
        task_id = getattr(spider, "task_id", None)

        if not download_folder or not task_id:
            logger.error("download_folder or task_id not found in the spider.")
            raise NotConfigured

        spider.download_archive = self.archive_download(download_folder, task_id)
        spider.s3_url = self.send_download_to_s3(S3_BUCKET, spider)

        logger.info("Sent %s download to s3", spider.name)

    def archive_download(self, download_folder: str, task_id: str):
        # - Strip task_id out of download folder name
        # - Zip download to stripped name with current date time
        output_filename = f"{download_folder.replace(task_id, '')}{datetime.now().strftime('%Y-%m-%d_%H_%M')}"
        logger.debug(f"Zipping Download: {download_folder} to {output_filename}")
        shutil.make_archive(output_filename, "zip", download_folder)

        download_archive = f"{output_filename}.zip"
        return download_archive

    def send_download_to_s3(self, bucket: str, spider: BaseACDCSpider):
        logger.info(
            f"Sending download to s3 bucket - {spider.download_archive} - {bucket}"
        )
        prefix = f"file_type=json/channel={spider.name.split('_')[0]}/request_type={spider.download_type.replace('_', '-')}"
        s3_url = self.s3.upload_to_s3(spider.download_archive, bucket, directory=prefix)
        logger.info(f"Download uploaded to {s3_url}")
        return s3_url


class ACDCDownloadComplete:
    """
    Download Complete Actions
    - Register download complete in tracking Gsheet
    - Save download details to stats file
    - Delete download files if coverage is greater than minimum coverage
    """

    def __init__(self):
        self.gsheet = SheetHandler()

    @classmethod
    def from_crawler(cls, crawler):
        ext = cls()
        crawler.signals.connect(ext.all_spider_closed, signal=signals.all_spider_closed)
        return ext

    def all_spider_closed(self, spider: BaseACDCSpider):
        if os.path.exists(spider.tracking_file):
            with open(spider.tracking_file) as f:
                scraped_items = f.read().split("\n")
                scraped_items_count = len(set(scraped_items))

            spider.coverage = f"{scraped_items_count}/{spider.input_count}"

            scraped_df = pd.read_csv(spider.tracking_file)
            scraped_regions_count = scraped_df["region"].value_counts().to_dict()

            spider.region_coverage = {}

            for region, total in spider.region_input_count.items():
                scraped_region = scraped_regions_count.get(region, 0)
                spider.region_coverage[region] = f"{scraped_region} / {total}"

        else:
            spider.coverage = None
            spider.region_coverage = {}

        logger.info(
            f"Registering download completion of {spider.coverage} in {DOWNLOAD_TRACKER_SHEET}"
        )
        logger.info(f"Region coverage: {spider.region_coverage}")
        download_details = {
            "request_type": spider.request_type,
            "channel_provider": spider.name,
            "download_type": spider.download_type,
            "regions": spider.regions,
            "mail_subject": spider.mail_subject,
            "s3_url": spider.s3_url,
            "input_sheet_url": spider.gsheet_url,
            "hermes_batch_id": spider.hermes_batch_id,
            "requested_by": spider.requested_by,
            "task_id": spider.task_id,
            "completion_date": str(date.today()),
            "coverage": spider.coverage,
            "parsed_data": spider.parsed_data_url,
            "project": spider.project,
            "region_coverage": str(spider.region_coverage),
        }
        record = list(download_details.values())

        self.gsheet.add_to_gsheet(DOWNLOAD_TRACKER_SHEET, record)

        if spider.stats_file:  # stats file is used by nimbus to send download alert
            logger.info(f"Saving download details to {spider.stats_file}")
            dir_name = os.path.dirname(spider.stats_file)
            os.makedirs(dir_name, exist_ok=True) if dir_name else None
            with open(spider.stats_file, "w") as file:
                json.dump(download_details, file, indent=2)

        # if spider.coverage_limit and eval(spider.coverage) >= spider.coverage_limit:
        # delete files regardless
        # todo: pick them from s3 when starting downloads instead
        logger.info(
            f"Deleting download raw files, acoverage is {eval(spider.coverage) * 100}%"
        )
        if spider.s3_url:
            shutil.rmtree(spider.download_folder)
        os.remove(spider.download_archive)

        logger.info("closed spider %s", spider.name)
