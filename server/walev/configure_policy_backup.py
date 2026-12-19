"""Run in the server console; the human enters the key into a hidden prompt."""
import fcntl
import getpass
import json
import os
from pathlib import Path
import tempfile


def main():
    base = Path(__file__).resolve().parent
    import argparse
    parser = argparse.ArgumentParser(description='Enable one opted-in license backup provider')
    parser.add_argument('provider', choices=('groq', 'ocrspace'))
    args = parser.parse_args()
    print('This sends license images, names, IDs and addresses to ' + args.provider + '.')
    if input('Enable for authorized bot users? Type YES: ').strip() != 'YES':
        raise SystemExit('No settings changed')
    key = getpass.getpass('Provider API key (hidden; do not paste into chat): ').strip()
    if len(key) < 10 or any(c.isspace() for c in key):
        raise SystemExit('Invalid key format; no settings changed')
    path = base / 'bot_secrets.json'
    with open(base / '.bot_secrets.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        config = json.loads(path.read_text()) if path.is_file() else {}
        if not isinstance(config, dict):
            raise SystemExit('Unexpected settings format; no settings changed')
        prefix = 'GROQ' if args.provider == 'groq' else 'OCRSPACE'
        config[prefix + '_API_KEY'] = key
        config['POLICY_' + prefix + '_ENABLED'] = True
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', prefix='.backup_settings_',
                                             dir=base, delete=False) as output:
                temporary = Path(output.name)
                os.chmod(temporary, 0o600)
                json.dump(config, output)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(path)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()
    print('SAVED. Key hidden. Selected license backup enabled. Reload the web app.')


if __name__ == '__main__':
    main()
