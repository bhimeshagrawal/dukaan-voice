class UserError(Exception):
    pass


class SpeechSetupError(UserError):
    """A speech model could not start."""
