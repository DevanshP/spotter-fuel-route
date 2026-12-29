import json
import math
from urllib.parse import urlencode

from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .errors import RouteError
from .service import build_plan


def _inputs(request) -> tuple[str, str, float]:
    if request.method == "POST":
        try:
            data = json.loads(request.body or b"{}")
        except ValueError as exc:
            raise RouteError("Body must be valid JSON.") from exc
        if not isinstance(data, dict):
            raise RouteError("Body must be a JSON object.")
    else:
        data = request.GET
    start, finish = (str(data.get(k) or "").strip() for k in ("start", "finish"))
    if not start or not finish:
        raise RouteError("Both 'start' and 'finish' are required.")
    if len(start) > 200 or len(finish) > 200:
        raise RouteError("Locations must be at most 200 characters.")
    try:
        penalty = float(data.get("stop_penalty", 2.0))
    except (TypeError, ValueError) as exc:
        raise RouteError("'stop_penalty' must be a number.") from exc
    if not (math.isfinite(penalty) and 0 <= penalty <= 100):
        raise RouteError("'stop_penalty' must be between 0 and 100.")
    return start, finish, penalty


@require_http_methods(["GET", "POST"])   # no cookies or auth, so no CSRF surface
def route_api(request):
    try:
        start, finish, penalty = _inputs(request)
        plan = build_plan(start, finish, penalty)
    except RouteError as e:
        return JsonResponse({"error": e.message}, status=e.status)
    query = urlencode({"start": start, "finish": finish, "stop_penalty": penalty})
    plan["map_url"] = request.build_absolute_uri(f"{reverse('route-map')}?{query}")
    return JsonResponse(plan)


@require_http_methods(["GET"])
def route_map(request):
    try:
        plan = build_plan(*_inputs(request))
    except RouteError as e:
        return render(request, "routing/map.html", {"error": e.message}, status=e.status)
    return render(request, "routing/map.html", {"plan": plan})
