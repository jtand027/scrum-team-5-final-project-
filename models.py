from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Reservation(db.Model):
    __tablename__ = "reservations"

    id = db.Column("id", db.Integer, primary_key=True, autoincrement=True)
    passenger_name = db.Column("passengerName", db.Text, nullable=False)
    seat_row = db.Column("seatRow", db.Integer, nullable=False)
    seat_column = db.Column("seatColumn", db.Integer, nullable=False)
    code = db.Column("eTicketNumber", db.Text, nullable=False)
    created = db.Column("created", db.DateTime, nullable=False,
                        server_default=db.func.current_timestamp())


class Admin(db.Model):
    __tablename__ = "admins"

    username = db.Column("username", db.Text, primary_key=True)
    password = db.Column("password", db.Text, nullable=False)
