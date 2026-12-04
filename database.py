import os

import psycopg
from psycopg.rows import dict_row


def connect():
    local_database = "postgresql://postgres@127.0.0.1:5432/typing_game"
    database_url = os.environ.get("DATABASE_URL", local_database)
    return psycopg.connect(database_url, row_factory=dict_row)
