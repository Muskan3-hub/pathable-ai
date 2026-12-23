"""Small administration command line tool.

There is no default administrator. A role can only be granted with local
database access:

    python -m app.admin grant-role --email user@example.com --role moderator
"""
from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import func, select

from app.db.session import SessionLocal, engine
from app.models import User
from app.models.enums import UserRole


async def _set_role(email: str, role: str) -> int:
    async with SessionLocal() as session:
        user = (
            await session.execute(
                select(User).where(func.lower(User.email) == email.strip().lower())
            )
        ).scalar_one_or_none()
        if user is None:
            print(f"No user found with email: {email}")
            return 1
        user.role = role
        await session.commit()
        print(f"Role for {user.email} is now {role}.")
        return 0


async def _show_role(email: str) -> int:
    async with SessionLocal() as session:
        user = (
            await session.execute(
                select(User).where(func.lower(User.email) == email.strip().lower())
            )
        ).scalar_one_or_none()
        if user is None:
            print(f"No user found with email: {email}")
            return 1
        print(f"{user.email}: {user.role}")
        return 0


async def _run(args: argparse.Namespace) -> int:
    try:
        if args.command == "grant-role":
            return await _set_role(args.email, args.role)
        if args.command == "show-role":
            return await _show_role(args.email)
        return 1
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PathAble AI administration tool")
    sub = parser.add_subparsers(dest="command", required=True)

    grant = sub.add_parser("grant-role", help="Set a user's role")
    grant.add_argument("--email", required=True)
    grant.add_argument(
        "--role",
        required=True,
        choices=[
            UserRole.USER.value,
            UserRole.MODERATOR.value,
            UserRole.ADMIN.value,
        ],
    )

    show = sub.add_parser("show-role", help="Show a user's role")
    show.add_argument("--email", required=True)

    args = parser.parse_args(argv)
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
