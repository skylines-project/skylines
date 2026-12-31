# -*- coding: utf-8 -*-
"""Setup the SkyLines application"""

from faker import Faker

from skylines.model import User


def test_admin():
    u = User()
    u.first_name = "Example"
    u.last_name = "Manager"
    u.email_address = "manager@somedomain.com"
    u.password = u.original_password = "managepass"
    u.admin = True
    return u


def test_user():
    u1 = User()
    u1.first_name = "Example"
    u1.last_name = "User"
    u1.email_address = "example@test.de"
    u1.password = u1.original_password = "test"
    u1.tracking_key = 123456
    u1.tracking_delay = 2
    return u1


def test_users(n=50):
    fake = Faker(locale="de_DE")
    fake.seed(42)

    users = []
    for i in range(n):
        u = User()
        u.first_name = fake.first_name()
        u.last_name = fake.last_name()
        u.email_address = fake.email()
        u.password = u.original_password = fake.password()
        u.tracking_key = fake.random_number(digits=6)

        users.append(u)

    return users


def john(**kwargs):
    user = User(first_name="John", last_name="Doe", email_address="johnny@doe.com")
    user.original_password = user.password = "jane123"
    return user.apply_kwargs(kwargs)


def jane(**kwargs):
    user = User(first_name="Jane", last_name="Doe", email_address="jane@doe.com")
    user.original_password = user.password = "johnny"
    return user.apply_kwargs(kwargs)


def max(**kwargs):
    user = User(
        first_name="Max", last_name="Mustermann", email_address="max@mustermann.name"
    )
    user.original_password = user.password = "secret123"
    return user.apply_kwargs(kwargs)
