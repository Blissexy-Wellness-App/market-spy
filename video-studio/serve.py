"""Container entry point: prepare persistent storage, drop privileges, run Gunicorn."""
import os
from pathlib import Path

database = Path(os.environ.get('VIDEO_STUDIO_DB', '/var/lib/studio/studio.sqlite3'))
database.parent.mkdir(parents=True, exist_ok=True)
os.umask(0o077)
if os.getuid() == 0:
    os.chown(database.parent, 10001, 10001)
    # Existing database is allowed, but do not recursively modify unrelated files.
    for path in (database, Path(str(database)+'-wal'), Path(str(database)+'-shm'), Path(str(database)+'-journal')):
        if path.exists():
            os.chown(path, 10001, 10001)
    os.setgroups([])
    os.setgid(10001)
    os.setuid(10001)
port = int(os.environ.get('PORT', '8000'))
os.execvp('gunicorn', ['gunicorn', '--no-control-socket', '--bind', f'0.0.0.0:{port}', '--workers', '1',
                     '--threads', '4', '--timeout', '45', '--access-logfile', '-',
                     '--error-logfile', '-', 'app:create_app()'])
