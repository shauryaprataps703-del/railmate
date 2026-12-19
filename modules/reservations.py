import secrets
import pandas as pd
import pymysql
from pymysql.cursors import DictCursor
from modules.database import get_connection


def _close_connection(conn):
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def get_stations():
    conn = None
    try:
        conn = get_connection()
        if conn is None:
            return pd.DataFrame()
        query = """
            SELECT station_id, station_code, station_name, city
            FROM stations
            ORDER BY station_name
        """
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
            columns = [col[0] for col in cur.description] if cur.description else []
        return pd.DataFrame(rows, columns=columns)
    finally:
        _close_connection(conn)


def search_trains(source_station_id, dest_station_id, journey_date):
    if source_station_id == dest_station_id:
        return pd.DataFrame()

    conn = None
    try:
        conn = get_connection()
        if conn is None:
            return pd.DataFrame()

        query = """
            SELECT
                t.train_id,
                t.train_number,
                t.train_name,
                t.base_fare,
                st1.station_code AS source_code,
                s1.departure_time,
                st2.station_code AS dest_code,
                s2.arrival_time,
                (s2.distance_km - s1.distance_km) AS distance_km,
                COALESCE(ti.available_seats, t.total_seats) AS available_seats
            FROM trains t
            JOIN train_stops s1
                ON t.train_id = s1.train_id AND s1.station_id = %s
            JOIN stations st1
                ON s1.station_id = st1.station_id
            JOIN train_stops s2
                ON t.train_id = s2.train_id AND s2.station_id = %s
            JOIN stations st2
                ON s2.station_id = st2.station_id
            LEFT JOIN train_inventory ti
                ON t.train_id = ti.train_id AND ti.journey_date = %s
            WHERE s1.stop_sequence < s2.stop_sequence
            ORDER BY s1.departure_time
        """
        params = (int(source_station_id), int(dest_station_id), str(journey_date))
        with conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
            columns = [col[0] for col in cur.description] if cur.description else []
        return pd.DataFrame(rows, columns=columns)
    finally:
        _close_connection(conn)


def _generate_pnr(cursor):
    while True:
        pnr = f"RM{secrets.randbelow(90000000) + 10000000}"
        cursor.execute("SELECT 1 FROM bookings WHERE pnr_number = %s", (pnr,))
        if cursor.fetchone() is None:
            return pnr


def create_booking(
    user_id,
    train_id,
    source_station_id,
    dest_station_id,
    journey_date,
    passengers,
):
    if not passengers:
        return False, "Add at least one passenger."

    conn = None
    try:
        conn = get_connection()
        if conn is None:
            return False, "Database connection failed."

        conn.begin()
        cursor = conn.cursor(DictCursor)

        cursor.execute(
            "SELECT base_fare, total_seats FROM trains WHERE train_id = %s",
            (int(train_id),),
        )
        train = cursor.fetchone()
        if not train:
            conn.rollback()
            return False, "Selected train was not found."

        cursor.execute(
            """
            SELECT inventory_id, available_seats
            FROM train_inventory
            WHERE train_id = %s AND journey_date = %s
            FOR UPDATE
            """,
            (int(train_id), str(journey_date)),
        )
        inv = cursor.fetchone()

        if inv is None:
            cursor.execute(
                """
                INSERT INTO train_inventory (train_id, journey_date, available_seats)
                VALUES (%s, %s, %s)
                """,
                (int(train_id), str(journey_date), int(train["total_seats"])),
            )
            available_seats = int(train["total_seats"])
        else:
            available_seats = int(inv["available_seats"])

        seat_count = len(passengers)
        if available_seats < seat_count:
            conn.rollback()
            return False, f"Only {available_seats} seat(s) available."

        cursor.execute(
            """
            UPDATE train_inventory
            SET available_seats = available_seats - %s
            WHERE train_id = %s AND journey_date = %s
            """,
            (seat_count, int(train_id), str(journey_date)),
        )

        total_fare = float(train["base_fare"]) * seat_count
        pnr = _generate_pnr(cursor)

        cursor.execute(
            """
            INSERT INTO bookings (
                pnr_number, user_id, train_id,
                source_station_id, destination_station_id,
                journey_date, total_fare, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'CONFIRMED')
            """,
            (
                pnr,
                int(user_id),
                int(train_id),
                int(source_station_id),
                int(dest_station_id),
                str(journey_date),
                total_fare,
            ),
        )
        booking_id = cursor.lastrowid

        start_seat = int(train["total_seats"]) - available_seats + 1
        for idx, pax in enumerate(passengers):
            cursor.execute(
                """
                INSERT INTO passengers (full_name, age, gender, berth_preference)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    pax["full_name"].strip(),
                    int(pax["age"]),
                    pax["gender"],
                    pax.get("berth_preference", "No Preference"),
                ),
            )
            passenger_id = cursor.lastrowid
            seat_label = f"S1-{start_seat + idx}"
            cursor.execute(
                """
                INSERT INTO booking_passengers (booking_id, passenger_id, seat_number)
                VALUES (%s, %s, %s)
                """,
                (booking_id, passenger_id, seat_label),
            )

        conn.commit()
        cursor.close()
        return True, f"Booking confirmed! PNR: {pnr}"
    except pymysql.Error as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return False, f"Booking failed: {exc}"
    finally:
        _close_connection(conn)


def cancel_booking(pnr_number):
    conn = None
    try:
        conn = get_connection()
        if conn is None:
            return False, "Database connection failed."

        conn.begin()
        cursor = conn.cursor(DictCursor)

        cursor.execute(
            """
            SELECT booking_id, train_id, journey_date, status
            FROM bookings
            WHERE pnr_number = %s
            FOR UPDATE
            """,
            (pnr_number.strip().upper(),),
        )
        booking = cursor.fetchone()
        if not booking:
            conn.rollback()
            return False, "PNR not found."
        if booking["status"] == "CANCELLED":
            conn.rollback()
            return False, "Booking is already cancelled."

        cursor.execute(
            "SELECT COUNT(*) AS pax_count FROM booking_passengers WHERE booking_id = %s",
            (booking["booking_id"],),
        )
        pax_count = int(cursor.fetchone()["pax_count"])

        cursor.execute(
            "UPDATE bookings SET status = 'CANCELLED' WHERE booking_id = %s",
            (booking["booking_id"],),
        )
        cursor.execute(
            """
            UPDATE train_inventory
            SET available_seats = available_seats + %s
            WHERE train_id = %s AND journey_date = %s
            """,
            (pax_count, booking["train_id"], booking["journey_date"]),
        )

        conn.commit()
        cursor.close()
        return True, f"PNR {pnr_number.strip().upper()} cancelled and {pax_count} seat(s) restored."
    except pymysql.Error as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return False, f"Cancellation failed: {exc}"
    finally:
        _close_connection(conn)


def get_booking_by_pnr(pnr_number):
    conn = None
    try:
        conn = get_connection()
        if conn is None:
            return None, []

        cursor = conn.cursor(DictCursor)
        cursor.execute(
            """
            SELECT
                b.booking_id,
                b.pnr_number,
                b.journey_date,
                b.total_fare,
                b.status,
                t.train_number,
                t.train_name,
                s1.station_code AS source_code,
                s1.station_name AS source_name,
                s2.station_code AS dest_code,
                s2.station_name AS dest_name
            FROM bookings b
            JOIN trains t ON b.train_id = t.train_id
            JOIN stations s1 ON b.source_station_id = s1.station_id
            JOIN stations s2 ON b.destination_station_id = s2.station_id
            WHERE b.pnr_number = %s
            """,
            (pnr_number.strip().upper(),),
        )
        booking = cursor.fetchone()
        if not booking:
            cursor.close()
            return None, []

        cursor.execute(
            """
            SELECT
                p.full_name,
                p.age,
                p.gender,
                p.berth_preference,
                bp.seat_number
            FROM booking_passengers bp
            JOIN passengers p ON bp.passenger_id = p.passenger_id
            WHERE bp.booking_id = %s
            """,
            (booking["booking_id"],),
        )
        passengers = cursor.fetchall()
        cursor.close()
        return booking, passengers
    finally:
        _close_connection(conn)


def get_user_bookings(user_id):
    conn = None
    try:
        conn = get_connection()
        if conn is None:
            return []

        cursor = conn.cursor(DictCursor)
        cursor.execute(
            """
            SELECT
                b.pnr_number,
                t.train_number,
                t.train_name,
                s1.station_code AS src,
                s2.station_code AS dst,
                b.journey_date,
                b.total_fare,
                b.status
            FROM bookings b
            JOIN trains t ON b.train_id = t.train_id
            JOIN stations s1 ON b.source_station_id = s1.station_id
            JOIN stations s2 ON b.destination_station_id = s2.station_id
            WHERE b.user_id = %s
            ORDER BY b.booking_id DESC
            """,
            (int(user_id),),
        )
        rows = cursor.fetchall()
        cursor.close()
        return rows
    finally:
        _close_connection(conn)
