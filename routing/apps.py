from django.apps import AppConfig


class RoutingConfig(AppConfig):
    name = "routing"

    def ready(self):
        from . import geo

        geo.places()      # load the data files at startup, not on the first request
        geo.stations()
