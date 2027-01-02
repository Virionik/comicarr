#  Copyright (C) 2026 Comicarr contributors
#
#  This file is part of Comicarr.
#
#  Comicarr is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  Comicarr is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with Comicarr.  If not, see <http://www.gnu.org/licenses/>.

"""Release and file names that leave out the number of the only issue of a series.

"Star Wars - War of the Bounty Hunters - IG-88 (2021) (Digital) (Kileko-Empire)"
is issue 1 of a series that has no other issue.
"""

import re

from sqlalchemy import select

from comicarr.app.common import series_kind
from comicarr.app.core import db, logger
from comicarr.app.core.tables import comics, issues

_BETWEEN = r"[\s._:,;!?/\u2013\u2014-]+"
_WORD = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*|&")
_NUMBER = r"(?:\#?0{0,2}1|one[\s._-]?shot)"
_TYPES = (None, "", "None", "Print", "One-Shot")
# What may follow the year: tags of a comic, in brackets or not, a group and a file type.
_TAG = r"(?:digital|webrip|c2c|scan|hybrid|fixed|f\d?|\d{1,2}[\s._]covers?|\d{4}px|db)(?![^\W_])[\s._-]*"
# A word of the group's name. "TPB Digital Zone-Empire" and "002-Empire" say more than who made it.
_MAKER = (
    r"(?!\d|(?:digital|webrip|c2c|scan|tpb|hc|gn|sc|hardcover|omnibus|collected|collection|deluxe|edition|annual|"
    r"special|preview|ashcan|fcbd|variant|cover|sampler|book|novel|part|vol|volume|v\d+|danke)(?![^\W_]))[^\W_]+[\s._-]"
)
_GROUP = r"(?:empire|dcp)(?:[\s._-]hd)?"
_IN_BRACKETS = re.compile(rf"(?:{_TAG})*(?:{_GROUP})?|(?:{_MAKER}){{1,3}}{_GROUP}", re.IGNORECASE)
# Without brackets the name of a story can stand there as well, but not after a tag.
_OUTSIDE = re.compile(rf"(?:(?:{_TAG})+(?:(?:{_MAKER}){{0,3}}{_GROUP})?)?", re.IGNORECASE)
# At least one of these has to be there: "Example (2025) (Webrip)" can be a film.
_OF_A_COMIC = re.compile(r"(?<![^\W_])(?:digital|c2c|scan|covers?|empire|dcp)(?![^\W_])", re.IGNORECASE)
_FILE_TYPE = re.compile(r"\.cb[rz7]$", re.IGNORECASE)


def _tagged_as_a_comic(rest, only_comics):
    """Whether ``rest`` of a name, what follows the year, has tags of a comic and nothing else."""
    rest, is_comic = _FILE_TYPE.subn("", rest)
    inside = [tag.strip(" ._-") for tag in re.findall(r"[(\[]([^()\[\]]*)[)\]]", rest)]
    outside = re.sub(r"[(\[][^()\[\]]*[)\]]", " ", rest).strip(" ._-")
    known = is_comic or only_comics or any(_OF_A_COMIC.search(tag) for tag in (*inside, outside))
    return known and all(map(_IN_BRACKETS.fullmatch, inside)) and _OUTSIDE.fullmatch(outside) is not None


def _unnumbered(title, series_name, only_comics):
    """The year in ``title`` if that is the name of the series, the year and tags of a comic, else None."""
    words = [re.sub("['\u2019]", "['\u2019]?", word) for word in _WORD.findall(series_name or "")]
    if not words:
        return None
    name = _BETWEEN.join("(?:&|and)" if word == "&" else word for word in words)
    found = re.match(
        rf"\s*{name}{_BETWEEN}(?:\(?{_NUMBER}\)?{_BETWEEN})?(\(|\[)?((?:19|20)\d\d)(?(1)[)\]])(?![^\W_])(.*)$",
        title,
        re.IGNORECASE,
    )
    return found[2] if found and _tagged_as_a_comic(found[3], only_comics) else None


def _words(name):
    return re.findall(r"[^\W_]+", re.sub("['\u2019]", "", name or "").lower())


def only_issue(comic_id, series_name):
    """The series ``comic_id`` and its issue when it is a comic with that name, issue 1 and no other, else None."""
    try:
        row = db.select_one(select(comics).where(comics.c.ComicID == str(comic_id)))
        listed = db.select_all(select(issues).where(issues.c.ComicID == str(comic_id)).limit(2)) if row else []
    except Exception as e:
        # The names are then read as they are. A search or an import must not end here.
        logger.warn("Could not look up the issues of %s: %s" % (series_name, type(e).__name__))
        return None
    if len(listed) != 1 or listed[0]["Int_IssueNumber"] != 1000:
        return None
    if _words(row["ComicName"]) != _words(series_name) or series_kind.is_manga(row):
        return None
    if any(row[kind] not in _TYPES for kind in ("Type", "Corrected_Type")):
        return None
    return row, listed[0]


def with_number(title, series_name, comic_id, *, only_comics=False):
    """``title`` as "Series 001 (year)" when it names the only issue of ``comic_id``, or as it is.

    Nothing but the whole name of the series, the year of the issue or of the
    series, and tags of a comic may be in it: "Omnibus", "v01" or a story name
    can be a book. Without any tag it can be a film, unless ``only_comics`` says
    that the place has nothing else.
    """
    year = _unnumbered(title, series_name, only_comics)
    known = only_issue(comic_id, series_name) if year else None
    if known is None:
        return title
    series, issue = known
    if year not in {str(date or "")[:4] for date in (series["ComicYear"], issue["IssueDate"], issue["ReleaseDate"])}:
        return title
    file_type = _FILE_TYPE.search(title)
    name = " ".join(re.findall(r"[^\s/]+", series_name))
    return "%s 001 (%s)%s" % (name, year, file_type[0] if file_type else "")


def names_it(filename, series_name, comic_id):
    """Whether ``filename`` is that of the only issue of ``comic_id``."""
    return with_number(filename, series_name, comic_id) != filename
