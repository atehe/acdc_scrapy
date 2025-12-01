import os
import argparse
from typing import List
import logging

import pandas as pd

from scrapy.commands import ScrapyCommand
from scrapy.exceptions import UsageError, NotConfigured

from acdc_scrapy.commands.helpers import arglist_to_dict
from acdc_scrapy.parsers.config import ALL_DOWNLOAD_PARSERS
from acdc_scrapy.integrations.gsheet_handler import SheetHandler
from acdc_scrapy.commands.parse_zip_download import Command as ParseZipCommand


logger = logging.getLogger(__name__)


DOWNLOAD_TRACKER_SHEET = os.environ.get("DOWNLOAD_TRACKER_SHEET")
PARSED_TRACKER_SHEET_NAME = os.environ.get(
    "PARSED_TRACKER_SHEET_NAME", "Parsed Downloads"
)


class Command(ScrapyCommand):
    requires_project = True

    def short_desc(self):
        return "Parses a ZIP file based on provider and download method"

    def syntax(self):
        return "-a provider=<provider> -a download_type=<download_type> -a filepath=<filepath> -a sheet_name/url=<sheet_name/url>"

    def run(self, args: List[str], opts: argparse.Namespace):
        args = arglist_to_dict(args)

        # Retrieve the arguments
        csv = args.get("csv", None)

        df = pd.read_csv(csv)

        # print(len(df))

        for i, row in df.iterrows():
            # if i < 61:
            #     continue

            parse_zip_command = ParseZipCommand()

            provider = row.get("Channel")
            download_type = row.get("Download Type")
            filepath = row.get("Raw JSON")

            print(filepath)
            # break
            # sheet_url = "https://docs.google.com/spreadsheets/d/19jyZ4r7d0wg95Nj9UJRcxKUw_heCq5SLdBNguK0Slnk/edit?gid=0#gid=0"

            if not provider or not download_type or not filepath:
                raise NotConfigured(
                    "Provider, download_type, and filepath must be set in the spider"
                )

            sheet_arg = None
            # if sheet_url:
            #     sheet_arg = f"sheet_url={sheet_url}"

            # else:
            #     NotConfigured(
            #         "Sheet name or Sheet URL must be provider to parse the download"
            #     )
            # Prepare the arguments for parse_zip command
            args = [
                "-a",
                f"provider={provider}",
                "-a",
                f"download_type={download_type}",
                "-a",
                f"filepath={filepath}",
                # "-a",
                # sheet_arg,
            ]

            # Run the command with the given args
            sheet_url = parse_zip_command.run(args, None)
