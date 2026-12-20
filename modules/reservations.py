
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
                ts1.departure_time,
                st2.station_code AS dest_code,
                ts2.arrival_time,
                GREATEST(
                    ts2.distance_km - ts1.distance_km, 0
                ) AS distance_km,
                COALESCE(
                    ti.available_seats, t.total_seats
                ) AS available_seats

            FROM trains t

            JOIN train_stops ts1
                ON t.train_id = ts1.train_id

            JOIN stations st1
                ON ts1.station_id = st1.station_id

            JOIN train_stops ts2
                ON t.train_id = ts2.train_id

            JOIN stations st2
                ON ts2.station_id = st2.station_id

            LEFT JOIN train_inventory ti
                ON t.train_id = ti.train_id
                AND ti.journey_date = %s

            WHERE ts1.station_id = %s
              AND ts2.station_id = %s
              AND ts1.stop_sequence < ts2.stop_sequence

            ORDER BY ts1.departure_time
        """

        with conn.cursor() as cur:
            cur.execute(
                query,
                (
                    journey_date,
                    int(source_station_id),
                    int(dest_station_id),
                )
            )

            rows = cur.fetchall()
            columns = [
                col[0] for col in cur.description
            ] if cur.description else []

        return pd.DataFrame(rows, columns=columns)

    finally:
        _close_connection(conn)
