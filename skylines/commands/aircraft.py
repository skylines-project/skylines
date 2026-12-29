from __future__ import print_function

import click
from skylines.database import db
from skylines.model import AircraftModel

manager = click.Group(help="Perform operations related to the aircraft tables")


@manager.command("add_model")
@click.argument("name")
@click.option("-k", "--kind", default=0)
@click.option("-i", "--index", default=0)
def add_model(name, kind, index):
    """ Add a new aircraft model to the database """

    model = AircraftModel(name=name, kind=kind)
    if index > 0:
        model.igc_index = model.dmst_index = index

    db.session.add(model)
    db.session.commit()


@manager.command("remove_model")
@click.argument("index")
def remove_model(index):
    """ Remove the aircraft model from database """
    AircraftModel.query(id=index).delete()
    db.session.commit()


@manager.command("_list")
def _list():
    """ Shows the list of aircrafts"""
    aircraftModels = AircraftModel.query().all()
    print(aircraftModels)


@manager.command("kind_enum")
def kind_enum():
    """ Shows possible values of kind property"""
    print(
        """
0 unspecified
1 glider
2 motor glider
3 paraglider
4 hangglider
5 ul glider
"""
    )
