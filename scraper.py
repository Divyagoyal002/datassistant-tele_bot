import httpx
import trafilatura

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; MyDataBot/1.0)"}

def scrape(url):
    response = httpx.get(url, headers=HEADERS, timeout=15, follow_redirects=True)
    response.raise_for_status()
    return trafilatura.extract(response.text)

if __name__ == "__main__":
    text = scrape("https://en.wikipedia.org/wiki/Web_scraping")
    print(text[:1000] if text else "No text found")