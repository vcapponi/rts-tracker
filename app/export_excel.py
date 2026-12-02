import io

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlmodel import Session, select

from app.models import Assignment


def build_export(session: Session) -> io.BytesIO:
    assignments = session.exec(select(Assignment).order_by(Assignment.person, Assignment.id)).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Tracker"

    headers = ["Person", "Account", "Product", "Status", "Start Date", "End Date", "Notes", "Effort"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for a in assignments:
        status_str = a.status.value if hasattr(a.status, "value") else str(a.status)
        ws.append([
            a.person, a.account, a.product, status_str,
            a.start_date, a.end_date, a.notes, a.effort,
        ])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
