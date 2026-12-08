"""Cloudflare sandbox entry point (P01 feasibility). Read-only, synthetic data only.

GET /health
GET /answer?faq_ids=DEMO-001
"""

from urllib.parse import parse_qs, urlsplit

from workers import Response, WorkerEntrypoint

from p6ri.composition import build_gateway

MAX_QUERY = 200


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        url = urlsplit(request.url)
        if request.method != "GET" or len(url.query) > MAX_QUERY:
            return Response.json({"error": "not_allowed"}, status=405)
        if url.path == "/health":
            return Response.json({"status": "ok", "data": "synthetic"})
        if url.path == "/answer":
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            return Response.json(build_gateway().execute("answer.get", query))
        return Response.json({"error": "not_found"}, status=404)
