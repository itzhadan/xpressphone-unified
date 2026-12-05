"""Add the existing document sender to the live policy-media call, with backup."""
from pathlib import Path
import ast
import datetime
import shutil

OLD='lambda mid: download_ai_image(mid, license_file=True), wa_send_text):'
NEW='lambda mid: download_ai_image(mid, license_file=True), wa_send_text, wa_send_document):'

def install(app):
    source=app.read_text()
    if source.count(NEW)==1 and OLD not in source:
        return False
    if source.count(OLD)!=1 or 'def wa_send_document(' not in source:
        raise ValueError('Unexpected app integration; no file changed')
    updated=source.replace(OLD,NEW)
    ast.parse(updated)
    backup=app.with_name(app.name+'.before-policy-auto-'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    shutil.copy2(app,backup)
    app.write_text(updated)
    return True

if __name__=='__main__':
    print('AUTO_COMPLETE_APP_UPDATED',install(Path(__file__).resolve().parent/'app.py'))
