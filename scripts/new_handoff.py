#!/usr/bin/env python3
"""
Скаффолд папки хендоффа: .claude/handoffs/YYYY-MM-DD_<slug>/

Создаёт summary.md и next_steps.md из шаблонов, подставляет дату, slug и снимок
git (ветка + 3 последних коммита + изменённые файлы). Ничего не перезаписывает:
если папка занята, добавляет суффикс -2, -3, ...

Зависимостей нет, только стандартная библиотека Python 3.9+.

⚠️ git вызывается локально. Если агент живёт в песочнице/контейнере, а репозиторий
смонтирован с хоста — запускай скрипт оболочкой хоста: песочница может оставить
.git/index.lock, который потом не снимет. Нет доступа к git → флаг --no-git.

Usage:
  python3 scripts/new_handoff.py "auth-refactor"
  python3 scripts/new_handoff.py "payments-bug" --no-git
  python3 scripts/new_handoff.py "api-v2" --root /path/to/project --out docs/handoffs
"""
import argparse
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

TPL_DIR = Path(__file__).resolve().parent.parent / "templates"


def repo_root(explicit):
    """Корень проекта: --root > git top-level > текущая папка."""
    if explicit:
        return Path(explicit).resolve()
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=10,
        )
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip())
    except Exception:
        pass
    return Path.cwd()


def slugify(raw):
    s = re.sub(r"[^a-z0-9]+", "-", raw.strip().lower()).strip("-")
    return s or "session"


def git(root, args):
    try:
        out = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=15
        )
        return out.stdout.strip() or "n/a"
    except Exception as e:
        return f"n/a ({e.__class__.__name__})"


def git_block(root, enabled):
    if not enabled:
        return "- ветка: n/a (--no-git)\n- последние коммиты: n/a\n- изменённые файлы: n/a"
    branch = git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
    log = git(root, ["log", "--oneline", "-3"]).replace("\n", " · ")
    status = git(root, ["status", "--porcelain"])
    # порядок статуса — 2 символа + пробел, но встречаются варианты: режем безопасно
    changed = (
        " · ".join(l[2:].lstrip().strip('"') for l in status.splitlines()[:15])
        if status != "n/a"
        else "n/a"
    )
    return (
        f"- ветка: `{branch}`\n"
        f"- последние коммиты: {log}\n"
        f"- изменённые файлы на момент хендоффа: {changed or 'чисто'}"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", help="2-4 слова латиницей по теме сессии")
    ap.add_argument("--no-git", action="store_true", help="не вызывать git")
    ap.add_argument("--root", default=None, help="корень проекта")
    ap.add_argument(
        "--out",
        default=os.environ.get("HANDOFF_DIR", ".claude/handoffs"),
        help="папка для хендоффов относительно корня (по умолчанию .claude/handoffs)",
    )
    a = ap.parse_args()

    root = repo_root(a.root)
    slug = slugify(a.slug)
    today = date.today().isoformat()

    base = root / a.out
    target = base / f"{today}_{slug}"
    n = 2
    while target.exists():
        target = base / f"{today}_{slug}-{n}"
        n += 1
    target.mkdir(parents=True)

    subs = {
        "{{DATE}}": today,
        "{{SLUG}}": slug,
        "{{GIT}}": git_block(root, not a.no_git),
    }
    for name in ("summary.md", "next_steps.md"):
        tpl = TPL_DIR / name
        if not tpl.exists():
            print(f"[error] нет шаблона {tpl}", file=sys.stderr)
            return 1
        text = tpl.read_text(encoding="utf-8")
        for k, v in subs.items():
            text = text.replace(k, v)
        (target / name).write_text(text, encoding="utf-8")

    try:
        rel = target.relative_to(root)
    except ValueError:
        rel = target
    print(f"created: {rel}")
    print(f"  summary:    {rel}/summary.md")
    print(f"  next_steps: {rel}/next_steps.md   (удали, если продолжения нет)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
