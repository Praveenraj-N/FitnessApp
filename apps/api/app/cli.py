"""Operator commands. Run from apps/api:

    uv run python -m app.cli set-role <email> <user|admin|super_admin>
    uv run python -m app.cli seed            # everything below
    uv run python -m app.cli seed-foods
    uv run python -m app.cli seed-workouts   # exercises, plan templates, achievements
    uv run python -m app.cli purge-scans     # food scan images past retention (run daily)
    uv run python -m app.cli seed-plans      # billing plans from seeds/plans.yaml
    uv run python -m app.cli reconcile-subscriptions  # catch missed payment webhooks (daily)
    uv run python -m app.cli purge-accounts  # delete accounts past the deletion grace period
    uv run python -m app.cli run-job send_reminders  # run any scheduled job now (see app.jobs)

Roles are never granted through the public API; this is the bootstrap path for the first admin.
"""

import argparse
import asyncio
import sys

from app.ai import food_scan_service
from app.core.config import get_settings
from app.database.session import SessionFactory, engine
from app.integrations.email.base import EmailMessage
from app.integrations.email.service import deliver, get_email_sender
from app.integrations.payments.service import get_payment_provider
from app.integrations.storage.service import get_storage
from app.jobs import scheduled  # noqa: F401 - registers the scheduled jobs
from app.jobs.queue import registered
from app.models.enums import UserRole
from app.repositories import users
from app.services import account_service, audit_service, billing_service, meal_plan_service
from app.services.audit_service import RequestContext
from app.services.food_seed import seed_foods
from app.services.workout_seed import seed_workouts


async def set_role(email: str, role: UserRole) -> str:
    async with SessionFactory() as db:
        user = await users.get_by_email(db, email.lower())
        if user is None:
            return f"No account with email {email}. Register it first, then run this again."
        previous = user.role
        user.role = role
        audit_service.record(
            db,
            "admin.role_changed",
            RequestContext(ip=None, user_agent="cli"),
            actor_user_id=None,
            target_type="user",
            target_id=str(user.id),
            metadata={"from": previous.value, "to": role.value, "source": "cli"},
        )
        await db.commit()
        return f"{user.email}: {previous.value} -> {role.value}"


async def seed() -> str:
    async with SessionFactory() as db:
        r = await seed_foods(db)
    return (
        f"Categories: {r.categories}. Foods: {r.foods_created} created, {r.foods_updated} updated. "
        f"Servings created: {r.servings_created}, removed: {r.servings_removed}."
    )


async def seed_training() -> str:
    async with SessionFactory() as db:
        r = await seed_workouts(db)
    return (
        f"Muscle groups: {r.muscle_groups}. Exercises: {r.exercises}. "
        f"Plan templates: {r.templates}. Achievements: {r.achievements}."
    )


async def purge_scans() -> str:
    days = get_settings().scan_retention_days
    async with SessionFactory() as db:
        count = await food_scan_service.purge_old(db, get_storage(), days=days)
    return f"Purged {count} food scans older than {days} days."


async def seed_plans() -> str:
    async with SessionFactory() as db:
        count = await billing_service.seed_plans(db)
        meal_plans = await meal_plan_service.seed_meal_plans(db)
    return f"Billing plans: {count} loaded. Meal plans: {meal_plans} created."


async def reconcile() -> str:
    async with SessionFactory() as db:
        count = await billing_service.reconcile(db, get_payment_provider())
    return f"Reconciled {count} subscriptions with the payment provider."


async def purge_accounts() -> str:
    settings = get_settings()
    emails: list[EmailMessage] = []
    async with SessionFactory() as db:
        count = await account_service.purge_due(
            db, settings, get_payment_provider(), get_storage(), emails
        )
    sender = get_email_sender()
    for message in emails:
        await deliver(sender, message)
    days = settings.account_deletion_grace_days
    return f"Permanently deleted {count} accounts past the {days}-day grace period."


async def run_job(name: str) -> str:
    await registered(name)()
    return f"Ran {name}."


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    role_cmd = commands.add_parser("set-role", help="Change a user's role")
    role_cmd.add_argument("email")
    role_cmd.add_argument("role", choices=[r.value for r in UserRole])
    commands.add_parser("seed-foods", help="Load or refresh the bundled food database")
    commands.add_parser("seed-workouts", help="Load exercises, plan templates and achievements")
    commands.add_parser("seed", help="Load all bundled reference data")
    commands.add_parser("purge-scans", help="Delete food scan images past retention")
    commands.add_parser("seed-plans", help="Load billing plans")
    commands.add_parser("reconcile-subscriptions", help="Sync stuck subscriptions")
    commands.add_parser("purge-accounts", help="Delete accounts past the grace period")
    job_cmd = commands.add_parser("run-job", help="Run a scheduled job now")
    job_cmd.add_argument("name")
    args = parser.parse_args(argv)

    try:
        if args.command == "seed-foods":
            print(await seed())
        elif args.command == "seed-workouts":
            print(await seed_training())
        elif args.command == "seed-plans":
            print(await seed_plans())
        elif args.command == "reconcile-subscriptions":
            print(await reconcile())
        elif args.command == "run-job":
            print(await run_job(args.name))
        elif args.command == "purge-accounts":
            print(await purge_accounts())
        elif args.command == "purge-scans":
            print(await purge_scans())
        elif args.command == "seed":
            print(await seed())
            print(await seed_training())
            print(await seed_plans())
        else:
            print(await set_role(args.email, UserRole(args.role)))
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main(sys.argv[1:])))
