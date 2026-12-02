import requests

GITHUB_SEARCH_URL = "https://api.github.com/search/repositories"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "Flask-GitHub-Repo-Explorer-StudentApp"
}


def search_repositories(query: str, sort_by: str = "stars", per_page: int = 12) -> list[dict]:
    """
    Виконує пошук публічних репозиторіїв у GitHub REST API
    та перетворює JSON-відповідь у внутрішній формат застосунку.
    """
    params = {
        "q": query,
        "sort": sort_by,
        "order": "desc",
        "per_page": per_page
    }

    response = requests.get(GITHUB_SEARCH_URL, headers=HEADERS, params=params, timeout=7)

    if response.status_code == 403:
        raise PermissionError("Перевищено ліміт запитів GitHub API (60 запитів/год без токена).")
    if response.status_code == 422:
        raise ValueError("Некоректний пошуковий запит для GitHub API.")

    response.raise_for_status()
    payload = response.json()
    items = payload.get("items", [])

    repositories = []
    for repo in items:
        owner_data = repo.get("owner") or {}
        updated_raw = repo.get("updated_at") or ""
        updated_date = updated_raw[:10] if len(updated_raw) >= 10 else "Невідомо"

        repositories.append({
            "external_id": repo.get("id"),
            "full_name": repo.get("full_name", "Без назви"),
            "owner": owner_data.get("login", "Невідомо"),
            "description": repo.get("description") or "Опис репозиторію відсутній.",
            "language": repo.get("language") or "Не вказано",
            "stars": int(repo.get("stargazers_count", 0)),
            "forks": int(repo.get("forks_count", 0)),
            "html_url": repo.get("html_url", ""),
            "updated_at": updated_date
        })

    return repositories