import os
from pathlib import Path
from uuid import uuid4
import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.environ.get('CLAUSETRACE_DATA',str(ROOT / '.runtime')))


def connect():
    return psycopg.connect(os.environ.get('DATABASE_URL','postgresql:///clausetrace?host=/private/tmp&port=55439'),row_factory=dict_row)


def uid():
    return str(uuid4())


def initialize():
    RUNTIME.mkdir(parents=True,exist_ok=True)
    with connect() as conn:
        conn.execute((ROOT / 'db/schema.sql').read_text())
