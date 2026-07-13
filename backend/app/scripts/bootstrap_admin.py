"""Interactive, one-time administrator bootstrap command."""

import argparse
import asyncio
import getpass

from app.db.session import async_session_maker
from app.services.admin_bootstrap import bootstrap_admin


async def run(email: str, display_name: str) -> None:
    password = getpass.getpass("Temporary bootstrap password (16+ characters): ")
    confirmation = getpass.getpass("Confirm temporary bootstrap password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match")
    async with async_session_maker() as db:
        user = await bootstrap_admin(db, email=email, password=password, display_name=display_name)
    print(f"Bootstrapped {user.email}; first login must change the temporary password.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create DocuVault's first administrator exactly once")
    parser.add_argument("--email", required=True)
    parser.add_argument("--display-name", required=True)
    args = parser.parse_args()
    asyncio.run(run(args.email, args.display_name))


if __name__ == "__main__":
    main()
