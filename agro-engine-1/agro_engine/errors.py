class AgroError(Exception):
    """An expected error to be shown to the user (no data, bad geometry, ...).
    The command line catches it and prints the message; the service layer returns it as 4xx."""
