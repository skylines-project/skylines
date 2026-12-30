# -*- coding: utf-8 -*-

from skylines.model import User, Club, Airport
from skylines.model.search import combined_search_query, escape_tokens, text_to_tokens
from tests.data import add_fixtures, airports, clubs, users

MODELS = [User, Club, Airport]


def search(text):
    # Split the search text into tokens and escape them properly
    tokens = text_to_tokens(text)
    tokens = escape_tokens(tokens)

    # Create combined search query
    return combined_search_query(MODELS, tokens)


def test_tokenizer():
    # Check that this does not throw exceptions
    text_to_tokens(u"\\")
    text_to_tokens(u"blabla \\")
    text_to_tokens(u'"')
    text_to_tokens(u'"blabla \\')

    # Check that the tokenizer returns expected results
    assert text_to_tokens(u"a b c") == [u"a", u"b", u"c"]
    assert text_to_tokens(u"a 'b c'") == [u"a", u"b c"]
    assert text_to_tokens(u'a "b c" d') == [u"a", u"b c", u"d"]
    assert text_to_tokens(u'old "mac donald" has a FARM') == [
        u"old",
        u"mac donald",
        u"has",
        u"a",
        u"FARM",
    ]


def test_escaping():
    assert escape_tokens([u"hello!"]) == [u"hello!"]
    assert escape_tokens([u"hello *!"]) == [u"hello %!"]
    assert escape_tokens([u"hello %!"]) == [u"hello \\%!"]
    assert escape_tokens([u"hello _!"]) == [u"hello \\_!"]


def test_search(test_user, test_admin):
    assert search(u"example").count() == 2
    assert search(u"user").count() == 1
    assert search(u"man").count() == 1
    assert search(u"man*er").count() == 1
    assert search(u"*er").count() == 2
    assert search(u"exa*er").count() == 2
    assert search(u"exp*er").count() == 0
    assert search(u"xyz").count() == 0


def test_type_and_id_filters(db_session):
    # Explicit ids so ids: filters cannot collide across user/club/airport sequences
    john = users.john(id=101)
    jane = users.jane(id=102)
    lva = clubs.lva(id=201)
    sfn = clubs.sfn(id=202)
    edka = airports.merzbrueck(id=301)
    add_fixtures(db_session, john, jane, lva, sfn, edka)

    club_results = search(u"type:club").all()
    assert sorted(r.id for r in club_results) == sorted([lva.id, sfn.id])
    assert all(r.model == "Club" for r in club_results)

    mixed = search(u"types:user,club").all()
    assert {r.model for r in mixed} == {"User", "Club"}
    assert edka.id not in [r.id for r in mixed if r.model == "Airport"]

    by_ids = search(u"ids:101,201").all()
    assert {(r.model, r.id) for r in by_ids} == {
        ("User", 101),
        ("Club", 201),
    }

    typed_word = search(u"type:club aachen").all()
    assert [r.id for r in typed_word] == [lva.id]
    assert typed_word[0].model == "Club"
