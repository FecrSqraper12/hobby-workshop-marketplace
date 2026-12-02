# Sample data

One module per table (`admin.py`, `workshop_session.py`, ...), each defining
`seed(conn, fake, rng, scale)`. See `common.py` for the contract and helpers.

Rules (from Section 7 of the Milestone 2 report):

- English data only (`Faker("en_US")`), fixed random seed, so every run produces the same data.
- Read parent rows from the database instead of assuming IDs.
- Respect every constraint: foreign keys, CHECK rules, capacities, at most one active ban, etc.
- Row counts are multiplied by `scale` (except Admin and Category).

All seeded accounts use the password in `common.DEMO_PASSWORD`.
