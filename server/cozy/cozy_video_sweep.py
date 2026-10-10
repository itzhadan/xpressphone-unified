# Cozy (arnonidan): videos are deleted from the server 5 minutes after they arrive.
# Checked at most once a minute, on any request to the server (runs in the background).
import shutil, sys, time
APP = sys.argv[1] if len(sys.argv) > 1 else "/home/arnonidan/mysite/flask_app.py"
s = open(APP, encoding="utf-8").read()
if "_video_sweep" in s:
    print("כבר מותקן"); sys.exit(0)
code = '''# ===== Videos are kept at most 5 minutes =====
_VIDEO_SWEEP = {"at": 0.0}
_VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".3gp", ".webm", ".mkv", ".avi")


def _video_sweep_run():
    import glob
    now = time.time()
    removed = 0
    for f in glob.glob("/home/arnonidan/static/*"):
        try:
            if f.lower().endswith(_VIDEO_EXTS) and os.path.isfile(f) and now - os.path.getmtime(f) > 300:
                os.remove(f)
                removed += 1
        except OSError:
            pass
    for d in glob.glob(os.path.join(tempfile.gettempdir(), "aivideo-*")) + glob.glob(os.path.join(tempfile.gettempdir(), "transcribe-*")):
        try:
            if now - os.path.getmtime(d) > 300:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass
    if removed:
        print("VIDEO SWEEP: removed", removed, "videos older than 5 minutes")


@app.before_request
def _video_sweep():
    if time.time() - _VIDEO_SWEEP["at"] < 60:
        return
    _VIDEO_SWEEP["at"] = time.time()
    try:
        threading.Thread(target=_video_sweep_run, daemon=True).start()
    except Exception as e:
        print("VIDEO SWEEP ERROR:", e)


'''
anchor = "# PythonAnywhere\napplication = app"
if s.count(anchor) != 1:
    print("❌ לא נמצא - לא שיניתי כלום"); sys.exit(1)
shutil.copy(APP, APP + ".bak_sweep_" + time.strftime("%Y%m%d%H%M"))
open(APP, "w", encoding="utf-8").write(s.replace(anchor, code + anchor, 1))
print("✅ עודכן")
