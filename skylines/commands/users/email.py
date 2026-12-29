from __future__ import absolute_import, print_function

import click

import io
import smtplib
from email.mime.text import MIMEText
from email.utils import formatdate
from flask import current_app

from skylines.database import db
from skylines.model import User


class Email(object):
    """ Send email to all users """

    def run(self, path):
        with io.open(path, mode="r", encoding="utf-8") as f:
            content = f.read()
            title, text = [str.strip() for str in content.split("---")]

        users_query = (
            db.session.query(User).filter(User.email_address != None).order_by(User.id)
        )

        for user in users_query:
            print(
                u"Sending email to {} (ID: {})...".format(user.name, user.id).encode(
                    "utf-8"
                )
            )

            try:
                custom_text = u"Hello {},\n\n{}".format(user.name, text)

                msg = MIMEText(custom_text.encode("utf-8"), "plain", "utf-8")
                msg["Subject"] = title.encode("utf-8")
                msg["From"] = current_app.config["EMAIL_FROM"]
                msg["To"] = user.email_address.encode("ascii")
                msg["Date"] = formatdate(localtime=1)

                smtp = smtplib.SMTP(current_app.config["SMTP_SERVER"])
                smtp.ehlo()
                smtp.sendmail(
                    current_app.config["EMAIL_FROM"].encode("ascii"),
                    user.email_address.encode("ascii"),
                    msg.as_string(),
                )
                smtp.quit()

            except BaseException as e:
                print("Sending email failed: {}", e)


email_command = click.Command(
    "email",
    callback=Email().run,
    help=Email.__doc__,
    params=[
        click.Argument(["path"]),
    ],
)
