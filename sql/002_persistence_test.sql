CREATE TABLE IF NOT EXISTS raw.persistence_test (
    id INTEGER PRIMARY KEY,
    message TEXT NOT NULL
);

INSERT INTO raw.persistence_test (id, message)
VALUES (1, 'Hello PostgreSQL')
ON CONFLICT (id) DO NOTHING;
