import requests
from bs4 import BeautifulSoup


def fetch_url_content(url: str, max_length: int = 2000) -> str:
    """Fetch HTML page and extract paragraph text (simple heuristic)."""
    if not url:
        return ""
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            paragraphs = soup.find_all("p")
            return "\n".join([p.get_text() for p in paragraphs])[:max_length]
    except Exception as e:
        print(f"Failed to fetch content from {url}: {e}")
    return ""
