import logging
import urllib.parse
import pandas as pd
from acdc_scrapy.integrations.gsheet_handler import SheetHandler
from acdc_scrapy.integrations.hermes_lib import Hermes
from acdc_scrapy.integrations.s3_handler import S3Handler

# Create a logger object
logger = logging.getLogger(__name__)


def read_input_data(
    hermes_batch_id=None, gsheet_url=None, gsheet_name="Sheet1", s3_url=None
):
    if int(hermes_batch_id):
        logger.info(f"Fetching data from Hermes {hermes_batch_id}")
        db = Hermes()
        input_data = db.get_input_by_batch_id(hermes_batch_id)
        input_df = pd.DataFrame(input_data, dtype=str)
        input_df.rename(columns={"country": "region"}, inplace=True)
    elif gsheet_url:
        gclient = SheetHandler()
        logger.info(f"Fetching data from Gsheet {gsheet_name} - {gsheet_url}")
        input_df = gclient.read_gsheet(gsheet_url, sheet_name=gsheet_name)
    elif s3_url:
        s3_client = S3Handler()
        # Parse URL
        parsed_url = urllib.parse.urlparse(s3_url)

        # Extract bucket name and key
        path_parts = parsed_url.path.split("/")
        bucket_name = path_parts[-1]  # Bucket name is the third part
        query_params = urllib.parse.parse_qs(parsed_url.query)

        # Extract the key (object path)
        object_key = query_params.get("prefix", [""])[
            0
        ]  # Get 'prefix' from query params

        if not bucket_name or not object_key:
            raise ValueError("Invalid S3 URL format. Please check the URL.")

        s3_files = s3_client.download_files(bucket=bucket_name, prefix=object_key)
        if not s3_files:
            raise Exception(f"Could not read data from {s3_url}")

        input_df = pd.read_csv(s3_files[0], dtype=str)
        input_df.rename(columns={"country": "region"}, inplace=True)

    else:
        raise ValueError("No valid input source provided")

    return input_df
