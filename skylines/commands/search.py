from __future__ import print_function

import click

from skylines.model import User, Club, Airport
from skylines.model.search import combined_search_query, escape_tokens

MODELS = [User, Club, Airport]


class Search(object):
    def run(self, tokens):
        for u in self.search_query(tokens).limit(20):
            model = globals()[u.model]
            instance = model.get(u.id)

            print(u.weight, instance, u.details)

    def search_query(self, tokens):
        tokens = escape_tokens(tokens)
        return combined_search_query(MODELS, tokens)


search_command = click.Command(
    "search",
    callback=Search().run,
    params=[
        click.Argument(["tokens"], nargs=-1, metavar="TOKEN"),
    ],
)
