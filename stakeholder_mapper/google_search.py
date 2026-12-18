from typing import List, Dict

try:
    from googleapiclient.discovery import build  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    build = None  # type: ignore


def search_industry_stakeholders(industry: str, api_key: str, engine_id: str) -> List[Dict[str, str]]:
    """Search for industry stakeholders using Google Custom Search API.

    Args:
        industry: The industry to search stakeholders for.
        api_key: Google API key for authentication.
        engine_id: Custom search engine ID.

    Returns:
        A list of dictionaries with "title", "link", and "snippet" keys.
    """
    if build is None:
        raise ImportError("googleapiclient is required for search_industry_stakeholders")
    service = build("customsearch", "v1", developerKey=api_key)
    response = (
        service.cse()
        .list(q=f"{industry} industry stakeholders", cx=engine_id)
        .execute()
    )
    items = response.get("items", [])
    results: List[Dict[str, str]] = []
    for item in items:
        results.append(
            {
                "title": item.get("title", ""),
                "link": item.get("link", ""),
                "snippet": item.get("snippet", ""),
            }
        )
    return results
