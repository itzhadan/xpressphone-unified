# Run on arnonidan (Cozy server): exports ONLY the Xpressphone site data to ~/xp_export.json
import json, sqlite3, os
con = sqlite3.connect(os.path.expanduser("~/mysite/chat_dashboard.db"))
out = {"site_users": [], "conversations": []}
try:
    for r in con.execute("SELECT username,pin_hash,created_at,last_login,blocked FROM site_users"):
        out["site_users"].append(dict(zip(("username", "pin_hash", "created_at", "last_login", "blocked"), r)))
except sqlite3.OperationalError:
    pass
for c in con.execute("SELECT id,username,title,model,created_at,updated_at FROM ai_conversations "
                     "WHERE deleted=0 AND username LIKE 'visitor:%'"):
    msgs = [dict(zip(("role", "content", "has_image", "created_at"), m)) for m in con.execute(
        "SELECT role,content,has_image,created_at FROM ai_messages WHERE conversation_id=? ORDER BY id", (c[0],))]
    if msgs:
        out["conversations"].append(dict(zip(("id", "username", "title", "model", "created_at", "updated_at"), c), messages=msgs))
row = con.execute("SELECT value FROM app_settings WHERE key='xp_site_ai_enabled'").fetchone()
out["ai_enabled"] = row is None or str(row[0]) == "1"
json.dump(out, open(os.path.expanduser("~/xp_export.json"), "w", encoding="utf-8"), ensure_ascii=False)
print("✅ ~/xp_export.json:", len(out["site_users"]), "משתמשים,", len(out["conversations"]), "שיחות")
