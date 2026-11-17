"""Scheduled worker: processes the fields and seasons in the database and writes the results to the engine schema.

    py -m agro_engine worker                 all active fields
    py -m agro_engine worker --field 12      a single field

The worker does not know agro-web; it only reads the app schema, writes to the engine schema and puts the images
in the image store. Every run is idempotent: reprocessing the same day updates the rows.
"""
