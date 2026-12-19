USE railmate_db;

CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('user', 'admin') NOT NULL DEFAULT 'user',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS stations (
    station_id INT AUTO_INCREMENT PRIMARY KEY,
    station_code VARCHAR(10) NOT NULL UNIQUE,
    station_name VARCHAR(120) NOT NULL,
    city VARCHAR(80) NOT NULL
);

CREATE TABLE IF NOT EXISTS trains (
    train_id INT AUTO_INCREMENT PRIMARY KEY,
    train_number VARCHAR(15) NOT NULL UNIQUE,
    train_name VARCHAR(120) NOT NULL,
    total_seats INT NOT NULL CHECK (total_seats > 0),
    base_fare DECIMAL(8, 2) NOT NULL CHECK (base_fare >= 0)
);

CREATE TABLE IF NOT EXISTS train_stops (
    stop_id INT AUTO_INCREMENT PRIMARY KEY,
    train_id INT NOT NULL,
    station_id INT NOT NULL,
    stop_sequence INT NOT NULL CHECK (stop_sequence > 0),
    arrival_time TIME NULL,
    departure_time TIME NULL,
    distance_km INT NOT NULL DEFAULT 0 CHECK (distance_km >= 0),
    UNIQUE KEY uq_train_stop_seq (train_id, stop_sequence),
    UNIQUE KEY uq_train_station (train_id, station_id),
    CONSTRAINT fk_stops_train FOREIGN KEY (train_id) REFERENCES trains(train_id) ON DELETE CASCADE,
    CONSTRAINT fk_stops_station FOREIGN KEY (station_id) REFERENCES stations(station_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS train_inventory (
    inventory_id INT AUTO_INCREMENT PRIMARY KEY,
    train_id INT NOT NULL,
    journey_date DATE NOT NULL,
    available_seats INT NOT NULL CHECK (available_seats >= 0),
    UNIQUE KEY uq_train_date (train_id, journey_date),
    CONSTRAINT fk_inventory_train FOREIGN KEY (train_id) REFERENCES trains(train_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id INT AUTO_INCREMENT PRIMARY KEY,
    pnr_number VARCHAR(12) NOT NULL UNIQUE,
    user_id INT NOT NULL,
    train_id INT NOT NULL,
    source_station_id INT NOT NULL,
    destination_station_id INT NOT NULL,
    journey_date DATE NOT NULL,
    total_fare DECIMAL(10, 2) NOT NULL CHECK (total_fare >= 0),
    status ENUM('CONFIRMED', 'CANCELLED') NOT NULL DEFAULT 'CONFIRMED',
    booked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_bookings_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_train FOREIGN KEY (train_id) REFERENCES trains(train_id) ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_source FOREIGN KEY (source_station_id) REFERENCES stations(station_id) ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_dest FOREIGN KEY (destination_station_id) REFERENCES stations(station_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS passengers (
    passenger_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    age INT NOT NULL CHECK (age BETWEEN 1 AND 120),
    gender ENUM('Male', 'Female', 'Other') NOT NULL,
    berth_preference ENUM('Lower', 'Middle', 'Upper', 'Side Lower', 'Side Upper', 'No Preference') DEFAULT 'No Preference'
);

CREATE TABLE IF NOT EXISTS booking_passengers (
    booking_id INT NOT NULL,
    passenger_id INT NOT NULL,
    seat_number VARCHAR(10) NOT NULL,
    PRIMARY KEY (booking_id, passenger_id),
    CONSTRAINT fk_bp_booking FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE,
    CONSTRAINT fk_bp_passenger FOREIGN KEY (passenger_id) REFERENCES passengers(passenger_id) ON DELETE CASCADE
);