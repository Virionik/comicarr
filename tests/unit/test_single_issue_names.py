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

"""The only issue of a series, whose releases and files may leave out the number 1."""

import pytest
import requests
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from comicarr.app.core import db
from comicarr.app.core.tables import issues
from comicarr.app.downloads.postprocess_match import match_folder
from comicarr.app.library import single_issue_names
from comicarr.app.series.folder_rescan import force_rescan
from tests.fakes import pipeline
from tests.unit import test_book_names as books
from tests.unit.test_book_names import library  # noqa: F401
from tests.unit.test_cut_answers import _asked, _listing, _search, indexers  # noqa: F401

ONE = "Star Wars: War of the Bounty Hunters - IG-88"
FILE = "Star Wars - War of the Bounty Hunters - IG-88"
DOTS = "Star.Wars.War.of.the.Bounty.Hunters.IG-88"
NAMES = [
    f"{FILE} (2013) (Digital) (Kileko-Empire)",
    f"{FILE} (2013) (digital) (Son of Ultron-Empire)",
    f"{FILE} (2013) (3 covers) (digital-Empire)",
    f"{DOTS}.2013.Digital.Zone-Empire",
    f"{DOTS}.2013.Webrip.The.Last.Kryptonian-DCP",
]
OTHERS = [
    f"{FILE} (2013)",
    f"{FILE} (2012) (Digital) (Kileko-Empire)",
    f"{FILE} (2018) (Digital) (Kileko-Empire)",
    f"{FILE} (Digital) (Kileko-Empire)",
    f"{FILE} (2013) (Webrip)",
    f"{FILE} (2013) (Digital) (TPB)",
    f"{FILE} (2013) (Digital HC) (Zone-Empire)",
    f"{FILE} (2013) (Digital) (epub)",
    f"{FILE} (2013) [1080p] [Digital]",
    f"{FILE} (2013) (Preview) (Digital)",
    f"{FILE} (2013) - The Long Way Home (Digital)",
    f"{FILE} TPB (2013) (Digital) (Kileko-Empire)",
    f"{FILE} v01 (2013) (Digital) (Kileko-Empire)",
    f"{FILE} Omnibus (2013) (Digital) (Kileko-Empire)",
    f"{FILE} - Director's Cut (2013) (Digital) (Kileko-Empire)",
    f"{FILE} 002 (2013) (Digital) (Kileko-Empire)",
    "Star Wars - War of the Bounty Hunters (2013) (Digital) (Kileko-Empire)",
    f"002 {FILE} (2013) (Digital) (Kileko-Empire)",
    f"{DOTS}.2013.TPB.Digital.Zone-Empire",
    f"{DOTS}.2013.Annual.Digital.Zone-Empire",
    f"{DOTS}.2013.002.Digital.Zone-Empire",
    f"{DOTS}.2013.French.Digital-Empire",
    f"{DOTS}.2013.The.Long.Way-Empire",
    f"{FILE} (2013) (Preview digital-Empire)",
    f"{FILE} (2013) (digital) (danke-Empire)",
]


def _add(tmp_path, title=ONE, **values):
    return books._add(tmp_path, title, **{"Type": "Print", **values})


def _accepted(name, title=ONE, **values):
    asked = {
        "nzbprov": "newznab",
        "provider_stat": {"type": "newznab", "id": 1, "active": True, "hits": 0},
        "booktype": "Print",
        "chktpb": 0,
        "IssueNumber": "1",
        "findcomiciss": "1",
        "intIss": 1000,
        "cmloopit": 3,
    }
    return books._accepted(name, title, **{**asked, **values})


@pytest.mark.parametrize("name", NAMES)
def test_a_release_without_the_number_is_taken_imported_and_linked(library, name):  # noqa: F811
    folder = _add(library)

    assert _accepted(name)
    assert books._imported(library, name + ".cbz") == [(name + ".cbz", "i1-1")]
    pipeline.write_download(folder / (name + ".cbz"))
    force_rescan("1")
    force_rescan("1")
    assert books._held() == {"i1-1": name + ".cbz"}


def test_a_name_that_says_one_shot_is_taken(library):  # noqa: F811
    _add(library)
    name = f"{FILE} One-Shot (2013) (digital-Empire)"

    assert _accepted(name)
    assert books._imported(library, name + ".cbz") == [(name + ".cbz", "i1-1")]


def test_a_comic_site_needs_no_tag(library):  # noqa: F811
    _add(library)

    assert _accepted(f"{FILE} (2013)", nzbprov="DDL(GetComics)", provider_stat={"type": "DDL", "id": 200})


@pytest.mark.parametrize("name", OTHERS)
def test_what_can_be_something_else_is_refused(library, name):  # noqa: F811
    _add(library)

    assert not _accepted(name)


@pytest.mark.parametrize(
    "values", [{"count": 2}, {"Type": "TPB"}, {"Corrected_Type": "TPB"}, {"ContentType": "manga"}], ids=str
)
def test_only_a_comic_with_one_issue_has_such_names(library, values):  # noqa: F811
    _add(library, **values)

    assert single_issue_names.with_number(NAMES[0], ONE, "1") == NAMES[0]


def test_an_issue_with_another_number_is_not_meant(library):  # noqa: F811
    _add(library)
    with db.get_engine().begin() as conn:
        conn.execute(issues.update().values(Issue_Number="3", Int_IssueNumber=3000))

    assert single_issue_names.with_number(NAMES[0], ONE, "1") == NAMES[0]


def test_a_database_that_does_not_answer_leaves_the_name_as_it_is(library, monkeypatch):  # noqa: F811
    _add(library)

    def locked(*_args):
        raise OperationalError("select", {}, Exception("database is locked"))

    monkeypatch.setattr(single_issue_names.db, "select_one", locked)

    assert single_issue_names.with_number(NAMES[0], ONE, "1") == NAMES[0]
    assert _accepted(f"{FILE} 001 (2013) (Digital)")


@pytest.mark.parametrize("name", ["Batman 2013 Annual (2013) (Digital)", "Batman.2013.Annual.001.2013.Digital"])
def test_a_year_in_the_title_is_not_the_number(library, name):  # noqa: F811
    _add(library, "Batman 2013 Annual")

    assert _accepted(name, "Batman 2013 Annual")
    assert books._imported(library, name + ".cbz") == [(name + ".cbz", "i1-1")]


@pytest.mark.parametrize("name, number", [(NAMES[0], ["i1-1"]), (OTHERS[2], []), (OTHERS[15], [])])
def test_a_scrambled_file_goes_by_the_release_name(library, name, number):  # noqa: F811
    _add(library)
    path = pipeline.write_download(library / "downloads" / name / "a8f3c1d9e2b74c10f5a61b7c9d0e2f38.cbz")

    found = match_folder(
        name,
        str(path.parent),
        release=name,
        issueid="i1-1",
        comicid="1",
        apicall=True,
        module="",
        extensions=(".cbz",),
        refresh_series=[].extend,
        rename=lambda _src, dst: dst,
    )

    assert [match.issue_id for match in found.library] == number


def test_the_file_stays_when_a_second_issue_is_listed(library):  # noqa: F811
    folder = _add(library)
    pipeline.write_download(folder / (NAMES[0] + ".cbz"))
    force_rescan("1")
    with db.get_engine().begin() as conn:
        row = dict(conn.execute(select(issues)).mappings().one())
        conn.execute(
            issues.insert().values(
                **{
                    **row,
                    "IssueID": "i2-1",
                    "Issue_Number": "2",
                    "Int_IssueNumber": 2000,
                    "Location": None,
                    "Status": "Wanted",
                }
            )
        )

    force_rescan("1")

    assert books._held() == {"i1-1": NAMES[0] + ".cbz"}


@pytest.mark.parametrize("known", [False, True])
@pytest.mark.parametrize("first", [f"{FILE} 001 (2013).cbz", "grabbed.cbz"])
def test_a_file_without_the_number_does_not_take_the_place_of_another(library, first, known):  # noqa: F811
    """It can be a book of the same name."""
    folder = _add(library)
    pipeline.write_download(folder / first)
    (folder / (NAMES[0] + ".cbz")).write_bytes((folder / first).read_bytes() + b"x" * 5000)
    if known:
        with db.get_engine().begin() as conn:
            conn.execute(issues.update().values(Location=first, Status="Downloaded"))

    force_rescan("1")
    force_rescan("1")

    assert books._held() == {"i1-1": first if known or "001" in first else NAMES[0] + ".cbz"}


@pytest.fixture
def one_issue(indexers):  # noqa: F811
    with indexers.engine.begin() as conn:
        listed = conn.execute(select(issues)).mappings().all()
        conn.execute(issues.delete().where(issues.c.IssueID != listed[0]["IssueID"]))
        conn.execute(issues.update().values(Issue_Number="1", Int_IssueNumber=1000))
    return indexers


def test_the_name_and_the_year_are_asked_for_once(one_issue):
    _listing(one_issue, [])

    _search()

    assert _asked(one_issue) == ["example series 001", "example series 2011", "example series 01", "example series 1"]


def test_a_release_without_the_number_is_found(one_issue):
    wanted = "Example Series (2011) (Digital) (Zone-Empire)"
    _listing(one_issue, ["Example Series Omnibus (2011) (Digital) (Zone-Empire)", wanted])

    _search()

    assert one_issue.taken == [wanted]
    assert _asked(one_issue) == ["example series 001", "example series 2011"]


def test_a_release_with_the_number_costs_no_request_more(one_issue):
    _listing(one_issue, ["Example Series 001 (2011) (Digital)", "Example Series (2011) (Digital)"])

    _search()

    assert _asked(one_issue) == ["example series 001"]


@pytest.mark.parametrize("status", [429, 500])
def test_an_indexer_that_refuses_the_second_query_is_left_alone(one_issue, status):
    _listing(one_issue, [])

    def refuse(_host, query):
        if query == "example series 2011":
            response = requests.Response()
            response.status_code = status
            return response

    one_issue.before_answer = refuse

    _search()

    assert _asked(one_issue) == ["example series 001", "example series 2011"]
