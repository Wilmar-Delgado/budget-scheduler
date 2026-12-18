from rest_framework.authentication import SessionAuthentication


class CsrfSessionAuthentication(SessionAuthentication):
    """Session auth that returns 401 for anonymous API clients."""

    def authenticate_header(self, request):
        return "Session"
