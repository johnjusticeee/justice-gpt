import os
from dotenv import load_dotenv

load_dotenv()

MODEL_API_URL = os.getenv("MODEL_API_URL", "")
MODEL_API_KEY = os.getenv("MODEL_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "")
MODEL_TIMEOUT = int(os.getenv("MODEL_TIMEOUT", "120"))

GLOBAL_ASSET_PROVIDER = os.getenv("GLOBAL_ASSET_PROVIDER", "").lower()
CENSYS_API_ID = os.getenv("CENSYS_API_ID", "")
CENSYS_API_SECRET = os.getenv("CENSYS_API_SECRET", "")
CENSYS_PAT = os.getenv("CENSYS_PAT", "")
SHODAN_API_KEY = os.getenv("SHODAN_API_KEY", "")
GLOBAL_ASSET_LIMIT = int(os.getenv("GLOBAL_ASSET_LIMIT", "100"))
