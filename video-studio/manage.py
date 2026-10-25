"""Owner setup and consistent SQLite backups; run in the deployment environment."""
import argparse
import getpass
import sqlite3
from pathlib import Path

import app
import auth


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['create-admin', 'backup'])
    parser.add_argument('--output', help='New backup path; refuses to overwrite existing files')
    args = parser.parse_args()
    app.initialize()
    if args.command == 'create-admin':
        username = input('管理员用户名: ').strip()
        password = getpass.getpass('密码（至少 12 位，不回显）: ')
        if password != getpass.getpass('再次输入密码: '):
            parser.error('两次密码不一致')
        try:
            with app.connect() as con:
                auth.set_owner(con, username, password)
        except ValueError as error:
            parser.error(str(error))
        print('管理员已保存（仅存密码哈希）；所有旧登录已失效。')
    else:
        if not args.output:
            parser.error('backup 需要 --output 指定新文件')
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation protects existing backups. SQLite backup works while app is running.
        with path.open('xb'):
            pass
        path.chmod(0o600)
        with app.connect() as source, sqlite3.connect(path) as destination:
            source.backup(destination)
        print('备份完成。备份包含账户哈希、登录会话及创作内容，请安全保存。')


if __name__ == '__main__':
    main()
