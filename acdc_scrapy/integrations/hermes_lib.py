import psycopg2
import os

hdb_user = os.environ.get("HDB_USER")
hdb_password = os.environ.get("HDB_PASS")


class Hermes:
    def __init__(self, db_user=hdb_user, db_password=hdb_password):
        self.conn = psycopg2.connect(
            host="prod-hermes-acdc.che37lp9qa3p.ap-southeast-1.rds.amazonaws.com",
            user=db_user,
            password=db_password,
            dbname="hermes",
            port=5432,
        )
        print("SUCCESS: Connection to RDS Postgres instance succeeded")

    def get_input_by_batch_id(self, batch_id):
        with self.conn.cursor() as cur:
            cur.execute(
                f"select channel_request_type.input_table_name from batch inner join channel_request_type on channel_request_type.id = batch.channel_request_type_id where batch.id = {batch_id}"
            )
            result = cur.fetchall()
            cur.execute(f"select * from {result[0][0]} where batch_id = {batch_id}")
            result = cur.fetchall()
            self.conn.commit()
            colnames = [desc[0] for desc in cur.description]

            data_dicts = [dict(zip(colnames, entry)) for entry in result]
            return data_dicts
