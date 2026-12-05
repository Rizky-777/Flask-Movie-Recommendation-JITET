import ast
import difflib
import os
import flask
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = flask.Flask(__name__, template_folder='templates', static_folder='static')

df2 = pd.read_csv('./model/tmdb.csv').reset_index(drop=True)

tfidf = TfidfVectorizer(stop_words='english', analyzer='word')
tfidf_matrix = tfidf.fit_transform(df2['soup'])

all_titles = [str(t) for t in df2['title'].tolist()]

# Preserve exact first-occurrence index mapping while enabling case-insensitive lookup
title_to_idx = {}
casefold_to_title = {}
for idx, raw_title in enumerate(all_titles):
    if raw_title not in title_to_idx:
        title_to_idx[raw_title] = idx
    norm_cf = " ".join(raw_title.split()).casefold()
    if norm_cf not in casefold_to_title:
        casefold_to_title[norm_cf] = raw_title

all_casefold_keys = list(casefold_to_title.keys())


def normalize_query(text):
    """Collapse extra whitespace and strip leading/trailing spaces."""
    if not text:
        return ""
    return " ".join(str(text).split())


def resolve_title(query):
    """Resolve user input to canonical dataset title (case-insensitive)."""
    norm = normalize_query(query)
    if not norm:
        return None
    return casefold_to_title.get(norm.casefold())


def suggest_titles(query, limit=8):
    """Return close title suggestions for not-found queries using server-side matching."""
    norm = normalize_query(query)
    if not norm:
        return []
    q_cf = norm.casefold()

    seen = set()
    results = []

    # 1. Substring matches (prefix first, then anywhere)
    prefix_matches = []
    substr_matches = []
    for key in all_casefold_keys:
        if key.startswith(q_cf):
            prefix_matches.append(casefold_to_title[key])
        elif q_cf in key:
            substr_matches.append(casefold_to_title[key])

    for title in prefix_matches + substr_matches:
        if title not in seen:
            seen.add(title)
            results.append(title)
            if len(results) >= limit:
                return results

    # 2. Fuzzy matches via difflib
    close_keys = difflib.get_close_matches(q_cf, all_casefold_keys, n=limit, cutoff=0.45)
    for key in close_keys:
        title = casefold_to_title[key]
        if title not in seen:
            seen.add(title)
            results.append(title)
            if len(results) >= limit:
                return results

    return results


def _safe_str(val):
    if pd.isna(val):
        return ""
    text = str(val).strip()
    return "" if text.lower() == "nan" else text


def _safe_genres(val):
    raw = _safe_str(val)
    if not raw:
        return []
    try:
        parsed = ast.literal_eval(raw)
        if isinstance(parsed, list):
            return [str(g).strip().title() for g in parsed if str(g).strip()]
    except (ValueError, SyntaxError):
        pass
    return []


def _safe_homepage(val):
    url = _safe_str(val)
    if url.startswith(("http://", "https://")) and len(url) > 7:
        return url
    return None


def _safe_year(val):
    date_str = _safe_str(val)
    if len(date_str) >= 4 and date_str[:4].isdigit():
        return date_str[:4]
    return ""


def _safe_rating(val):
    if pd.isna(val):
        return None
    try:
        return round(float(val), 1)
    except (TypeError, ValueError):
        return None


def _safe_runtime(val):
    if pd.isna(val):
        return None
    try:
        mins = int(round(float(val)))
        return mins if mins > 0 else None
    except (TypeError, ValueError):
        return None


def get_recommendations(title):
    """Compute top-10 similar movies per query (mathematically identical to full matrix)."""
    canonical = resolve_title(title) or title
    idx = title_to_idx[canonical]

    # Per-query cosine similarity avoids holding 4803x4803 float64 matrix (~184 MB) in RAM
    row_scores = cosine_similarity(tfidf_matrix[idx], tfidf_matrix).ravel()
    sim_scores = sorted(enumerate(row_scores), key=lambda x: x[1], reverse=True)[1:11]

    movie_indices = [i[0] for i in sim_scores]
    scores = [float(i[1]) for i in sim_scores]

    return_df = pd.DataFrame({
        'Title': df2['title'].iloc[movie_indices].values,
        'Homepage': df2['homepage'].iloc[movie_indices].values,
        'ReleaseDate': df2['release_date'].iloc[movie_indices].values,
        'Score': scores,
        'Genres': df2['genres'].iloc[movie_indices].values,
        'Overview': df2['overview'].iloc[movie_indices].values,
        'VoteAverage': df2['vote_average'].iloc[movie_indices].values,
        'Runtime': df2['runtime'].iloc[movie_indices].values,
    })
    return return_df


def build_recommendation_cards(result_df):
    """Format recommendation DataFrame into NaN-safe card dictionaries for templates."""
    cards = []
    for rank, (_, row) in enumerate(result_df.iterrows(), start=1):
        score = float(row['Score'])
        cards.append({
            'rank': rank,
            'title': _safe_str(row['Title']),
            'homepage': _safe_homepage(row['Homepage']),
            'release_date': _safe_str(row['ReleaseDate']),
            'year': _safe_year(row['ReleaseDate']),
            'score': score,
            'similarity_pct': round(score * 100, 1),
            'genres': _safe_genres(row['Genres']),
            'overview': _safe_str(row['Overview']),
            'rating': _safe_rating(row['VoteAverage']),
            'runtime': _safe_runtime(row['Runtime']),
        })
    return cards


@app.route('/', methods=['GET', 'POST'])
def main():
    if flask.request.method == 'GET':
        return flask.render_template('index.html', total_movies=len(all_titles))

    raw_input = flask.request.form.get('movie_name', '')
    normalized = normalize_query(raw_input)
    if not normalized:
        return flask.render_template(
            'index.html',
            total_movies=len(all_titles),
            error_message='Masukkan judul film terlebih dahulu.',
        )

    canonical_title = resolve_title(normalized)
    if canonical_title is None:
        suggestions = suggest_titles(normalized, limit=8)
        return flask.render_template(
            'notFound.html',
            name=normalized,
            suggestions=suggestions,
        )

    result_final = get_recommendations(canonical_title)
    cards = build_recommendation_cards(result_final)

    return flask.render_template(
        'found.html',
        search_name=canonical_title,
        cards=cards,
    )


@app.route('/api/suggest', methods=['GET'])
def api_suggest():
    query = normalize_query(flask.request.args.get('q', ''))
    if len(query) < 2:
        return flask.jsonify({'suggestions': []})
    return flask.jsonify({'suggestions': suggest_titles(query, limit=8)})


@app.errorhandler(404)
def page_not_found(_err):
    return (
        flask.render_template(
            'error.html',
            code=404,
            title='Halaman Tidak Ditemukan',
            message='Halaman yang kamu cari tidak tersedia.',
        ),
        404,
    )


@app.errorhandler(500)
def internal_error(_err):
    return (
        flask.render_template(
            'error.html',
            code=500,
            title='Terjadi Kesalahan Server',
            message='Maaf, sistem mengalami kendala saat memproses permintaan.',
        ),
        500,
    )


if __name__ == '__main__':
    debug_mode = os.environ.get('FLASK_DEBUG', '').lower() in ('1', 'true', 'yes')
    port = int(os.environ.get('PORT', 8080))
    app.run(host='127.0.0.1', port=port, debug=debug_mode)
