import os
import re
import time
import shutil
import json
import logging
import zipfile
from glob import glob
from datetime import datetime
from collections import OrderedDict
from urllib.parse import urlparse, parse_qs, unquote_plus

from acdc_scrapy.utils.metadata import Metadata
from acdc_scrapy.schema.loader import load_schema
from acdc_scrapy.integrations.google_workspace import send_message_to_google_chat
from acdc_scrapy.integrations.gsheet_handler import SheetHandler
from acdc_scrapy.integrations.s3_handler import S3Handler

import pandas as pd
from jsonschema import validate, ValidationError

logger = logging.getLogger(__name__)


ACDC_DATA_DIR = os.environ.get("ACDC_DATA_DIR")
JSONL_MAX_SIZE = float(os.environ.get("JSONL_MAX_SIZE", 1.5 * 1024 * 1024 * 1024))
JSONL_BUCKET = os.environ.get("JSONL_BUCKET")
JSONL_LOCAL_DIR = os.environ.get("JSONL_LOCAL_DIR", "jsonl_agg_files")
JSONL_LOCAL_DIR = os.path.join(ACDC_DATA_DIR, JSONL_LOCAL_DIR)
S3_BUCKET = os.environ.get("S3_BUCKET", "cube-srd")
JSONL_UPLOAD_DELAY = 60  # in seconds
JSONL_ALERT_WEBHOOK = os.environ.get("JSONL_ALERT_WEBHOOK")
SUCCESSFUL_TAG = "successful"


class S3File:
    def __init__(
        self,
        s3_key,
        s3_bucket,
        agg_date,
        max_file_size=JSONL_MAX_SIZE,
        metadata={},
        external=False,
        summary_file=None,
        error_file=None,
    ):
        self.s3 = S3Handler()
        self.s3_key = s3_key
        self.s3_bucket = s3_bucket
        self.max_file_size = max_file_size
        self.external = external
        self.metadata = metadata
        self.summary_file = summary_file
        self.error_file = error_file

        self.agg_date = self.extract_filename_date() or agg_date
        self.file_pattern = metadata.get("file_pattern", "**/output/**/*.json")
        self.file_ts = self.extract_filename_ts()
        self.channel = metadata.get("channel", self.get_file_details()[0])
        self.download_type = metadata.get("download_type", self.get_file_details()[1])
        self.provider = metadata.get("provider", "")

        logger.info(
            f"""\n\n
        Running aggregation with parameters
        - s3_key: {self.s3_key}
        - s3_bucket: {self.s3_bucket}
        - agg_date: {self.agg_date}
        - channel: {self.channel}
        - download_type: {self.download_type}
        - file_pattern: {self.file_pattern}
        - external: {self.external}
        - file_ts: {self.file_ts}
        - max_jsonl_size: {self.max_file_size}"""
        )

        self.jsonl_batch_folder = os.path.join(
            JSONL_LOCAL_DIR, f"{self.agg_date}/{self.channel}/{self.download_type}"
        )
        os.makedirs(self.jsonl_batch_folder, exist_ok=True)

        year, month, day = self.agg_date.split("-")
        self.s3_jsonl_prefix = (
            f"request_type={self.download_type}/year={year}/month={month}/day={day}/"
        )

        self.current_batch_no = self.get_max_batch_no()
        self.current_buffer = []
        self.aggregation_log = []

        current_jsonl_filepath = os.path.join(
            f"{self.jsonl_batch_folder}/{self.agg_date}_file{self.current_batch_no}.jsonl"
        )

        self.current_file_size = (
            os.path.getsize(current_jsonl_filepath)
            if os.path.exists(current_jsonl_filepath)
            else 0
        )

        self.aggregation_log_file = os.path.join(
            self.jsonl_batch_folder, f"_aggregation_metadata_{self.agg_date}.csv"
        )

    def get_file_details(self):
        filename = self.s3_key.split("/")[-1]
        channel = filename.split("_")[0].lower()
        download_type = self.s3_key.split("/")[-2].split("=")[-1]

        return channel, download_type

    def extract_filename_ts(self):
        ts = None
        match = re.search(r"(\d{4}-\d{2}-\d{2})_(\d{2})_(\d{2})", self.s3_key)
        if match:
            date_part, hour, minute = match.groups()
            dt_str = f"{date_part} {hour}:{minute}"
            dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
            ts = dt.timestamp()

        else:
            dt = datetime.strptime(self.agg_date, "%Y-%m-%d")
            ts = dt.timestamp()

        return ts

    def extract_filename_date(self):
        match = re.search(r"\d{4}-\d{2}-\d{2}", self.s3_key) or re.search(
            r"\d{4}_\d{2}_\d{2}", self.s3_key
        )

        if match:
            date_str = match.group()
            return date_str.replace("_", "-")

    def add_metadata(self, data, filepath):
        metadata = Metadata(data)

        metadata.add_channel(self.channel)

        metadata.add_custom_metadata(snapshot_timestamp=float(self.file_ts))
        metadata.add_custom_metadata(data_type=self.download_type)
        metadata.add_custom_metadata(frequency=self.metadata.get("frequency"))
        metadata.add_custom_metadata(provider=self.metadata.get("provider"))
        metadata.add_custom_metadata(project=self.metadata.get("project", "").upper())
        metadata.add_custom_metadata(s3_key=self.s3_key)
        metadata.add_custom_metadata(s3_bucket=self.s3_bucket)

        ## Add country and other details from the filepath
        country = [
            item
            for item in filepath.split("/")
            if (item.endswith("_shops") and len(item.split("_")) == 2)
            or (
                item.upper().strip()
                in ["US", "GB", "PH", "TH", "SG", "MY", "VN", "ES", "ID"]
            )
        ]
        country = country[0].split("_")[0].upper() if country else None
        metadata.add_custom_metadata(country=country)

        if self.external and "abdullah" in self.provider.lower():
            metadata.add_custom_metadata(username=filepath.split("/")[-2])

        if "keyword" in self.download_type.lower():
            metadata.add_custom_metadata(keyword=filepath.split("/")[-1].split("_")[0])

        if "catalog" in self.download_type.lower():
            if "umer" in self.provider.lower():
                metadata.add_custom_metadata(
                    catalog_name=filepath.split("/")[-1].split("_")[0]
                )

            if "kratos" in self.provider.lower():
                metadata.add_custom_metadata(
                    catalog_id=filepath.split("/")[-1].split("_")[0]
                )

        return metadata.json_source

    def aggregate_to_jsonl(self):
        local_s3_file = self.s3.download_files(self.s3_key, bucket=self.s3_bucket)[0]
        unzipped_files = self.unzip(local_s3_file)

        try:
            valid_json_files = []
            if isinstance(self.file_pattern, list):
                for pattern in self.file_pattern:
                    valid_json_files.extend(
                        glob(
                            os.path.join(unzipped_files, pattern),
                            recursive=True,
                        )
                    )
            else:
                valid_json_files = glob(
                    os.path.join(unzipped_files, self.file_pattern), recursive=True
                )

            valid_json_files = list(
                OrderedDict.fromkeys(valid_json_files)
            )  # Remove duplicates

            if not valid_json_files:
                warning_message = f"No valid JSON files found in {self.s3_key} for pattern {self.file_pattern}"
                logger.warning(warning_message)
                self.add_to_aggregation_log("", status=f"Warning: {warning_message}")
                raise Exception(warning_message)

            files_to_aggregate = self.filter_aggregated(valid_json_files)

            logger.info(
                f"Aggregating {len(files_to_aggregate)}/{len(valid_json_files)} data in {self.s3_key}..."
            )
            for json_file in files_to_aggregate:
                try:
                    with open(json_file, "r", encoding="utf-8") as f:
                        data = json.load(f)

                except Exception as e:
                    error_message = f"Failed to load {json_file}: {e}"
                    logger.error(error_message)
                    self.add_to_aggregation_log(
                        json_file, status=f"Error: {error_message}"
                    )
                    continue

                # add metadata to jsonfile; skips if metadata exists in file
                data = self.add_metadata(data, json_file)

                try:
                    schema = load_schema(
                        channel=self.channel,
                        download_type=self.download_type,
                        provider=data.get("cube_metadata", {}).get(
                            "provider", "default"
                        ),
                    )
                    validate(instance=data, schema=schema)

                except ValidationError as e:
                    error = [
                        "Validation failed:",
                        f"❌ Message: {str(e.message)[-100:]}",
                        f"📍 Path in data: {' -> '.join(map(str, e.path))}",
                        f"📘 Path in schema: {' -> '.join(map(str, e.schema_path))}",
                    ]
                    error_message = "\n".join(error)
                    logger.error(error_message)
                    self.add_to_aggregation_log(json_file, status=f"{error_message}")

                except Exception as e:
                    error_message = f"Failed to validate {json_file}: {e}"
                    logger.error(error_message)
                    self.add_to_aggregation_log(
                        json_file, status=f"Error: {error_message}"
                    )

                json_data = json.dumps(data, separators=(",", ":")) + "\n"
                data_size = len(json_data.encode("utf-8"))

                self.current_buffer.append(json_data)
                self.current_file_size += data_size
                self.add_to_aggregation_log(json_file, status=SUCCESSFUL_TAG)

                if self.current_file_size > self.max_file_size:
                    jsonl_file = self.write_batch_to_jsonl()
                    self.save_aggregation_log(self.aggregation_log, jsonl_file)
                    self.upload_jsonl_to_s3(jsonl_file, delete_after_upload=True)

                    self.current_buffer.clear()
                    self.aggregation_log.clear()
                    self.current_file_size = 0
                    self.current_batch_no += 1

            if self.current_buffer:
                jsonl_file = self.write_batch_to_jsonl()
                self.save_aggregation_log(self.aggregation_log, jsonl_file)
        except Exception as e:
            logger.error(f"Somethung went wrong during aggregation: {e}")

        finally:
            os.remove(local_s3_file)
            shutil.rmtree(unzipped_files)

    def generate_summary(self):
        try:
            if not os.path.exists(self.aggregation_log_file):
                return

            aggregated_df = pd.read_csv(self.aggregation_log_file, dtype=str)
            aggregated_df.drop(columns=["date_aggregated"], inplace=True)
            aggregated_df.drop_duplicates(inplace=True)

            summary_df = aggregated_df.copy()[
                (aggregated_df.s3_key == self.s3_key)
                & (aggregated_df.agg_date == self.agg_date)
            ]

            summary_df.drop_duplicates(inplace=True)
            summary_df = (
                summary_df[
                    [
                        "s3_key",
                        "s3_bucket",
                        "download_type",
                        "json_file",
                        "status",
                    ]
                ]
                .groupby(["s3_key", "s3_bucket", "download_type", "status"])
                .count()
                .reset_index()
            )

            summary_df.to_csv(
                self.summary_file,
                mode="a",
                index=None,
                header=not os.path.exists(self.summary_file),
            )

            error_df = summary_df = aggregated_df[
                (aggregated_df.s3_key == self.s3_key)
                & (aggregated_df.agg_date == self.agg_date)
                & (aggregated_df.status != SUCCESSFUL_TAG)
            ]
            error_df.to_csv(
                self.error_file,
                mode="a",
                index=None,
                header=not os.path.exists(self.error_file),
            )
        except Exception as e:
            logger.error(f"Failed to generate summary of {self.s3_key}: {e}")

    def save_aggregation_log(self, aggregation_log, jsonl_file):
        aggregation_log_df = pd.DataFrame(aggregation_log)
        aggregation_log_df["jsonl_file"] = jsonl_file.split("/")[-1]
        aggregation_log_df.to_csv(
            self.aggregation_log_file,
            mode="a",
            header=not os.path.exists(self.aggregation_log_file),
            index=False,
        )

    def add_to_aggregation_log(self, json_file, status):
        self.aggregation_log.append(
            {
                "date_aggregated": str(datetime.now()),
                "agg_date": self.agg_date,
                "s3_key": self.s3_key,
                "s3_bucket": self.s3_bucket,
                "channel": self.channel,
                "download_type": self.download_type,
                "json_file": json_file.split("/")[-1],
                "status": status,
            }
        )

    def filter_aggregated(self, unzipped_files):
        if not os.path.exists(self.aggregation_log_file):
            return unzipped_files

        aggregation_log_df = pd.read_csv(self.aggregation_log_file)
        s3_aggregation_log = aggregation_log_df[
            aggregation_log_df.s3_key == self.s3_key
        ]

        aggregated_files = set(s3_aggregation_log.json_file.unique())

        not_aggregated = not_aggregated = [
            file
            for file in unzipped_files
            if os.path.basename(file) not in aggregated_files
        ]

        logger.info(
            f"Found {len(not_aggregated)}/{len(unzipped_files)} files to aggregate for {self.s3_key}"
        )

        return not_aggregated

    def get_max_batch_no(self, jsonl_bucket=JSONL_BUCKET):
        max_s3_batch_no = self.s3.get_largest_jsonl_file_number(
            self.s3_jsonl_prefix, bucket=jsonl_bucket
        )
        max_s3_batch_no += 1  # so we do not override existing file on s3

        jsonl_batch_files = [
            f for f in os.listdir(self.jsonl_batch_folder) if f.endswith(".jsonl")
        ]
        max_local_batch_no = max(
            [int(f.split("_file")[-1].split(".")[0]) for f in jsonl_batch_files],
            default=1,
        )

        return max(max_local_batch_no, max_s3_batch_no)

    def unzip(self, local_s3_file):
        logger.info(f"Unzipping file {local_s3_file}...")

        if not isinstance(local_s3_file, str):
            local_s3_file = local_s3_file[0]  # downloaded files are returned as list

        unzip_dir = os.path.join(
            ACDC_DATA_DIR, os.path.basename(local_s3_file).replace(".zip", "")
        )
        os.makedirs(unzip_dir, exist_ok=True)
        with zipfile.ZipFile(local_s3_file, "r") as zip_ref:
            zip_ref.extractall(unzip_dir)

        return unzip_dir

    def upload_jsonl_to_s3(
        self, jsonl_file, jsonl_bucket=JSONL_BUCKET, delete_after_upload=True
    ):
        successful_upload = self.s3.upload_to_s3(
            jsonl_file, bucket=jsonl_bucket, directory=self.s3_jsonl_prefix.strip("/")
        )

        if successful_upload and delete_after_upload:
            os.remove(jsonl_file)

        time.sleep(JSONL_UPLOAD_DELAY)

    def write_batch_to_jsonl(self):
        jsonl_file = os.path.join(
            self.jsonl_batch_folder,
            f"{self.agg_date}_file{self.current_batch_no}.jsonl",
        )

        with open(jsonl_file, "a", encoding="utf-8") as file:
            file.writelines(self.current_buffer)

        return jsonl_file


class JSONAggregator:
    def __init__(
        self,
        agg_prefix: str,
        agg_date: str,
        summarize: bool = False,
        external: bool = False,
        metadata: dict = {},
        max_file_size: float = JSONL_MAX_SIZE,
    ):
        self.max_file_size = max_file_size
        self.agg_prefix = agg_prefix
        self.agg_date = agg_date
        self.summarize = summarize
        self.s3 = S3Handler()

        self.external = external
        self.metadata = metadata

        self.agg_summary_file = f"{JSONL_LOCAL_DIR}/jsonl_summary_{self.agg_date}.csv"
        self.agg_errors_file = f"{JSONL_LOCAL_DIR}/jsonl_errors_{self.agg_date}.csv"

    def fetch_files_from_s3(self, bucket_name):
        logger.info(
            f"Fetching files from {bucket_name} with prefix {self.agg_prefix} on {self.agg_date}"
        )

        uploaded_files = self.s3.get_files_uploaded_on_day(
            bucket_name, self.agg_prefix, self.agg_date
        )
        logger.info(
            f"Found {len(uploaded_files)} files for prefix {self.agg_prefix} uploaded on {self.agg_date}"
        )

        return uploaded_files

    def run(self, file_bucket=S3_BUCKET):
        for obj in self.fetch_files_from_s3(bucket_name=file_bucket):
            # try:
            if str(self.metadata.get("provider")) == "echotik":
                s3_file = EchotikS3File(
                    obj["Key"],
                    s3_bucket=file_bucket,
                    agg_date=self.agg_date,
                    max_file_size=self.max_file_size,
                    external=self.external,
                    metadata=self.metadata,
                    summary_file=self.agg_summary_file,
                    error_file=self.agg_errors_file,
                )
                s3_file.aggregate_to_jsonl()

            else:
                s3_file = S3File(
                    obj["Key"],
                    s3_bucket=file_bucket,
                    agg_date=self.agg_date,
                    max_file_size=self.max_file_size,
                    external=self.external,
                    metadata=self.metadata,
                    summary_file=self.agg_summary_file,
                    error_file=self.agg_errors_file,
                )
                s3_file.aggregate_to_jsonl()
                s3_file.generate_summary()
            # except Exception as e:
            #     logger.error(
            #         f"Something went wrong when aggregating file {obj['Key']}: {e}"
            #     )

        # send remainder file to s3 and delete
        remainder_jsonl_files = glob(
            os.path.join(JSONL_LOCAL_DIR, "**/**/*.jsonl"), recursive=True
        )
        for jsonl_filepath in set(remainder_jsonl_files):
            self.upload_jsonl_to_s3(jsonl_filepath, delete_after_upload=True)

    def upload_jsonl_to_s3(
        self, jsonl_filepath, jsonl_bucket=JSONL_BUCKET, delete_after_upload=True
    ):
        jsonl_folder_split = jsonl_filepath.split("/")

        download_type = jsonl_folder_split[-2]
        year, month, day = jsonl_folder_split[-4].split("-")

        s3_filepath = (
            f"request_type={download_type}/year={year}/month={month}/day={day}"
        )
        successful_upload = self.s3.upload_to_s3(
            jsonl_filepath,
            bucket=jsonl_bucket,
            directory=s3_filepath,
        )

        if successful_upload and delete_after_upload:
            os.remove(jsonl_filepath)

        time.sleep(JSONL_UPLOAD_DELAY)

    def summarize_alert(self):
        error_sheet_url = None
        if os.path.exists(self.agg_summary_file):
            summary_df = pd.read_csv(self.agg_summary_file)
            summary_df.drop_duplicates(inplace=True)

            if os.path.exists(self.agg_errors_file):
                error_df = pd.read_csv(self.agg_errors_file)
                error_df.drop_duplicates(inplace=True)
                gsheet = SheetHandler()

                if len(error_df):
                    error_sheet_url = gsheet.create_gsheet(
                        error_df,
                        sheet_name=f"JSONL Aggregation Errors - {self.agg_date}",
                    )

            summary_message = self.format_alert_message(
                summary_df, error_sheet_url=error_sheet_url
            )
            send_message_to_google_chat(summary_message, JSONL_ALERT_WEBHOOK)

    def format_alert_message(self, df, owner="ACDC", error_sheet_url=None):
        timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
        total_files = df.s3_key.nunique()

        # Group and aggregate counts
        summary = (
            df.groupby("download_type")
            .apply(
                lambda x: pd.Series(
                    {
                        "Files": x[
                            "s3_key"
                        ].nunique(),  # Count unique files per download type
                        "Successful": x[x["status"].str.lower() == "successful"][
                            "json_file"
                        ].sum(),
                        "Failed": x[x["status"].str.lower() != "successful"][
                            "json_file"
                        ].sum(),
                    }
                )
            )
            .reset_index()
        )

        # Header and description
        header = [
            f"---- *INFO: Aggregation Summary for {self.agg_date}* ----",
            f"* *Owner:* {owner}",
            f"* *Message:* {total_files} S3 Files aggregated",
            "* *Summary:*",
            "```",
            "| Download Type              | Files  | Successful | Failed |",
            "|----------------------------|--------|------------|--------|",
        ]

        # Table rows
        table_rows = [
            f"| {row['download_type'].replace('-', ' ').title().ljust(26)} | {str(int(row['Files'])).rjust(6)} | {str(int(row['Successful'])).rjust(10)} | {str(int(row['Failed'])).rjust(6)} |"
            for _, row in summary.iterrows()
        ]

        footer = ["```", f"* *Timestamp (UTC):* {timestamp}"]
        if error_sheet_url:
            footer.append(f"* *Error Sheet:* {error_sheet_url}")

        # Footer with timestamp

        return "\n".join(header + table_rows + footer)


class EchotikS3File:
    def __init__(
        self,
        s3_key,
        s3_bucket,
        agg_date,
        max_file_size=JSONL_MAX_SIZE,
        metadata={},
        external=False,
        summary_file=None,
        error_file=None,
    ):
        self.s3 = S3Handler()
        self.s3_key = s3_key
        self.s3_bucket = s3_bucket
        self.max_file_size = max_file_size
        self.external = external
        self.metadata = metadata
        self.summary_file = summary_file
        self.error_file = error_file

        s3_response = self.s3.s3_client.head_object(Bucket=s3_bucket, Key=s3_key)
        self.file_url = s3_response.get("Metadata", {}).get("responseurl")

        self.url_metadata = self.get_metadata_from_url()
        self.path_metadata = self.extract_path_metadata(s3_key, self.file_url)

        self.agg_date = self.extract_filename_date() or agg_date
        self.file_ts = self.extract_filename_ts()
        self.channel = metadata.get("channel", "echotik")
        self.download_type = self.url_metadata.get("download_type")

        self.provider = metadata.get("provider", "echotik")

        logger.info(
            f"""\n\n
        Running aggregation with parameters
        - s3_key: {self.s3_key}
        - s3_bucket: {self.s3_bucket}
        - agg_date: {self.agg_date}
        - channel: {self.channel}
        - download_type: {self.download_type}
        - external: {self.external}
        - file_ts: {self.file_ts}
        - file_url: {self.file_url}
        - max_jsonl_size: {self.max_file_size}\n"""
        )
        self.jsonl_batch_folder = os.path.join(
            JSONL_LOCAL_DIR, f"{self.agg_date}/{self.channel}/{self.download_type}"
        )
        os.makedirs(self.jsonl_batch_folder, exist_ok=True)

        year, month, day = (
            self.path_metadata.get("year"),
            self.path_metadata.get("month"),
            self.path_metadata.get("date"),
        )
        self.s3_jsonl_prefix = (
            f"request_type={self.download_type}/year={year}/month={month}/day={day}/"
        )

        self.current_batch_no = self.get_max_batch_no()
        self.current_buffer = []
        self.aggregation_log = []

        current_jsonl_filepath = os.path.join(
            f"{self.jsonl_batch_folder}/{self.agg_date}_file{self.current_batch_no}.jsonl"
        )

        self.current_file_size = (
            os.path.getsize(current_jsonl_filepath)
            if os.path.exists(current_jsonl_filepath)
            else 0
        )

    def get_max_batch_no(self, jsonl_bucket=JSONL_BUCKET):
        max_s3_batch_no = self.s3.get_largest_jsonl_file_number(
            self.s3_jsonl_prefix, bucket=jsonl_bucket
        )
        max_s3_batch_no += 1  # so we do not override existing file on s3

        jsonl_batch_files = [
            f for f in os.listdir(self.jsonl_batch_folder) if f.endswith(".jsonl")
        ]
        max_local_batch_no = max(
            [int(f.split("_file")[-1].split(".")[0]) for f in jsonl_batch_files],
            default=1,
        )

        return max(max_local_batch_no, max_s3_batch_no)

    def extract_filename_ts(self):
        ts = None
        match = re.search(r"(\d{4}-\d{2}-\d{2})_(\d{2})_(\d{2})", self.s3_key)
        if match:
            date_part, hour, minute = match.groups()
            dt_str = f"{date_part} {hour}:{minute}"
            dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
            ts = dt.timestamp()

        else:
            dt = datetime.strptime(self.agg_date, "%Y-%m-%d")
            ts = dt.timestamp()

        return ts

    def extract_filename_date(self):
        match = re.search(r"\d{4}-\d{2}-\d{2}", self.s3_key) or re.search(
            r"\d{4}_\d{2}_\d{2}", self.s3_key
        )

        if match:
            date_str = match.group()
            return date_str.replace("_", "-")

    def fetch_files_from_s3(self, bucket_name):
        logger.info(
            f"Fetching files from {bucket_name} with prefix {self.agg_prefix} on {self.agg_date}"
        )

        uploaded_files = self.s3.get_files_uploaded_on_day(
            bucket_name, self.agg_prefix, self.agg_date
        )
        logger.info(
            f"Found {len(uploaded_files)} files for prefix {self.agg_prefix} uploaded on {self.agg_date}"
        )

        return uploaded_files

    def extract_path_metadata(self, s3_key: str, file_url: str = None) -> dict:
        parts = s3_key.split("/")

        # project = the segment before "year=..."
        # region = part immediately after "date=<value>"
        project = None
        region = None
        for i, p in enumerate(parts):
            if p.startswith("year=") and i > 0:
                project = parts[i - 1]
            if p.startswith("date=") and i + 1 < len(parts):
                region = parts[i + 1]

        # extract year, month, date
        year = next((p.split("=")[1] for p in parts if p.startswith("year=")), None)
        month = next((p.split("=")[1] for p in parts if p.startswith("month=")), None)
        date = next((p.split("=")[1] for p in parts if p.startswith("date=")), None)

        if file_url:
            pass

        path_metadata = {
            "project": project,
            "year": year,
            "month": month,
            "date": date,
            "region": region,
            "source_url": file_url,
        }
        logger.info(f"Extracted Metadata from path: {path_metadata}")

        return path_metadata

    def get_metadata_from_url(self):
        parsed_url = urlparse(self.file_url)

        ignore = ["api", "v1", "v2", "data"]
        path_parts = [p for p in parsed_url.path.split("/") if p]
        path_parts = [p for p in path_parts if p not in ignore]

        if re.match(r"^\d+$", path_parts[-1]):
            download_type = f"echotik-{path_parts[0]}"
        else:
            download_type = f"echotik-{'_'.join(path_parts)}"

        url_metadata = {}
        query_params = parse_qs(parsed_url.query)
        exclude_keys = {"page", "per_page", "order", "sort", "type", "l"}

        if len(path_parts) == 2 and re.match(r"^\d+$", path_parts[1]):
            url_metadata[path_parts[0]] = path_parts[1]

        for key, values in query_params.items():
            if key not in exclude_keys:
                decoded_key = unquote_plus(key)
                decoded_value = unquote_plus(values[0]).replace(" ", "_")
                if decoded_value:
                    url_metadata[decoded_key] = decoded_value

        url_metadata["download_type"] = download_type
        logger.info(f"Extracted Metadata from File URL: {url_metadata}")
        return url_metadata

    def add_metadata(self, data):
        metadata = Metadata(data)

        metadata.add_channel(self.channel)

        metadata.add_custom_metadata(snapshot_timestamp=float(self.file_ts))
        metadata.add_custom_metadata(frequency=self.metadata.get("frequency"))
        metadata.add_custom_metadata(provider=self.provider)
        metadata.add_custom_metadata(s3_key=self.s3_key)
        metadata.add_custom_metadata(s3_bucket=self.s3_bucket)

        metadata.add_custom_metadata(**self.url_metadata)
        metadata.add_custom_metadata(**self.path_metadata)

        return metadata.json_source

    def aggregate_to_jsonl(self, file_bucket=S3_BUCKET):
        s3_key = self.s3_key
        local_obj = self.s3.download_files(s3_key, bucket=file_bucket)[0]

        if s3_key.endswith(".json"):
            with open(local_obj, "r", encoding="utf-8") as f:
                data = json.load(f)
        elif s3_key.endswith(".xlsx"):
            df = pd.read_excel(local_obj, skiprows=1)
            data = df.to_json(orient="records")

        data = self.add_metadata(data)
        json_data = json.dumps(data, separators=(",", ":")) + "\n"
        data_size = len(json_data.encode("utf-8"))

        self.current_buffer.append(json_data)
        self.current_file_size += data_size

        if self.current_file_size > self.max_file_size:
            jsonl_file = self.write_batch_to_jsonl()
            self.upload_jsonl_to_s3(jsonl_file, delete_after_upload=True)

            self.current_buffer.clear()
            self.aggregation_log.clear()
            self.current_file_size = 0
            self.current_batch_no += 1

        if self.current_buffer:
            jsonl_file = self.write_batch_to_jsonl()

    def write_batch_to_jsonl(self):
        jsonl_file = os.path.join(
            self.jsonl_batch_folder,
            f"{self.agg_date}_file{self.current_batch_no}.jsonl",
        )

        with open(jsonl_file, "a", encoding="utf-8") as file:
            file.writelines(self.current_buffer)

        return jsonl_file
