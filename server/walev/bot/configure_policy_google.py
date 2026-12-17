"""User-run hidden credential update; never prints or accepts secrets as arguments."""
import argparse
import fcntl
import getpass
import json
import os
from pathlib import Path
import tempfile
import time
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parent


def save_secret(path, content):
    """Preserve a private backup and atomically replace only the selected file."""
    backup = ROOT / '.credential_backups'
    backup.mkdir(mode=0o700, exist_ok=True)
    if path.exists():
        copy = backup / (path.name + '.' + str(time.time_ns()))
        fd = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as out:
            out.write(path.read_bytes())
    fd, name = tempfile.mkstemp(prefix='.google-update-', dir=ROOT)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(name, 0o600)
        os.replace(name, path)
    finally:
        if Path(name).exists():
            Path(name).unlink()


def gemini():
    key = getpass.getpass('Paste Gemini API key (hidden), then Enter: ').strip()
    if not key or any(c.isspace() for c in key):
        raise ValueError('Empty key or whitespace')
    request = urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models',
                                     headers={'x-goog-api-key': key})
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError('Google authentication not accepted')
    # All writers must use the existing secrets lock; preserve other settings.
    with (ROOT / '.bot_secrets.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = ROOT / 'bot_secrets.json'
        config = json.loads(path.read_text()) if path.exists() else {}
        if not isinstance(config, dict):
            raise ValueError('Invalid configuration object')
        config['GEMINI_API_KEY'] = key
        save_secret(path, json.dumps(config, ensure_ascii=False, indent=2).encode())
    print('GEMINI_AUTH_VERIFIED_AND_SAVED')


def docai(source):
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    import license_docai
    content = source.read_bytes()
    info = json.loads(content)
    if info.get('type') != 'service_account':
        raise ValueError('Expected a Google service-account JSON file')
    credential = service_account.Credentials.from_service_account_info(
        info, scopes=['https://www.googleapis.com/auth/cloud-platform'])
    credential.refresh(Request())
    url = ('https://' + license_docai.LOCATION + '-documentai.googleapis.com/v1/projects/'
           + license_docai.PROJECT_ID + '/locations/' + license_docai.LOCATION
           + '/processors/' + license_docai.PROCESSOR_ID)
    request = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + credential.token})
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError('Processor access not accepted')
    with (ROOT / '.bot_secrets.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        save_secret(license_docai.KEY_FILE, content)
    print('DOCAI_AUTH_AND_PROCESSOR_ACCESS_VERIFIED_AND_SAVED')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('service', choices=('gemini', 'docai'))
    parser.add_argument('--file', type=Path, help='Google service-account JSON uploaded directly to this server')
    args = parser.parse_args()
    try:
        if args.service == 'gemini':
            gemini()
        elif args.file:
            docai(args.file)
        else:
            parser.error('docai requires --file with a server-local JSON file')
    except urllib.error.HTTPError as exc:
        print('GOOGLE_AUTH_NOT_SAVED HTTP', exc.code)
        raise SystemExit(1)
    except Exception as exc:
        # Provider exception messages may contain credentials. Never print them.
        print('GOOGLE_AUTH_NOT_SAVED', type(exc).__name__)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
