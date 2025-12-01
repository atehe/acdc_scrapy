import os
import re
import logging
import boto3
from datetime import datetime, timedelta, timezone
from botocore.exceptions import NoCredentialsError, PartialCredentialsError


# Create a logger object
logger = logging.getLogger(__name__)


AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
BUCKET = os.environ.get("S3_BUCKET")


class S3Handler:
    def __init__(self):
        logger.info("Authenticating Amazon S3...")
        self.s3_client = boto3.client(
            "s3",
            aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
            region_name="ap-southeast-1",
        )

    def file_exists(self, bucket, key):
        """Check if a file exists in S3."""
        try:
            self.s3_client.head_object(Bucket=bucket, Key=key)
            return True
        except self.s3_client.exceptions.ClientError as e:
            if e.response["Error"]["Code"] == "404":
                return False
            raise

    def get_objects_with_prefix(self, prefix, bucket=BUCKET):
        paginator = self.s3_client.get_paginator("list_objects_v2")

        # Initialize empty list to store the results
        all_objects = []

        # Paginate through results
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            all_objects.extend(page.get("Contents", []))

        return all_objects

    def filter_by_date_range(self, objects, start_date, end_date):
        """
        Filter S3 objects by a date range.
        Assumes the date is part of the key in the format 'YYYY-MM-DD'
        and uses regex to match.
        """
        logger.info(f"Filtering files by date range: {start_date} - {end_date}...")
        date_pattern = re.compile(r"\d{4}-\d{2}-\d{2}")
        filtered_objects = []

        for obj in objects:
            match = date_pattern.search(obj["Key"])
            if match:
                file_date = datetime.strptime(match.group(), "%Y-%m-%d").date()
                if start_date <= file_date <= end_date:
                    filtered_objects.append(obj)

        return filtered_objects

    def check_and_create_folder(self, folder_key, bucket=BUCKET):
        """Check if the folder exists and create it if not."""
        try:
            self.s3_client.head_object(Bucket=bucket, Key=folder_key)
        except Exception:
            # Folder does not exist, create it by uploading an empty object
            self.s3_client.put_object(Bucket=bucket, Key=folder_key)

    def download_files(self, prefix, start_date=None, end_date=None, bucket=BUCKET):
        """
        Download files from S3 that match the prefix and fall within the
        specified date range.
        """
        logger.info(f"Downloading files from {bucket} with prefix: {prefix}...")

        # Get all objects with the given prefix
        prefix_files = self.get_objects_with_prefix(prefix, bucket=bucket)

        # Filter files by date range
        if start_date and end_date:
            start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
            end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
            prefix_files = self.filter_by_date_range(prefix_files, start_date, end_date)

        # Create local directory if it doesn't exist
        data_folder = os.environ.get("ACDC_DATA_DIR")
        if not data_folder:
            data_folder = "."

        download_dir = f"{data_folder}/Tiktok/s3_downloads"
        os.makedirs(download_dir, exist_ok=True)

        downloaded_files = []
        for obj in prefix_files:
            file_name = os.path.basename(obj["Key"])
            local_path = os.path.join(download_dir, file_name)

            if not os.path.exists(local_path):  # Skip if file already exists
                logger.info(f"Downloading {obj['Key']} to {local_path}...")
                self.s3_client.download_file(bucket, obj["Key"], local_path)

            else:
                logger.info(f"File {local_path} already exists, skipping download.")

            # Download the file from S3
            downloaded_files.append(local_path)

        return downloaded_files

    def get_largest_jsonl_file_number(self, folder_key, bucket=BUCKET):
        """Get the largest file number in the specified S3 folder."""
        response = self.s3_client.list_objects_v2(Bucket=bucket, Prefix=folder_key)
        largest_number = 0
        if "Contents" in response:
            for obj in response["Contents"]:
                key = obj["Key"]
                match = re.search(r"_file(\d+)\.jsonl$", key)
                if match:
                    file_number = int(match.group(1))
                    if file_number > largest_number:
                        largest_number = file_number
        return largest_number

    def get_files_uploaded_on_day(self, bucket, prefix, date_str):
        start = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        end = start + timedelta(days=1) - timedelta(seconds=1)

        paginator = self.s3_client.get_paginator("list_objects_v2")
        pages = paginator.paginate(Bucket=bucket, Prefix=prefix)

        files = []
        for page in pages:
            for obj in page.get("Contents", []):
                if start <= obj["LastModified"] <= end:
                    files.append(obj)
        return files

    def upload_to_s3(
        self,
        file_name,
        bucket=BUCKET,
        object_name=None,
        directory="daily",
        aws_region="ap-southeast-1",
    ):
        # If S3 object_name was not specified, use file_name
        if object_name is None:
            object_name = os.path.basename(file_name)

        object_name = f"{directory.strip('/')}/{object_name}"
        logger.info(f"Uploading to s3: {object_name}")

        # Upload the file
        logger.debug(f"Uploading {file_name} to S3 bucket - {bucket}...")
        try:
            self.s3_client.upload_file(file_name, bucket, object_name)
            s3_file_url = f"https://{aws_region}.console.aws.amazon.com/s3/object/{bucket}?region={aws_region}&bucketType=general&prefix={object_name}"

            logger.info(f"File {file_name} uploaded to {s3_file_url}")
            return s3_file_url
        except NoCredentialsError:
            logger.error("Credentials not available")
        except PartialCredentialsError:
            logger.error("Incomplete credentials provided")
