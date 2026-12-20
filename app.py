
import datetime as dt

import pandas as pd
import streamlit as st

from modules.auth import login_user, register_user
from modules.database import test_connection
from modules.reservations import (
    cancel_booking,
    create_booking,
    get_booking_by_pnr,
    get_stations,
    get_user_bookings,
    search_trains,
)

st.set_page_config(
    page_title="RailMate",
    page_icon="🚆",
    layout="wide"
)

st.markdown(
    """
    <style>
        .stApp {
            background: radial-gradient(circle at top left, #172554 0%, #0b1120 48%, #070b14 100%);
            color: #e2e8f0;
        }
        .hero-banner {
            background: linear-gradient(135deg, #1e293b 0%, #0f172a 60%, #451a03 100%);
            border: 1px solid rgba(245, 158, 11, 0.35);
            color: #f8fafc;
            padding: 1.4rem 1.6rem;
            border-radius: 14px;
            margin-bottom: 1rem;
        }
        .hero-banner h1 {
            margin: 0;
            font-size: 1.8rem;
            color: #fbbf24;
        }
        .hero-banner p {
            margin: 0.35rem 0 0 0;
            color: #cbd5e1;
            font-size: 0.95rem;
        }
        .train-card {
            background: #131c31;
            border: 1px solid #263554;
            border-left: 5px solid #f59e0b;
            border-radius: 12px;
            padding: 1rem 1.2rem;
            margin-bottom: 0.75rem;
            color: #e2e8f0;
        }
        .badge-ok {
            background: rgba(16, 185, 129, 0.18);
            color: #34d399;
            border: 1px solid rgba(16, 185, 129, 0.4);
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
        }
        .badge-cancel {
            background: rgba(244, 63, 94, 0.18);
            color: #fb7185;
            border: 1px solid rgba(244, 63, 94, 0.4);
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def _fmt_time(value):
    if hasattr(value, "total_seconds"):
        total_mins = int(value.total_seconds() // 60) % (24 * 60)
        return f"{total_mins // 60:02d}:{total_mins % 60:02d}"
    return str(value)[:5]


def _berth_value(label):
    mapping = {
        "No Preference": "NO_PREF",
        "Lower": "LOWER",
        "Middle": "MIDDLE",
        "Upper": "UPPER",
        "Side Lower": "SIDE_LOWER",
        "Side Upper": "SIDE_UPPER",
    }
    return mapping[label]


if "user" not in st.session_state:
    st.session_state["user"] = None

user = st.session_state["user"]

st.markdown(
    """
    <div class="hero-banner">
        <h1>🚆 RailMate — Railway Reservation System</h1>
        <p>Account-backed bookings, seat inventory, PNR tracking, and e-tickets</p>
    </div>
    """,
    unsafe_allow_html=True,
)

st.info(
    "RailMate is an educational railway reservation simulation. "
    "Its demonstration trains and schedules are not actual railway services."
)

with st.sidebar:
    st.header("System Status")

    connection_ok, connection_msg = test_connection()

    if connection_ok:
        st.success(connection_msg)
    else:
        st.error(connection_msg)

    st.divider()

    if user:
        st.markdown(f"**Signed in:** {user['full_name']}")
        st.caption(user["email"])

        if st.button("Log Out", use_container_width=True):
            st.session_state["user"] = None
            st.rerun()
    else:
        st.info("Sign in or create an account to book tickets.")


stations_df = get_stations()

if stations_df.empty:
    st.warning("No stations found in the database.")
    st.stop()

station_labels = {
    f"{row['station_code']} — {row['station_name']}": int(row["station_id"])
    for _, row in stations_df.iterrows()
}

label_list = list(station_labels.keys())

m1, m2, m3 = st.columns(3)

m1.metric("Stations", len(stations_df))
m2.metric("Account", user["full_name"] if user else "Guest")
m3.metric("Database", "railmate_db")

tab_book, tab_pnr, tab_mine, tab_cancel, tab_auth = st.tabs(
    [
        "Search & Book",
        "PNR Status & E-Ticket",
        "My Bookings",
        "Cancel Ticket",
        "Account",
    ]
)


# --------------------------------------------------
# SEARCH AND BOOK
# --------------------------------------------------

with tab_book:

    st.subheader("Find Your Train")

    col1, col2, col3 = st.columns(3)

    with col1:
        src_label = st.selectbox(
            "Source Station",
            label_list,
            index=min(3, len(label_list) - 1),
        )

    with col2:
        dst_label = st.selectbox(
            "Destination Station",
            label_list,
            index=0,
        )

    with col3:
        journey_date = st.date_input(
            "Journey Date",
            value=dt.date.today() + dt.timedelta(days=7),
            min_value=dt.date.today(),
        )

    src_id = station_labels[src_label]
    dst_id = station_labels[dst_label]

    if src_id == dst_id:
        st.info("Please select different source and destination stations.")

    else:
        trains_df = search_trains(
            src_id,
            dst_id,
            journey_date,
        )

        if trains_df.empty:
            st.info("No trains cover this route yet.")

        else:
            st.subheader("Available Trains")

            unique_trains = trains_df.drop_duplicates(
                subset=["train_number"]
            )

            for _, row in unique_trains.iterrows():

                departure = _fmt_time(row["departure_time"])
                arrival = _fmt_time(row["arrival_time"])

                st.markdown(
                    f"""
                    <div class="train-card">
                        <strong>{row['train_number']} — {row['train_name']}</strong>
                        <br/>
                        {row['source_code']} ({departure})
                        → {row['dest_code']} ({arrival})
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            available_options = trains_df[
                trains_df["coach_class"].notna()
                & (trains_df["available_seats"].fillna(0) > 0)
            ].copy()

            if available_options.empty:
                st.warning(
                    "No coach-class inventory is available for this date. "
                    "Please check again after demo inventory is added."
                )

            else:
                option_labels = {}

                for _, row in available_options.iterrows():

                    label = (
                        f"{row['train_number']} — {row['train_name']} | "
                        f"{row['coach_class']} | "
                        f"₹{float(row['base_fare']):.2f} | "
                        f"{int(row['available_seats'])} seats"
                    )

                    option_labels[label] = row

                selected_label = st.selectbox(
                    "Select Train and Coach Class",
                    list(option_labels.keys()),
                )

                selected_train = option_labels[selected_label]

                st.write(
                    f"**Selected class:** {selected_train['coach_class']}"
                )

                pax_count = st.number_input(
                    "Number of Passengers",
                    min_value=1,
                    max_value=min(
                        6,
                        int(selected_train["available_seats"]),
                    ),
                    value=1,
                    step=1,
                )

                passengers = []

                for i in range(int(pax_count)):

                    st.markdown(f"**Passenger {i + 1}**")

                    c1, c2, c3, c4 = st.columns([3, 1, 2, 2])

                    name = c1.text_input(
                        "Full Name",
                        key=f"name_{i}",
                    )

                    age = c2.number_input(
                        "Age",
                        min_value=1,
                        max_value=120,
                        value=18,
                        key=f"age_{i}",
                    )

                    gender = c3.selectbox(
                        "Gender",
                        ["Male", "Female", "Other"],
                        key=f"gender_{i}",
                    )

                    berth = c4.selectbox(
                        "Berth Preference",
                        [
                            "No Preference",
                            "Lower",
                            "Middle",
                            "Upper",
                            "Side Lower",
                            "Side Upper",
                        ],
                        key=f"berth_{i}",
                    )

                    passengers.append(
                        {
                            "full_name": name.strip(),
                            "age": int(age),
                            "gender": gender,
                            "berth_preference": _berth_value(berth),
                        }
                    )

                total_fare = (
                    float(selected_train["base_fare"]) * int(pax_count)
                )

                st.metric(
                    "Estimated Total Fare",
                    f"₹{total_fare:.2f}",
                )

                if st.button("Confirm Booking", type="primary"):

                    if not user:
                        st.error(
                            "Please log in under the Account tab before booking."
                        )

                    elif any(not p["full_name"] for p in passengers):
                        st.error(
                            "Enter a full name for every passenger."
                        )

                    else:
                        success, message = create_booking(
                            user_id=user["user_id"],
                            train_number=selected_train["train_number"],
                            source_code=selected_train["source_code"],
                            dest_code=selected_train["dest_code"],
                            journey_date=journey_date,
                            coach_class=selected_train["coach_class"],
                            passengers=passengers,
                        )

                        if success:
                            st.success(
                                f"Booking successful! Your PNR is {message}"
                            )
                            st.balloons()
                        else:
                            st.error(message)


# --------------------------------------------------
# PNR STATUS AND E-TICKET
# --------------------------------------------------

with tab_pnr:

    st.subheader("Check Booking Status")

    pnr_lookup = st.text_input(
        "Lookup PNR Number",
        placeholder="Enter your RailMate PNR",
        key="pnr_lookup",
    )

    if st.button("Check PNR Status"):

        if not pnr_lookup.strip():
            st.error("Enter a PNR number.")

        else:
            booking, pax_rows = get_booking_by_pnr(
                pnr_lookup.strip().upper()
            )

            if not booking:
                st.warning("No booking found for that PNR.")

            else:
                badge = (
                    "badge-ok"
                    if booking["status"] == "CONFIRMED"
                    else "badge-cancel"
                )

                st.markdown(
                    f"""
                    <div class="train-card">
                        <strong>PNR: {booking['pnr_number']}</strong>
                        &nbsp; <span class="{badge}">{booking['status']}</span>
                        <br/>
                        Train: {booking['train_number']} — {booking['train_name']}
                        <br/>
                        Route: {booking['source_name']} ({booking['source_code']})
                        → {booking['dest_name']} ({booking['dest_code']})
                        <br/>
                        Date: {booking['journey_date']}
                        &nbsp;|&nbsp; Class: {booking['coach_class']}
                        <br/>
                        Total Fare: ₹{float(booking['total_fare']):.2f}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                if pax_rows:
                    st.dataframe(
                        pd.DataFrame(pax_rows),
                        use_container_width=True,
                        hide_index=True,
                    )

                receipt_lines = [
                    "RAILMATE E-TICKET RECEIPT",
                    f"PNR: {booking['pnr_number']}",
                    f"Status: {booking['status']}",
                    f"Train: {booking['train_number']} - {booking['train_name']}",
                    f"Route: {booking['source_code']} -> {booking['dest_code']}",
                    f"Date: {booking['journey_date']}",
                    f"Class: {booking['coach_class']}",
                    f"Total Fare: INR {float(booking['total_fare']):.2f}",
                    "",
                    "Passengers:",
                ]

                receipt_lines += [
                    (
                        f"- {p['full_name']} "
                        f"({p['age']}/{p['gender']}) | "
                        f"Berth: {p['berth_preference']} | "
                        f"Seat: {p['seat_number']}"
                    )
                    for p in pax_rows
                ]

                st.download_button(
                    "Download E-Ticket (.txt)",
                    data="\n".join(receipt_lines),
                    file_name=f"{booking['pnr_number']}_ticket.txt",
                    mime="text/plain",
                )


# --------------------------------------------------
# MY BOOKINGS
# --------------------------------------------------

with tab_mine:

    st.subheader("My Booking History")

    if not user:
        st.info("Log in under the Account tab to view your bookings.")

    else:
        rows = get_user_bookings(user["user_id"])

        if rows.empty:
            st.info("No bookings found for your account yet.")

        else:
            st.dataframe(
                rows,
                use_container_width=True,
                hide_index=True,
            )


# --------------------------------------------------
# CANCEL TICKET
# --------------------------------------------------

with tab_cancel:

    st.subheader("Cancel Your Booking")

    pnr_input = st.text_input(
        "Enter PNR Number to Cancel",
        placeholder="Enter your RailMate PNR",
    )

    if st.button("Cancel Booking"):

        if not user:
            st.error("Please log in under the Account tab first.")

        elif not pnr_input.strip():
            st.error("Enter a PNR number first.")

        else:
            success, message = cancel_booking(
                pnr_input.strip().upper(),
                user["user_id"],
            )

            if success:
                st.success(message)
            else:
                st.error(message)


# --------------------------------------------------
# LOGIN AND SIGNUP
# --------------------------------------------------

with tab_auth:

    sub_login, sub_signup = st.tabs(
        ["Log In", "Sign Up"]
    )

    with sub_login:

        with st.form("login_form"):

            l_email = st.text_input("Email")
            l_pass = st.text_input(
                "Password",
                type="password",
            )

            if st.form_submit_button(
                "Log In",
                type="primary",
            ):

                ok_auth, msg_auth, user_data = login_user(
                    l_email,
                    l_pass,
                )

                if ok_auth:
                    st.session_state["user"] = user_data
                    st.success(msg_auth)
                    st.rerun()

                else:
                    st.error(msg_auth)

    with sub_signup:

        with st.form("signup_form"):

            s_name = st.text_input("Full Name")
            s_email = st.text_input("Email")
            s_pass = st.text_input(
                "Password (min 6 chars)",
                type="password",
            )

            if st.form_submit_button(
                "Create Account",
                type="primary",
            ):

                ok_auth, msg_auth, user_data = register_user(
                    s_name,
                    s_email,
                    s_pass,
                )

                if ok_auth:
                    st.session_state["user"] = user_data
                    st.success(msg_auth)
                    st.rerun()

                else:
                    st.error(msg_auth)
