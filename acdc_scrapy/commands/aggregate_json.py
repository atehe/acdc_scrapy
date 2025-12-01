import os
import logging
import json

from scrapy.commands import ScrapyCommand

from acdc_scrapy.commands.helpers import arglist_to_dict
from acdc_scrapy.utils.jsonl import JSONAggregator


logger = logging.getLogger(__name__)


class Command(ScrapyCommand):
    def short_desc(self):
        return "Aggregate JSON files and upload to S3."

    def syntax(self):
        return "-a prefix=<prefix> -a date=<date> -a external=<bool> -a metadata=<metadata> -a summarize=<bool>"

    def run(self, args, opts):
        args = arglist_to_dict(args)

        agg_prefix = args.get("prefix")
        agg_date = args.get("date")

        external = bool(args.get("external", False))
        metadata = args.get("metadata", {})
        metadata = json.loads(metadata) if metadata else {}

        summarize = bool(args.get("summarize", False))

        aggregator = JSONAggregator(
            agg_prefix,
            agg_date,
            external=external,
            metadata=metadata,
            summarize=summarize,
        )

        if summarize:
            aggregator.summarize_alert()
        else:
            aggregator.run()
