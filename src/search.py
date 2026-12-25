from config import TAVILY_API_KEY
from tavily import TavilyClient


def search(query):
    client = TavilyClient(api_key=TAVILY_API_KEY)
    response = client.search(query, max_results=8)
    return [(r["title"], r["url"]) for r in response["results"]]