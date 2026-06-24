import io

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlmodel import Session, select

from app.models import Assignment
from app.rules import role


def build_export(session: Session) -> io.BytesIO:
    assignments = session.exec(select(Assignment).order_by(Assignment.person, Assignment.id)).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Tracker"

    headers = ["Person", "Account", "SKU", "Role", "Status", "Start Date", "End Date", "Notes", "SFDC Link", "Effort"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for a in assignments:
        ws.append([
            a.person, a.account, a.sku, role(a.sku), a.status,
            a.start_date, a.end_date, a.notes, a.sfdc_link, a.effort,
        ])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
