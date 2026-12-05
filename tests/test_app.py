import json
from pathlib import Path
import pytest

import app as movie_app

BASELINE_PATH = Path(__file__).parent / 'baseline_top10.json'


@pytest.fixture()
def client():
    movie_app.app.config['TESTING'] = True
    with movie_app.app.test_client() as test_client:
        yield test_client


def test_baseline_top10_identical():
    baseline = json.loads(BASELINE_PATH.read_text(encoding='utf-8'))
    samples = baseline['samples']
    assert len(samples) == 20

    for sample in samples:
        title = sample['input_title']
        expected = sample['top10']
        actual_df = movie_app.get_recommendations(title)
        assert len(actual_df) == 10

        actual_titles = actual_df['Title'].tolist()
        actual_scores = actual_df['Score'].tolist()
        expected_titles = [item['title'] for item in expected]
        expected_scores = [item['score'] for item in expected]

        assert actual_titles == expected_titles, f"Title mismatch for {title}"
        for act_s, exp_s in zip(actual_scores, expected_scores):
            assert abs(act_s - exp_s) <= 1e-12, f"Score drift for {title}: {act_s} vs {exp_s}"


@pytest.mark.parametrize(
    'query,expected_canonical',
    [
        ('avatar', 'Avatar'),
        ('AVATAR', 'Avatar'),
        ('  iron   man  3 ', 'Iron Man 3'),
        ('the lord of the rings: the fellowship of the ring', 'The Lord of the Rings: The Fellowship of the Ring'),
        ('men in black 3', 'Men in Black 3'),
        ('avengers: age of ultron', 'Avengers: Age of Ultron'),
    ],
)
def test_case_insensitive_and_whitespace_lookup(client, query, expected_canonical):
    res = client.post('/', data={'movie_name': query})
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert expected_canonical in html
    assert '% mirip' in html


def test_empty_input_returns_validation_error(client):
    res = client.post('/', data={'movie_name': '   '})
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert 'Masukkan judul film terlebih dahulu.' in html


def test_not_found_has_suggestions_and_small_payload(client):
    res = client.post('/', data={'movie_name': 'lord of the rings'})
    assert res.status_code == 200
    raw = res.get_data()
    assert len(raw) < 15 * 1024
    html = raw.decode('utf-8')
    assert 'The Lord of the Rings' in html
    assert 'Maksud kamu' in html


def test_api_suggest(client):
    res_short = client.get('/api/suggest?q=a')
    assert res_short.status_code == 200
    assert res_short.get_json() == {'suggestions': []}

    res = client.get('/api/suggest?q=av')
    assert res.status_code == 200
    data = res.get_json()
    assert 'Avatar' in data['suggestions']


def test_404_handler(client):
    res = client.get('/halaman-tidak-ada')
    assert res.status_code == 404
    assert '404' in res.get_data(as_text=True)


def test_nan_safe_card_rendering(client):
    # Find a movie with NaN release_date or overview if any, ensure no literal 'nan' leaks
    nan_rows = movie_app.df2[movie_app.df2['release_date'].isna() | movie_app.df2['overview'].isna()]
    if not nan_rows.empty:
        sample_title = str(nan_rows.iloc[0]['title'])
        res = client.post('/', data={'movie_name': sample_title})
        assert res.status_code == 200
        html = res.get_data(as_text=True)
        assert '>nan<' not in html.lower()
