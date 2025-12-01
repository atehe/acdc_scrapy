from scrapy.exceptions import NotConfigured

from acdc_scrapy import signals
from acdc_scrapy.commands.parse_zip_download import Command as ParseZipCommand


class ACDCZipParser:
    """Extension to parse download when it is completed"""

    @classmethod
    def from_crawler(cls, crawler):
        ext = cls()
        crawler.signals.connect(ext.all_spider_closed, signal=signals.all_spider_closed)
        return ext

    def all_spider_closed(self, spider):
        if not spider.parse_download:
            # spider is set not to parse, this is the default action
            return

        # Instantiate the ParseZipCommand
        parse_zip_command = ParseZipCommand()

        provider = getattr(spider, "name", None)
        download_type = getattr(spider, "download_type", None)
        filepath = getattr(spider, "download_archive", None)

        if not provider or not download_type or not filepath:
            raise NotConfigured(
                "Provider, download_type, and filepath must be set in the spider"
            )

        # Prepare the arguments for parse_zip command
        args = [
            "-a",
            f"provider={provider}",
            "-a",
            f"download_type={download_type}",
            "-a",
            f"filepath={filepath}",
        ]

        # Run the command with the given args
        parsed_data_url = parse_zip_command.run(args, None)
        spider.parsed_data_url = parsed_data_url
