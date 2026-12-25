from ddgs import DDGS

def search(query):
    results = DDGS().text(query, max_results=5)
    return [(r["title"], r["href"]) for r in results]

if __name__ == "__main__":
    for title, link in search("latest AI news"):
        print(title)
        print(link)
        print()