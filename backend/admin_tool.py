"""Private admin tool for approving doctors. Not part of the website.

Run from the backend folder, on a computer that has backend/.env:

    python admin_tool.py pending              doctors waiting for approval
    python admin_tool.py list                 every doctor and their status
    python admin_tool.py show  <email>        full credentials of one doctor
    python admin_tool.py approve <email>      approve (the doctor is emailed)
    python admin_tool.py reject  <email>      reject  (the doctor is emailed)

Access is whoever can run this on a machine holding the database settings.
"""

import asyncio
import sys

import database as db
from services import admin_review


def _line(d: dict) -> str:
    return (
        f"{d.get('verification_status', 'pending'):9} {d.get('email', ''):32} "
        f"{d.get('full_name', ''):24} Reg {d.get('registration_number') or '-'} "
        f"({d.get('state_medical_council') or '-'})"
    )


async def _run(cmd: str, arg: str | None) -> int:
    if cmd in ("pending", "list"):
        q = {"profile_complete": True}
        if cmd == "pending":
            q["verification_status"] = {"$in": ["pending", None]}
        docs = await db.doctors().find(q).to_list(1000)
        if not docs:
            print("Nothing to show.")
        for d in docs:
            print(_line(d))
        return 0
    if cmd == "show" and arg:
        d = await db.doctors().find_one({"email": arg.strip().lower()})
        if d is None:
            print("No doctor with that email.")
            return 1
        for k in ("full_name", "email", "email_verified", "verification_status", "qualification",
                  "specialization", "registration_number", "state_medical_council",
                  "year_of_registration", "clinic_name", "clinic_address"):
            print(f"{k:22} {d.get(k)}")
        return 0
    if cmd in ("approve", "reject") and arg:
        d = await admin_review.set_decision(arg, cmd == "approve")
        if d is None:
            print("No doctor with that email.")
            return 1
        print(f"{cmd.title()}d: {d['email']} (doctor has been emailed)")
        return 0
    print(__doc__)
    return 2


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    code = asyncio.run(_run(cmd, arg))
    sys.exit(code)


if __name__ == "__main__":
    main()
