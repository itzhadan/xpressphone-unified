"""Run in the server console; the human enters the key into a hidden prompt."""
import fcntl
import getpass
import json
import os
from pathlib import Path
import tempfile


def main():
    base = Path(__file__).resolve().parent
    key = getpass.getpass('OpenAI API key (hidden; do not paste into chat): ').strip()
    if not key.startswith('sk-') or len(key) < 20:
        raise SystemExit('Invalid key format; no settings changed')
    path = base / 'bot_secrets.json'
    with open(base / '.bot_secrets.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        config = json.loads(path.read_text()) if path.is_file() else {}
        if not isinstance(config, dict):
            raise SystemExit('Unexpected settings format; no settings changed')
        config.update(OPENAI_API_KEY=key, POLICY_VISION_ENABLED=True,
                      POLICY_VISION_MODEL='gpt-4.1')
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', prefix='.vision_settings_',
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
    print('SAVED. Key hidden. OpenAI license fallback enabled. Reload the web app.')


if __name__ == '__main__':
    main()
