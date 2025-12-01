import ast
import logging
import json
from datetime import timedelta, datetime

from scrapy.commands import ScrapyCommand

from acdc_scrapy.commands.helpers import arglist_to_dict
from acdc_scrapy.utils.jsonl import JSONAggregator


logger = logging.getLogger(__name__)


class Command(ScrapyCommand):
    def short_desc(self):
        return "Batch run multiple Json Aggregation task "

    def syntax(self):
        return "-a jsonl_args=<jsonl_args> -a start_date=<start_date> -a end_date=<end_date>"

    def run(self, args, opts):
        args = arglist_to_dict(args)

        jsonl_args = args.get("jsonl_args")
        logger.info(jsonl_args)
        start_date = args.get("start_date")
        end_date = args.get("end_date")

        start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
        end_date = datetime.strptime(end_date, "%Y-%m-%d").date()

        backfill_dates = []
        current = start_date
        while current <= end_date:
            backfill_dates.append(current.strftime("%Y-%m-%d"))
            current += timedelta(days=1)

        jsonl_args = json.loads(jsonl_args)  # This removes the outer quotes

        for i, batch in enumerate(jsonl_args):
            batch = ast.literal_eval(batch)
            for date_str in backfill_dates:
                agg_prefix = batch.get("agg_prefix")
                task_id = batch.get("id")
                external = True if "internal" not in task_id else False
                s3_bucket = batch.get("s3_bucket")

                logger.info(f"Processing Batch {i}")
                metadata = batch.get("metadata", {})
                logger.info(
                    f"\n\nAgg Prefix: {agg_prefix}\nDate: {date_str}\nMetadata: {metadata}\nExternal: {external}\nS3_bucket: {s3_bucket}\n"
                )

                aggregator = JSONAggregator(
                    agg_prefix,
                    agg_date=date_str,
                    external=external,
                    metadata=metadata,
                )

                aggregator.run(file_bucket=s3_bucket)
