from django.urls import path

from routing import views

urlpatterns = [
    path("api/route/", views.route_api, name="route-api"),
    path("api/route/map/", views.route_map, name="route-map"),
]
