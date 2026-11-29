"""Builds sample bank statements (every supported format, several bank layouts) into tests/bank_samples/."""
import csv
import io
import os
from datetime import date

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(__file__), "bank_samples")
OPEN = 100000.0
TX = [(date(2026, 11, 1), "NEFT CR-HDFC0001234-ACME TRADERS-INV PAY", "N305261234567", 0, 11800),
      (date(2026, 11, 3), "SMS CHARGES QTR", "", 17.70, 0),
      (date(2026, 11, 5), "UPI/412345678901/RAVI KUMAR/ybl/Payment", "412345678901", 2500, 0),
      (date(2026, 11, 7), "ATM WDL 0123 MG ROAD", "", 5000, 0),
      (date(2026, 11, 10), "INT.PD:SB 01-07-26 TO 30-09-26", "", 0, 342),
      (date(2026, 11, 12), "SALARY NOV STAFF", "", 25000, 0)]
FONT = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"


def rows():
    bal, out = OPEN, []
    for d, desc, ref, dr, cr in TX:
        bal = round(bal - dr + cr, 2)
        out.append((d, desc, ref, dr, cr, bal))
    return out


def inr(x):
    return f"{x:,.2f}" if x else ""


def sbi_csv():
    b = io.StringIO()
    w = csv.writer(b)
    w.writerows([["Account Name : TEST CLIENT TRADERS"], ["Account Number : 00000012345678"], ["IFSC Code : SBIN0001234"], [f"Opening Balance : {OPEN:,.2f}"], []])
    w.writerow(["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"])
    for d, desc, ref, dr, cr, bal in rows():
        w.writerow([d.strftime("%d %b %Y"), d.strftime("%d %b %Y"), desc, ref, inr(dr), inr(cr), inr(bal)])
    return b.getvalue().encode()


def kotak_csv_newest_first():
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(["Transaction Date", "Description", "Chq / Ref No.", "Withdrawal (Dr)", "Deposit (Cr)", "Balance"])
    for d, desc, ref, dr, cr, bal in reversed(rows()):
        w.writerow([d.strftime("%d-%m-%Y"), desc, ref, inr(dr), inr(cr), f"{bal:,.2f} Cr"])
    return b.getvalue().encode()


def other_csv_amount_drcr():
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(["Date", "Particulars", "Amount", "Dr/Cr", "Balance"])
    for d, desc, ref, dr, cr, bal in rows():
        w.writerow([d.isoformat(), desc, dr or cr, "DR" if dr else "CR", bal])
    return b.getvalue().encode()


def hdfc_xlsx():
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["HDFC BANK Ltd."]), ws.append(["Account No : 50100012345678"]), ws.append([])
    ws.append(["Date", "Narration", "Chq./Ref.No.", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"])
    for d, desc, ref, dr, cr, bal in rows():
        ws.append([d.strftime("%d/%m/%y"), desc, ref, d.strftime("%d/%m/%y"), dr or None, cr or None, bal])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def icici_pdf_table():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    b = io.BytesIO()
    data = [["Transaction Date", "Transaction Remarks", "Withdrawal Amount (INR )", "Deposit Amount (INR )", "Balance (INR )"]]
    data += [[d.strftime("%d/%m/%Y"), desc, inr(dr), inr(cr), inr(bal)] for d, desc, ref, dr, cr, bal in rows()]
    t = Table(data)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
    SimpleDocTemplate(b, pagesize=landscape(A4)).build([Paragraph("ICICI Bank - Account No 000401234567", getSampleStyleSheet()["Normal"]), t])
    return b.getvalue()


def text_lines():
    return [f"{d.strftime('%d-%m-%Y')}  {desc[:38]:<38}  {inr(dr) or '':>10}  {inr(cr) or '':>10}  {inr(bal):>12}" for d, desc, ref, dr, cr, bal in rows()]


def axis_pdf_text():
    from reportlab.pdfgen import canvas
    b = io.BytesIO()
    c = canvas.Canvas(b)
    c.setFont("Courier", 8)
    y = 800
    for ln in ["AXIS BANK STATEMENT  A/c No: 912010012345678", f"OPENING BALANCE : {OPEN:,.2f}", "Tran Date  Particulars  Debit  Credit  Balance"] + text_lines():
        c.drawString(30, y, ln)
        y -= 14
    c.save()
    return b.getvalue()


def scan_image():
    f = ImageFont.truetype(FONT, 26)
    im = Image.new("RGB", (1700, 140 + 52 * (len(TX) + 2)), "white")
    d = ImageDraw.Draw(im)
    d.text((30, 20), "PUNJAB NATIONAL BANK  Account No 1234000100056789", fill="black", font=f)
    d.text((30, 70), f"Opening Balance : {OPEN:,.2f}", fill="black", font=f)
    for i, ln in enumerate(text_lines()):
        d.text((30, 130 + i * 52), ln, fill="black", font=f)
    return im


def png():
    b = io.BytesIO()
    scan_image().save(b, "PNG")
    return b.getvalue()


def scanned_pdf():
    b = io.BytesIO()
    scan_image().save(b, "PDF", resolution=150)
    return b.getvalue()


FILES = {"sbi_statement.csv": ("sbi", sbi_csv), "kotak_newest_first.csv": ("kotak", kotak_csv_newest_first), "other_bank_amount_drcr.csv": ("other", other_csv_amount_drcr),
         "hdfc_statement.xlsx": ("hdfc", hdfc_xlsx), "icici_statement.pdf": ("icici", icici_pdf_table), "axis_text.pdf": ("axis", axis_pdf_text),
         "pnb_scan.pdf": ("pnb", scanned_pdf), "pnb_photo.png": ("pnb", png)}


def build():
    os.makedirs(OUT, exist_ok=True)
    for name, (_, fn) in FILES.items():
        with open(os.path.join(OUT, name), "wb") as fh:
            fh.write(fn())
    return OUT


if __name__ == "__main__":
    print(build())
