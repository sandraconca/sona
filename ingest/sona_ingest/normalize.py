"""Normalización de nombres de artistas, álbumes y pistas.

Hay dos niveles, con usos distintos:

* ``norm_safe``: solo cambios que nunca convierten dos cosas distintas en
  una (mayúsculas, espacios, formas Unicode, comillas y guiones
  tipográficos). Es la IDENTIDAD en la base de datos (columna ``name_norm``).
  Last.fm ya trata los nombres sin distinguir mayúsculas, así que esto no
  fusiona nada que Last.fm considere distinto.

* ``norm_match``: agresiva. Quita "feat.", "Remastered", "- Live",
  tildes y signos. Sirve para BUSCAR la pista en Spotify (Fase 2), donde
  los nombres no coinciden letra a letra. No decide identidad: "Song" y
  "Song - Remastered 2011" siguen siendo dos pistas en las tablas.
"""

from __future__ import annotations

import re
import unicodedata

# Comillas y guiones tipográficos → su versión ASCII.
# Ej.: "Don’t" (comilla curva, típica de Spotify) == "Don't".
_TYPOGRAPHIC = str.maketrans(
    {
        "‘": "'", "’": "'", "‚": "'", "‛": "'",
        "′": "'", "´": "'", "`": "'",
        "“": '"', "”": '"', "„": '"', "″": '"',
        "‐": "-", "‑": "-", "‒": "-", "–": "-",
        "—": "-", "―": "-", "−": "-",
    }
)

_WHITESPACE = re.compile(r"\s+")


def norm_safe(text: str | None) -> str | None:
    """Normalización segura. Devuelve ``None`` si el texto queda vacío."""
    if text is None:
        return None
    # NFKC: unifica formas Unicode equivalentes ("é" compuesta vs. "e" + tilde
    # suelta, caracteres de ancho completo, ligaduras como "ﬁ").
    t = unicodedata.normalize("NFKC", text)
    t = t.translate(_TYPOGRAPHIC)
    # casefold es un lower() más completo (p. ej. "ß" → "ss").
    t = t.casefold()
    t = _WHITESPACE.sub(" ", t).strip()
    return t or None


# Palabras que marcan una "versión" de la misma grabación (o una
# colaboración) y que estorban al buscar en Spotify. A propósito NO
# incluye "remix", "acoustic", "demo" ni "instrumental": son grabaciones
# distintas y quitarlas haría que Spotify encontrase la canción original.
_VERSION_WORDS = (
    r"remaster(?:ed)?|re-?master(?:ed)?|remasterizad[oa]|"
    r"live|en vivo|en directo|ao vivo|unplugged|"
    r"mono|stereo|radio edit|single version|album version|"
    r"deluxe|bonus(?: track)?|anniversary|expanded|edition|edici[oó]n|"
    r"explicit|clean|"
    r"feat\.?|ft\.?|featuring|with"
)
# (?<!\w) y (?!\w) hacen de "límite de palabra" que también funciona tras
# un punto ("feat."), cosa que \b no hace.
_HAS_VERSION_WORD = re.compile(rf"(?<!\w)(?:{_VERSION_WORDS})(?!\w)")

# "(...)" o "[...]" en cualquier parte del nombre.
_BRACKETED = re.compile(r"\s*[\(\[]([^\)\]]*)[\)\]]")
# " - lo que sea" al final: "Song - Remastered 2011", "Song - Live at Wembley".
_DASH_SUFFIX = re.compile(r"\s+-\s+(.*)$")
# "feat. X" sin paréntesis: "Song feat. X", "Artista ft. Y".
_FEAT_TAIL = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+.*$")
_NON_ALNUM = re.compile(r"[^\w ]+")


def _strip_accents(text: str) -> str:
    """'Beyoncé' → 'Beyonce' (descompone y quita las marcas de tilde)."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _drop_version_brackets(match: re.Match[str]) -> str:
    # Se quita el paréntesis solo si dentro hay una palabra de "versión".
    return "" if _HAS_VERSION_WORD.search(match.group(1)) else match.group(0)


def norm_match(text: str | None) -> str | None:
    """Normalización agresiva para COMPARAR con Spotify ("&" → "and")."""
    return _aggressive(text, ampersand=" and ")


def norm_query(text: str | None) -> str | None:
    """Versión para el TEXTO DE BÚSQUEDA que se envía a Spotify.

    Igual que norm_match, pero "&" y "+" se quitan en vez de convertirse en
    "and": Spotify escribe "&" en sus títulos y buscar "and" no los encuentra
    ("Despair, Hangover & Ecstasy").
    """
    if text is None:
        return None
    return _aggressive(text.replace("+", " "), ampersand=" ")


# Separadores de colaboraciones en el nombre de artista de Last.fm:
# "A & B", "A + B", "A i B" (catalán), "A y B", "A x B", "A and B", "A, B"…
_COLLAB_SEP = re.compile(r"\s+(?:&|\+|i|y|x|and|with|feat\.?|ft\.?|featuring|vs\.?)\s+|\s*,\s*|\s+/\s+")


def split_collab(artist: str | None) -> list[str]:
    """Partes de un nombre de dúo/colaboración, en minúsculas. Una sola parte
    si no hay separador. Sirve para una segunda búsqueda con el primer artista."""
    safe = norm_safe(artist)
    if safe is None:
        return []
    return [p for p in (s.strip() for s in _COLLAB_SEP.split(safe)) if p]


def _aggressive(text: str | None, ampersand: str) -> str | None:
    safe = norm_safe(text)
    if safe is None:
        return None

    t = _BRACKETED.sub(_drop_version_brackets, safe)
    dash = _DASH_SUFFIX.search(t)
    if dash and _HAS_VERSION_WORD.search(dash.group(1)):
        t = t[: dash.start()]
    t = _FEAT_TAIL.sub("", t)

    t = _strip_accents(t)
    t = t.replace("&", ampersand)
    t = _NON_ALNUM.sub(" ", t).replace("_", " ")
    t = _WHITESPACE.sub(" ", t).strip()

    if not t:
        # Nombres que son solo "(Live)" o signos: mejor algo que nada.
        t = _WHITESPACE.sub(" ", _NON_ALNUM.sub(" ", _strip_accents(safe))).strip()
    return t or safe


# ---------------------------------------------------------------------
# Agrupación de álbumes (Fase 3)
# ---------------------------------------------------------------------

# Sufijos de EDICIÓN de un mismo álbum: se quitan para agruparlos en los tops.
# A propósito NO incluye "live", "version" ni "remix": "Red (Taylor's Version)"
# o un disco en directo son álbumes distintos.
_EDITION_WORDS = (
    r"deluxe|super deluxe|remaster(?:ed)?|re-?master(?:ed)?|remasterizad[oa]|"
    r"expanded|anniversary|aniversario|edition|edición|edicion|"
    r"bonus(?: tracks?)?|special|collector'?s|reissue|reedición|reedicion"
)
_HAS_EDITION_WORD = re.compile(rf"(?<!\w)(?:{_EDITION_WORDS})(?!\w)")


def norm_album_group(name: str | None) -> str | None:
    """'Melodrama (Deluxe Edition)' → 'melodrama'; 'Abbey Road - Remastered 2009'
    → 'abbey road'. Parte de la normalización segura (mantiene tildes)."""
    safe = norm_safe(name)
    if safe is None:
        return None
    t = _BRACKETED.sub(lambda m: "" if _HAS_EDITION_WORD.search(m.group(1)) else m.group(0), safe)
    dash = _DASH_SUFFIX.search(t)
    if dash and _HAS_EDITION_WORD.search(dash.group(1)):
        t = t[: dash.start()]
    t = _WHITESPACE.sub(" ", t).strip()
    return t or safe
