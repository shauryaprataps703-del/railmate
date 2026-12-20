
import secrets
import string
from datetime import date

import pandas as pd

from modules.database import get_connection


def get_stations():
    """Return all stations as a DataFrame."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT station_id, station_code, station_name, city
                FROM stations
                ORDER BY station_name
            """)
            rows = cursor.fetchall()
        return pd.DataFrame(rows)
    finally:
        conn.close()


def search_trains(source_station_id, dest_station_id, journey_date):
    """Find trains travelling between two stations in the correct order."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT
                    t.train_number,
                    t.train_name,
                    origin.station_code AS source_code,
                    origin.station_name AS source_name,
                    COALESCE(origin_stop.departure_time, t.departure_time)
                        AS departure_time,
                    destination.station_code AS dest_code,
                    destination.station_name AS dest_name,
                    COALESCE(destination_stop.arrival_time, t.arrival_time)
                        AS arrival_time,
                    destination_stop.stop_order - origin_stop.stop_order
                        AS distance_km,
                    inventory.coach_class,
                    inventory.fare AS base_fare,
                    inventory.available_seats
                FROM trains t
                JOIN train_stops origin_stop
                    ON origin_stop.train_number = t.train_number
                JOIN stations origin
                    ON origin.station_code = origin_stop.station_code
                JOIN train_stops destination_stop
                    ON destination_stop.train_number = t.train_number
                JOIN stations destination
                    ON destination.station_code = destination_stop.station_code
                LEFT JOIN train_inventory inventory
                    ON inventory.train_number = t.train_number
                    AND inventory.journey_date = %s
                WHERE origin.station_id = %s
                    AND destination.station_id = %s
                    AND origin_stop.stop_order < destination_stop.stop_order
                ORDER BY departure_time, t.train_number, inventory.coach_class
            """, (journey_date, source_station_id, dest_station_id))
            rows = cursor.fetchall()
        return pd.DataFrame(rows)
    finally:
        conn.close()


def create_booking(
    user_id,
    train_number,
    source_code,
    dest_code,
    journey_date,
    coach_class,
    passengers
):
    """Create a booking and reduce available inventory seats."""
    if not passengers:
        return False, "Please add at least one passenger."

    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT inventory_id, fare, available_seats
                FROM train_inventory
                WHERE train_number = %s
                    AND journey_date = %s
                    AND coach_class = %s
                FOR UPDATE
            """, (train_number, journey_date, coach_class))

            inventory = cursor.fetchone()

            if not inventory:
                conn.rollback()
                return False, "No inventory is available for this train and class."

            if inventory["available_seats"] < len(passengers):
                conn.rollback()
                return False, "Not enough seats are available."

            total_fare = float(inventory["fare"]) * len(passengers)

            pnr = "RM" + "".join(
                secrets.choice(string.digits) for _ in range(10)
            )

            cursor.execute("""
                INSERT INTO bookings (
                    pnr, user_id, train_number, journey_date,
                    coach_class, total_fare, status, source_code, dest_code
                )
                VALUES (%s, %s, %s, %s, %s, %s, 'CONFIRMED', %s, %s)
            """, (
                pnr, user_id, train_number, journey_date,
                coach_class, total_fare, source_code, dest_code
            ))

            booking_id = cursor.lastrowid

            for index, passenger in enumerate(passengers, start=1):
                cursor.execute("""
                    INSERT INTO passengers (
                        full_name, age, gender, berth_pref
                    )
                    VALUES (%s, %s, %s, %s)
                """, (
                    passenger["full_name"],
                    passenger["age"],
                    passenger["gender"],
                    passenger.get("berth_preference", "NO_PREF")
                ))

                passenger_id = cursor.lastrowid
                seat_label = f"SIM-{index:02d}"

                cursor.execute("""
                    INSERT INTO booking_passengers (
                        booking_id, passenger_id, seat_label
                    )
                    VALUES (%s, %s, %s)
                """, (booking_id, passenger_id, seat_label))

            cursor.execute("""
                UPDATE train_inventory
                SET available_seats = available_seats - %s
                WHERE inventory_id = %s
            """, (len(passengers), inventory["inventory_id"]))

        conn.commit()
        return True, pnr

    except Exception as error:
        conn.rollback()
        return False, f"Booking failed: {error}"

    finally:
        conn.close()


def get_booking_by_pnr(pnr):
    """Fetch booking details and its passengers using a PNR."""
    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT
                    b.*,
                    b.pnr AS pnr_number,
                    t.train_name,
                    origin.station_name AS source_name,
                    origin.station_code AS source_code,
                    destination.station_name AS dest_name,
                    destination.station_code AS dest_code
                FROM bookings b
                LEFT JOIN trains t
                    ON t.train_number = b.train_number
                LEFT JOIN stations origin
                    ON origin.station_code = b.source_code
                LEFT JOIN stations destination
                    ON destination.station_code = b.dest_code
                WHERE b.pnr = %s
            """, (pnr,))

            booking = cursor.fetchone()

            if not booking:
                return None, []

            cursor.execute("""
                SELECT
                    p.passenger_id,
                    p.full_name,
                    p.age,
                    p.gender,
                    p.berth_pref AS berth_preference,
                    bp.seat_label AS seat_number
                FROM booking_passengers bp
                JOIN passengers p
                    ON p.passenger_id = bp.passenger_id
                WHERE bp.booking_id = %s
                ORDER BY p.passenger_id
            """, (booking["booking_id"],))

            passengers = cursor.fetchall()

        return booking, passengers

    finally:
        conn.close()


def get_user_bookings(user_id):
    """Return all bookings belonging to one user."""
    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT
                    b.booking_id,
                    b.pnr,
                    b.pnr AS pnr_number,
                    b.train_number,
                    t.train_name,
                    b.journey_date,
                    b.coach_class,
                    b.total_fare,
                    b.status,
                    b.source_code,
                    origin.station_name AS source_name,
                    b.dest_code,
                    destination.station_name AS dest_name,
                    b.booked_at
                FROM bookings b
                LEFT JOIN trains t
                    ON t.train_number = b.train_number
                LEFT JOIN stations origin
                    ON origin.station_code = b.source_code
                LEFT JOIN stations destination
                    ON destination.station_code = b.dest_code
                WHERE b.user_id = %s
                ORDER BY b.booked_at DESC
            """, (user_id,))

            rows = cursor.fetchall()

        return pd.DataFrame(rows)

    finally:
        conn.close()


def cancel_booking(pnr, user_id):
    """Cancel only the requesting user's confirmed booking."""
    conn = get_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT *
                FROM bookings
                WHERE pnr = %s AND user_id = %s
                FOR UPDATE
            """, (pnr, user_id))

            booking = cursor.fetchone()

            if not booking:
                conn.rollback()
                return False, "Booking not found for your account."

            if booking["status"] != "CONFIRMED":
                conn.rollback()
                return False, "This booking is already cancelled."

            cursor.execute("""
                SELECT COUNT(*) AS passenger_count
                FROM booking_passengers
                WHERE booking_id = %s
            """, (booking["booking_id"],))

            passenger_count = cursor.fetchone()["passenger_count"]

            cursor.execute("""
                UPDATE train_inventory
                SET available_seats = available_seats + %s
                WHERE train_number = %s
                    AND journey_date = %s
                    AND coach_class = %s
            """, (
                passenger_count,
                booking["train_number"],
                booking["journey_date"],
                booking["coach_class"]
            ))

            cursor.execute("""
                UPDATE bookings
                SET status = 'CANCELLED'
                WHERE booking_id = %s
            """, (booking["booking_id"],))

        conn.commit()
        return True, "Booking cancelled successfully."

    except Exception as error:
        conn.rollback()
        return False, f"Cancellation failed: {error}"

    finally:
        conn.close()
