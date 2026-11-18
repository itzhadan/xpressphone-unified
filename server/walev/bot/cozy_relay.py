# -*- coding: utf-8 -*-
# Cozycrafts AI relay: the free account arnonidan cannot reach ai.expresphone.com, so it asks here.
import os
import requests
from flask import Blueprint, Response, request

relay_bp = Blueprint("cozy_relay", __name__)
AI_URL = os.environ.get("COZY_RELAY_TARGET", "https://ai.expresphone.com/api/ai")


@relay_bp.route("/cozy-ai-relay", methods=["POST"])
def cozy_ai_relay():
    key = os.environ.get("COZY_RELAY_KEY", "").strip()
    if not key or request.headers.get("X-Relay-Key", "") != key:
        return Response("forbidden", status=403)
    try:
        r = requests.post(AI_URL, json=request.get_json(silent=True) or {},
                          headers={"Content-Type": "application/json"}, timeout=90)
        return Response(r.content, status=r.status_code,
                        content_type=r.headers.get("Content-Type", "text/plain; charset=utf-8"))
    except Exception as e:
        return Response(("relay error: %s" % e)[:300], status=502)
