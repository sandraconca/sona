import pytest

from sona_ingest.configure_cron import validate_url


@pytest.mark.parametrize("url", [
    "http://sona.vercel.app/api/sync", "https://persona:clave@sona.vercel.app/api/sync",
    "https://sona.vercel.app/api/sync?token=secreto", "https://sona.vercel.app/api/sync#fragment",
    "https://sona.vercel.app/login", "https:///api/sync",
])
def test_rechaza_urls_inseguras_o_que_incluyan_credenciales(url):
    with pytest.raises(ValueError):
        validate_url(url)


def test_acepta_la_ruta_de_produccion():
    validate_url("https://sona-ingest.vercel.app/api/sync")
