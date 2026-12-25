from config import TAVILY_API_KEY
from tavily import TavilyClient


def search(query, recent=False):
    client = TavilyClient(api_key=TAVILY_API_KEY)
    options = {"time_range": "week"} if recent else {}
    response = client.search(query, max_results=8, **options)
    return [(r["title"], r["url"]) for r in response["results"]]