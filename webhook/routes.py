from flask import Blueprint, request, jsonify
from webhook.handler import process_signal

webhook_bp = Blueprint("webhook", __name__)

@webhook_bp.route("/webhook", methods=["POST"])
def webhook():
    payload = request.get_json(silent=True) or {}
    result  = process_signal(payload)
    code    = 200 if result.get("status") == "ok" else 400
    return jsonify(result), code

@webhook_bp.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "version": "V5"}), 200
