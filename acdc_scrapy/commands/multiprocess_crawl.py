import logging
from multiprocessing import Process

import pandas as pd

from scrapy.commands import BaseRunSpiderCommand
from scrapy.exceptions import UsageError


from acdc_scrapy.utils.input import read_input_data


logger = logging.getLogger(__name__)


class Command(BaseRunSpiderCommand):
    requires_project = True

    def syntax(self):
        return "[options] <spider>"

    def short_desc(self):
        return "Run a spider using multiprocessing"

    def fetch_input_data(self, opts):
        hermes_batch_id = opts.spargs.get("hermes_batch_id", 0)
        gsheet_name = opts.spargs.get("gsheet_name", "Sheet1")
        gsheet_url = opts.spargs.get("gsheet_url")
        s3_url = opts.spargs.get("s3_url")

        input_df = read_input_data(hermes_batch_id, gsheet_url, gsheet_name, s3_url)
        return input_df

    def run_spider(self, spname, opts):
        crawl_defer = self.crawler_process.crawl(spname, **opts.spargs)

        if getattr(crawl_defer, "result", None) is not None and issubclass(
            crawl_defer.result.type, Exception
        ):
            self.exitcode = 1
        else:
            self.crawler_process.start()

            if (
                self.crawler_process.bootstrap_failed
                or hasattr(self.crawler_process, "has_exception")
                and self.crawler_process.has_exception
            ):
                self.exitcode = 1

    def split_to_batches(self, df, n):
        # Calculate chunk size
        chunk_size = len(df) // n

        # Split the DataFrame
        chunks = [df.iloc[i * chunk_size : (i + 1) * chunk_size] for i in range(n)]

        # Handle any remaining rows (if len(df) % n != 0)
        if len(df) % n != 0:
            chunks[-1] = pd.concat([chunks[-1], df.iloc[n * chunk_size :]])

        return chunks

    def start_multiprocessing(self, spider_name, opts):
        # Get multiprocessing pool; default of 1
        try:
            pool_size = int(opts.spargs.get("pool_size", 1))
        except ValueError:
            pool_size = 1

        input_df = self.fetch_input_data(opts)
        input_df.drop_duplicates(inplace=True)

        # needed for coverage
        input_count = len(input_df)
        region_input_count = input_df["region"].value_counts().to_dict()

        # Create df for each process
        split_dfs = self.split_to_batches(input_df, pool_size)
        split_size = len(split_dfs)

        # Initialize and start processes for each instance
        processes = []
        for _, df in enumerate(split_dfs):
            opts.spargs["multiprocessing_input"] = {
                "input_df": df,
                "input_count": input_count,
                "region_input_count": region_input_count,
                "pool_size": split_size,
                "log_file": "",  # todo: add log file
            }

            p = Process(target=self.run_spider, args=(spider_name, opts))
            processes.append(p)
            p.start()

        # Wait for all processes to finish
        for p in processes:
            p.join()

    def run(self, args, opts):
        if len(args) < 1:
            raise UsageError()
        elif len(args) > 1:
            raise UsageError(
                "running 'scrapy multiprocess_crawl' with more than one spider is not supported"
            )
        spname = args[0]

        self.start_multiprocessing(spname, opts)
