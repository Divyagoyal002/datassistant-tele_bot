import os
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.environ["BOT_TOKEN"]
BOT_EMAIL = os.environ["BOT_EMAIL"]
BOT_EMAIL_PASSWORD = os.environ["BOT_EMAIL_PASSWORD"]
TAVILY_API_KEY = os.environ["TAVILY_API_KEY"]