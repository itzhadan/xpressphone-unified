"""Deliver completed WhatsApp repair requests to the private Sites CRM."""
import logging
import os
import threading
import time

import requests

ENDPOINT = "https://expresphone-crm.nice-hero-0811.chatgpt.site/api/integrations/whatsapp/repairs"
LOGGER = logging.getLogger(__name__)
_LOCK = threading.Lock()


def init(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS crm_repair_outbox (
            repair_id INTEGER PRIMARY KEY,
            attempts INTEGER NOT NULL DEFAULT 0,
            retry_at INTEGER NOT NULL DEFAULT 0
        )
    """)


def enqueue(conn, repair_id):
    conn.execute("INSERT INTO crm_repair_outbox (repair_id) VALUES (?)", (repair_id,))


def _deliver_pending(db, token, limit):
    conn = db()
    try:
        rows = conn.execute("""
            SELECT r.id, r.customer_name, r.customer_phone, r.device,
                   r.problem, r.address, o.attempts
            FROM crm_repair_outbox o JOIN repair_requests r ON r.id = o.repair_id
            WHERE o.retry_at <= ? ORDER BY o.repair_id LIMIT ?
        """, (int(time.time()), limit)).fetchall()
        for rid, name, phone, device, problem, address, attempts in rows:
            try:
                result = requests.post(
                    ENDPOINT,
                    json={"repair_id": rid, "name": name, "phone": phone,
                          "model": device, "issue": problem, "address": address},
                    headers={"OAI-Sites-Authorization": "Bearer " + token},
                    timeout=(3, 5),
                    allow_redirects=False,
                )
                status = result.status_code
            except requests.RequestException:
                status = 0

            if status in (200, 201):
                conn.execute("DELETE FROM crm_repair_outbox WHERE repair_id = ?", (rid,))
            else:
                delay = min(3600, 30 * 2 ** min(attempts, 7))
                conn.execute("""
                    UPDATE crm_repair_outbox SET attempts = attempts + 1, retry_at = ?
                    WHERE repair_id = ?
                """, (int(time.time()) + delay, rid))
                LOGGER.warning("CRM delivery pending for repair %s (HTTP %s)", rid, status)
            conn.commit()
    finally:
        conn.close()


def flush_pending(db, limit=25):
    """Retry queued repairs, including when there is no new bot traffic."""
    token = os.getenv("CRM_SITES_BEARER", "").strip()
    if not token or not _LOCK.acquire(blocking=False):
        return
    try:
        _deliver_pending(db, token, limit)
    finally:
        _LOCK.release()


def kick(db):
    if not os.getenv("CRM_SITES_BEARER", "").strip():
        return
    try:
        threading.Thread(target=flush_pending, args=(db, 5), daemon=True).start()
    except RuntimeError:
        LOGGER.warning("CRM delivery worker unavailable; repair remains queued")
