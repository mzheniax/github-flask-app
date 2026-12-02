import os
import sqlite3
import requests
from flask import Flask, render_template, request, redirect, url_for, jsonify
import api_service
import database

base_dir = os.path.abspath(os.path.dirname(__file__))
app = Flask(
    __name__,
    template_folder=os.path.join(base_dir, "templates"),
    static_folder=os.path.join(base_dir, "static")
)

database.create_database()

@app.route("/")
def index():
    stats = database.get_statistics()
    return render_template("index.html", stats=stats)


@app.route("/search")
def search():
    query = request.args.get("q", "").strip()
    sort_by = request.args.get("sort", "stars").strip()
    if sort_by not in {"stars", "forks", "updated"}:
        sort_by = "stars"

    if not query:
        stats = database.get_statistics()
        return render_template("index.html", stats=stats, error="Введіть ключове слово або назву репозиторію для пошуку.")

    try:
        repositories = api_service.search_repositories(query=query, sort_by=sort_by)
    except PermissionError as err:
        return render_template("results.html", error=str(err), query=query, sort_by=sort_by)
    except ValueError as err:
        return render_template("results.html", error=str(err), query=query, sort_by=sort_by)
    except requests.exceptions.Timeout:
        return render_template("results.html", error="Перевищено час очікування відповіді від GitHub API.", query=query, sort_by=sort_by)
    except requests.exceptions.RequestException:
        return render_template("results.html", error="Не вдалося підключитися до GitHub API. Перевірте з'єднання.", query=query, sort_by=sort_by)

    saved_ext_ids = {
        row["external_id"] for row in database.get_repositories() if row["external_id"] is not None
    }
    for repo in repositories:
        repo["is_saved"] = repo["external_id"] in saved_ext_ids

    return render_template("results.html", repositories=repositories, query=query, sort_by=sort_by)


@app.route("/save", methods=["POST"])
def save_repository():
    ext_id_raw = request.form.get("external_id", "").strip()
    full_name = request.form.get("full_name", "").strip()
    description = request.form.get("description", "").strip()
    language = request.form.get("language", "Не вказано").strip()
    stars_raw = request.form.get("stars", "0").strip()
    html_url = request.form.get("html_url", "").strip()

    if not full_name:
        return redirect(url_for("index"))

    try:
        external_id = int(ext_id_raw) if ext_id_raw else None
        stars = int(stars_raw)
    except ValueError:
        return redirect(url_for("index"))

    if external_id is not None and database.get_repository_by_external_id(external_id) is not None:
        return redirect(url_for("saved"))

    database.add_repository(
        full_name=full_name,
        description=description or "Опис відсутній.",
        language=language or "Не вказано",
        stars=stars,
        html_url=html_url,
        external_id=external_id
    )
    return redirect(url_for("saved"))


@app.route("/saved")
def saved():
    q = request.args.get("q", "").strip()
    language = request.args.get("language", "").strip()
    sort_by = request.args.get("sort", "newest").strip()

    repositories = database.get_repositories(search_query=q, language_filter=language, sort_by=sort_by)
    languages = database.get_distinct_languages()
    stats = database.get_statistics()

    return render_template(
        "saved.html",
        repositories=repositories,
        languages=languages,
        stats=stats,
        q=q,
        selected_language=language,
        sort_by=sort_by
    )


@app.route("/edit/<int:repo_id>", methods=["GET", "POST"])
def edit(repo_id):
    repo = database.get_repository_by_id(repo_id)
    if repo is None:
        return render_template("edit.html", error="Репозиторій із вказаним ID не знайдено."), 404

    if request.method == "POST":
        description = request.form.get("description", "").strip()
        language = request.form.get("language", "").strip()
        notes = request.form.get("notes", "").strip()

        if not description or not language:
            return render_template(
                "edit.html",
                repo=repo,
                error="Поля «Опис» та «Мова програмування» не можуть бути порожніми."
            )

        database.update_repository(repo_id, description, language, notes)
        return redirect(url_for("saved"))

    return render_template("edit.html", repo=repo)


@app.route("/delete/<int:repo_id>", methods=["POST"])
def delete(repo_id):
    database.delete_repository(repo_id)
    return redirect(url_for("saved"))

@app.route("/api/repositories", methods=["GET"])
def api_get_repositories():
    q = request.args.get("q", "").strip()
    language = request.args.get("language", "").strip()
    repos = database.get_repositories(search_query=q, language_filter=language)
    return jsonify([dict(r) for r in repos]), 200


@app.route("/api/repositories/<int:repo_id>", methods=["GET"])
def api_get_repository(repo_id):
    repo = database.get_repository_by_id(repo_id)
    if repo is None:
        return jsonify({"error": "Репозиторій не знайдено"}), 404
    return jsonify(dict(repo)), 200


@app.route("/api/repositories", methods=["POST"])
def api_create_repository():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Тіло запиту повинно містити валідний JSON"}), 400

    full_name = data.get("full_name")
    description = data.get("description")
    language = data.get("language")
    stars = data.get("stars", 0)
    html_url = data.get("html_url", "")
    notes = data.get("notes", "")
    external_id = data.get("external_id")

    if not isinstance(full_name, str) or not full_name.strip():
        return jsonify({"error": "Поле 'full_name' є обов'язковим і не може бути порожнім"}), 400
    if not isinstance(description, str) or not description.strip():
        return jsonify({"error": "Поле 'description' є обов'язковим і не може бути порожнім"}), 400
    if not isinstance(language, str) or not language.strip():
        return jsonify({"error": "Поле 'language' є обов'язковим і не може бути порожнім"}), 400
    if isinstance(stars, bool) or not isinstance(stars, int) or stars < 0:
        return jsonify({"error": "Поле 'stars' повинно бути невід'ємним цілим числом"}), 400
    if external_id is not None and (isinstance(external_id, bool) or not isinstance(external_id, int) or external_id <= 0):
        return jsonify({"error": "Поле 'external_id' повинно бути додатним цілим числом"}), 400

    try:
        new_id = database.add_repository(
            full_name=full_name.strip(),
            description=description.strip(),
            language=language.strip(),
            stars=stars,
            html_url=str(html_url).strip(),
            notes=str(notes).strip(),
            external_id=external_id
        )
    except sqlite3.IntegrityError:
        return jsonify({"error": f"Репозиторій із external_id={external_id} вже збережено"}), 400

    created = database.get_repository_by_id(new_id)
    return jsonify(dict(created)), 201


@app.route("/api/repositories/<int:repo_id>", methods=["PATCH"])
def api_update_repository(repo_id):
    repo = database.get_repository_by_id(repo_id)
    if repo is None:
        return jsonify({"error": "Репозиторій не знайдено"}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Тіло запиту повинно містити валідний JSON"}), 400

    allowed_fields = {"description", "language", "notes"}
    if not any(field in data for field in allowed_fields):
        return jsonify({"error": "Вкажіть хоча б одне поле для оновлення: description, language або notes"}), 400

    new_description = repo["description"]
    if "description" in data:
        if not isinstance(data["description"], str) or not data["description"].strip():
            return jsonify({"error": "Поле 'description' не може бути порожнім"}), 400
        new_description = data["description"].strip()

    new_language = repo["language"]
    if "language" in data:
        if not isinstance(data["language"], str) or not data["language"].strip():
            return jsonify({"error": "Поле 'language' не може бути порожнім"}), 400
        new_language = data["language"].strip()

    new_notes = repo["notes"]
    if "notes" in data:
        if not isinstance(data["notes"], str):
            return jsonify({"error": "Поле 'notes' повинно бути рядком"}), 400
        new_notes = data["notes"].strip()

    database.update_repository(repo_id, new_description, new_language, new_notes)
    updated = database.get_repository_by_id(repo_id)
    return jsonify(dict(updated)), 200


@app.route("/api/repositories/<int:repo_id>", methods=["DELETE"])
def api_delete_repository(repo_id):
    repo = database.get_repository_by_id(repo_id)
    if repo is None:
        return jsonify({"error": "Репозиторій не знайдено"}), 404

    database.delete_repository(repo_id)
    return jsonify({"message": f"Репозиторій із ID {repo_id} успішно видалено"}), 200


@app.errorhandler(404)
def handle_404(e):
    if request.path.startswith("/api/"):
        return jsonify({"error": "API-ендпоїнт не знайдено"}), 404
    return "Сторінку не знайдено", 404


if __name__ == "__main__":
    app.run(debug=True)