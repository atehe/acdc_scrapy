import os
import argparse
from typing import List
import logging
from datetime import datetime

from scrapy.commands import ScrapyCommand
from scrapy.exceptions import UsageError

from acdc_scrapy.commands.helpers import arglist_to_dict
from acdc_scrapy.parsers.config import ALL_DOWNLOAD_PARSERS
from acdc_scrapy.integrations.gsheet_handler import SheetHandler
from acdc_scrapy.integrations.s3_handler import S3Handler


logger = logging.getLogger(__name__)


DOWNLOAD_TRACKER_SHEET = os.environ.get("DOWNLOAD_TRACKER_SHEET")
PARSED_TRACKER_SHEET = os.environ.get("PARSED_TRACKER_SHEET", "Parsed Downloads")


class Command(ScrapyCommand):
    requires_project = True

    def short_desc(self):
        return "Parses a ZIP file based on provider and download method"

    def syntax(self):
        return "-a provider=<provider> -a download_type=<download_type> -a filepath=<filepath> -a filename/url=<filename/url>"

    def run(self, args: List[str], opts: argparse.Namespace):
        args = arglist_to_dict(args)

        # Retrieve the arguments
        provider = args.get("provider", None)
        download_type = args.get("download_type", None)
        filepath = args.get("filepath", None)

        # Validate inputs
        if not provider or not download_type or not filepath:
            raise UsageError(
                "You must provide provider, download_type, and filepath using -a argument format"
            )

        filename = filepath.split("/")[-1].split(".")[0]

        ProviderParserClass = ALL_DOWNLOAD_PARSERS.get(provider)

        if not ProviderParserClass:
            raise UsageError(f"No parser available for provider: {provider}")

        #  Instantiate and use the parser instance
        parser_instance = ProviderParserClass(filepath)
        df = parser_instance.parse(download_type)

        if not len(df):
            raise Exception(f"No data parsed from {filepath}")

        logger.info(
            f"Parsed {len(df)} records from {filename} of {download_type} - {provider} download "
        )

        # send to s3
        # Create local directory if it doesn't exist
        data_folder = os.environ.get("ACDC_DATA_DIR")
        if not data_folder:
            data_folder = "."

        parsed_data_folder = f"{data_folder}/Tiktok/parsed_data"
        os.makedirs(parsed_data_folder, exist_ok=True)

        csv_path = f"{parsed_data_folder}/{filename}.csv"
        df.to_csv(csv_path, index=None)
        s3_client = S3Handler()
        parsed_data_url = s3_client.upload_to_s3(
            csv_path,
            directory=f"file_type=csv/channel={provider.split('_')[0]}/request_type={download_type}",
        )

        data = {
            "channel_provider": provider,
            "download_type": download_type,
            "filepath": filepath,
            "is_s3": "aws.amazon.com" in filepath,
            "download": filepath.split("/")[-1],
            "count": len(df),
            "parsed_data": parsed_data_url,
            "time": str(datetime.now()),
        }

        gsheet = SheetHandler()
        gsheet.add_to_gsheet(
            DOWNLOAD_TRACKER_SHEET,
            list(data.values()),
            sheet_name=PARSED_TRACKER_SHEET,
        )

        return parsed_data_url
