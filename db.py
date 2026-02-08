# db.py
import mysql.connector
from mysql.connector import pooling
from dotenv import load_dotenv
import os

load_dotenv()  # reads .env if present

MYSQL_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "recipemaster"),
    "port": int(os.getenv("DB_PORT", 3306))
}

# Create a connection pool
pool = pooling.MySQLConnectionPool(pool_name="mypool",
                                   pool_size=5,
                                   **MYSQL_CONFIG)

def get_db():
    """Return a connection from the pool. Remember to close it."""
    return pool.get_connection()
