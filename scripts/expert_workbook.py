"""A workbook for an expert (a person or an assistant) to fill in: questions without answers, and what to check.

  expert_workbook.py [OUT.xlsx]      (reads the library only; opens in Google Sheets or Excel)

Written with the standard library only. What comes back is a draft: a person must still verify it before the bot
may use it.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from audience_sheet import PAIRS, entry  # noqa: E402
from audit_questions import audit, load  # noqa: E402

DATABASE = ROOT / "data" / "knowledge" / "knowledge.db"
NOT_FOR_RETIREES = "คำถามอื่นจากกรมบัญชีกลาง (e-GP และทั่วไป)"
WHO = ("สมาชิก กบข.", "ไม่เป็นสมาชิก กบข.", "ทั้งสองกลุ่ม", "ไม่แน่ใจ")
FOUND = ("ตอบได้ มีหลักฐาน", "หาเอกสารทางการไม่พบ", "ไม่เกี่ยวกับผู้เกษียณ")
RIGHT = ("ถูกต้อง", "ต้องแก้", "ไม่แน่ใจ")

# style numbers in styles.xml below
PLAIN, HEAD, FILL_HEAD, FILL, TITLE = 1, 2, 3, 4, 5


def column(number: int) -> str:
    name = ""
    while number:
        number, rest = divmod(number - 1, 26)
        name = chr(65 + rest) + name
    return name


def cell(row: int, col: int, value: object, style: int) -> str:
    ref = f"{column(col)}{row}"
    if isinstance(value, int):
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    text = re.sub(r"[^\t\n\r -퟿-�]", "", str(value))[:32000]
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>'


def table(columns: list[tuple[str, int, tuple | None, bool]], rows: list[list]) -> str:
    """columns: (header, width, dropdown values or None, to be filled in)."""
    widths = "".join(f'<col min="{i}" max="{i}" width="{c[1]}" customWidth="1"/>' for i, c in enumerate(columns, 1))
    out = ['<row r="1">' + "".join(cell(1, i, c[0], FILL_HEAD if c[3] else HEAD) for i, c in enumerate(columns, 1))
           + "</row>"]
    for r, values in enumerate(rows, 2):
        padded = [*values, *[""] * (len(columns) - len(values))]
        out.append(f'<row r="{r}">' + "".join(
            cell(r, i, v, FILL if columns[i - 1][3] else PLAIN) for i, v in enumerate(padded, 1)) + "</row>")
    last = len(rows) + 1
    checks = [f'<dataValidation type="list" allowBlank="1" sqref="{column(i)}2:{column(i)}{last}">'
              f'<formula1>"{escape(",".join(c[2]))}"</formula1></dataValidation>'
              for i, c in enumerate(columns, 1) if c[2]]
    validation = f'<dataValidations count="{len(checks)}">{"".join(checks)}</dataValidations>' if checks else ""
    return ('<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{widths}</cols><sheetData>{"".join(out)}</sheetData>'
            f'<autoFilter ref="A1:{column(len(columns))}{last}"/>{validation}</worksheet>')


def text_page(lines: list[tuple[str, int]]) -> str:
    rows = "".join(f'<row r="{i}">{cell(i, 1, text, style)}</row>' for i, (text, style) in enumerate(lines, 1))
    return ('<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<cols><col min="1" max="1" width="120" customWidth="1"/></cols><sheetData>{rows}</sheetData></worksheet>')


STYLES = ('<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
          '<fonts count="4"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Arial"/></font>'
          '<font><b/><sz val="11"/><name val="Arial"/></font><font><b/><sz val="15"/><name val="Arial"/></font></fonts>'
          '<fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FF1F3864"/></patternFill></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FFFFD966"/></patternFill></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FFFFF9E0"/></patternFill></fill></fills>'
          '<borders count="2"><border/><border><left style="thin"><color rgb="FFD0D0D0"/></left><right style="thin"><color rgb="FFD0D0D0"/></right>'
          '<top style="thin"><color rgb="FFD0D0D0"/></top><bottom style="thin"><color rgb="FFD0D0D0"/></bottom></border></borders>'
          '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="6"><xf/>'
          '<xf borderId="1" applyAlignment="1" applyBorder="1"><alignment wrapText="1" vertical="top"/></xf>'
          '<xf fontId="1" fillId="2" borderId="1" applyFont="1" applyFill="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>'
          '<xf fontId="2" fillId="3" borderId="1" applyFont="1" applyFill="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>'
          '<xf fillId="4" borderId="1" applyFill="1" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf>'
          '<xf fontId="3" applyFont="1" applyAlignment="1"><alignment wrapText="1"/></xf></cellXfs></styleSheet>')


def write(path: Path, sheets: list[tuple[str, str]]) -> None:
    ns = "http://schemas.openxmlformats.org"
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{ns}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{kind}.sheet.main+xml"/>'
        f'<Override PartName="/xl/styles.xml" ContentType="{kind}.styles+xml"/>'
        + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{kind}.worksheet+xml"/>' for i in range(1, len(sheets) + 1))
        + "</Types>",
        "_rels/.rels": f'<Relationships xmlns="{ns}/package/2006/relationships"><Relationship Id="rId1" Type="{ns}/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{ns}/spreadsheetml/2006/main" xmlns:r="{ns}/officeDocument/2006/relationships"><sheets>'
        + "".join(f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>' for i, (name, _) in enumerate(sheets, 1))
        + "</sheets></workbook>",
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{ns}/package/2006/relationships">'
        + "".join(f'<Relationship Id="rId{i}" Type="{ns}/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
        + f'<Relationship Id="rId{len(sheets) + 1}" Type="{ns}/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": STYLES,
        **{f"xl/worksheets/sheet{i}.xml": body for i, (_, body) in enumerate(sheets, 1)},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
        for name, body in parts.items():
            out.writestr(name, body)


INSTRUCTIONS = [
    ("คำสั่งสำหรับผู้ตอบ (ผู้เชี่ยวชาญ หรือ AI ผู้เชี่ยวชาญ)", TITLE),
    ("งาน: หาคำตอบเรื่องสิทธิและสวัสดิการของข้าราชการตำรวจที่ใกล้เกษียณและเกษียณแล้ว สังกัดตำรวจภูธรภาค 6 คำตอบจะนำไปใช้ในบอท LINE หลังเจ้าหน้าที่ตรวจรับรองแล้ว", PLAIN),
    ("กรอกเฉพาะช่องสีเหลือง ห้ามแก้รหัส ห้ามลบหรือสลับแถว ห้ามเพิ่มหรือย้ายคอลัมน์", PLAIN),
    ("กฎ 1. ตอบจากเอกสารทางการเท่านั้น: ราชกิจจานุเบกษา สำนักงานคณะกรรมการกฤษฎีกา กรมบัญชีกลาง กบข. สำนักงานตำรวจแห่งชาติ กรมสรรพากร เว็บสรุป ข่าว และกระทู้ใช้เป็นหลักฐานไม่ได้", PLAIN),
    ("กฎ 2. ทุกคำตอบต้องมีข้อความจากเอกสารที่คัดมาตรงตัวอักษร ชื่อเอกสาร มาตราหรือข้อ และลิงก์ที่เปิดอ่านได้จริง", PLAIN),
    ("กฎ 3. หาไม่พบ ให้เลือกสถานะ \"หาเอกสารทางการไม่พบ\" และเขียนในหมายเหตุว่าต้องใช้เอกสารอะไร ห้ามเดา ห้ามตอบจากความจำ", PLAIN),
    ("กฎ 4. ระบุเสมอว่าใช้กับสมาชิก กบข. ผู้ไม่เป็นสมาชิก หรือทั้งสองกลุ่ม ถ้าต่างกัน ให้เขียนแยกในช่องเงื่อนไข", PLAIN),
    ("กฎ 5. คำตอบสั้น 2-4 บรรทัด ภาษาที่ตำรวจใกล้เกษียณอ่านเข้าใจ ไม่แนะนำว่าควรเลือกบำเหน็จหรือบำนาญ ไม่คำนวณเงินให้รายบุคคล", PLAIN),
    ("กฎ 6. ถ้ากฎหมายหรือระเบียบมีการแก้ไข ให้ใช้ฉบับที่ใช้บังคับอยู่ และเขียนวันที่มีผลในหมายเหตุ", PLAIN),
    ("", PLAIN),
    ("แท็บในไฟล์นี้ เรียงตามความสำคัญ", TITLE),
    ("1 ตารางสิทธิ: ข้อความในหน้า \"สิทธิของฉัน\" ที่ผู้ใช้จะเห็น ตรวจว่าถูกต้องไหม (สำคัญที่สุด)", PLAIN),
    ("2 ใช้กับใคร: คำตอบที่มีอยู่แล้ว แต่ไม่บอกว่าใช้กับสมาชิก กบข. หรือไม่", PLAIN),
    ("3 คำตอบน่าสงสัย: สองคำถามที่ได้คำตอบเดียวกัน ตรวจว่าตอบตรงคำถามไหม", PLAIN),
    ("4 ยังไม่มีคำตอบ: คำถามที่ต้องหาคำตอบใหม่ ทำจากบนลงล่าง (เรียงตามความสำคัญแล้ว)", PLAIN),
    ("5 เอกสารที่ขาด: เอกสารที่ระบบยังไม่มี ช่วยหาลิงก์ฉบับทางการ", PLAIN),
]

DOCUMENTS = [
    ("หนังสือเวียนอัตราค่าการศึกษาบุตร กค 0422.3/ว 257 (28 มิ.ย. 2559)", "อัตราค่าเล่าเรียนไม่ได้อยู่ในพระราชกฤษฎีกา"),
    ("หนังสือเวียน กค 0408.5/ว 22 เรื่องอัตราค่าการศึกษาบุตร", "ใช้คู่กับ ว 257 และยืนยันว่าเป็นฉบับล่าสุด"),
    ("ระเบียบกระทรวงการคลังว่าด้วยการเบิกเงินสวัสดิการการศึกษาของบุตร พ.ศ. 2560", "ระบบมีเฉพาะฉบับ 2551 และฉบับที่ 2"),
    ("สมุดพกเตือนสิทธิ สำหรับผู้เกษียณอายุ สำนักงานคลังเขต 6", "สรุปสิทธิและขั้นตอนของพื้นที่เดียวกับ ภ.6"),
    ("หนังสือกรมบัญชีกลาง กค 0411.6/ว 137 และหนังสือเรื่อง Digital Pension ปีงบประมาณล่าสุด", "ขั้นตอนยื่นขอรับบำเหน็จบำนาญ"),
    ("หนังสือหรือประกาศ สตช. เรื่องเวลาราชการทวีคูณ รวมหลักเกณฑ์จังหวัดชายแดนภาคใต้", "บอทยังตอบเรื่องนี้ไม่ได้"),
    ("มติคณะรัฐมนตรีที่ให้ข้าราชการตำรวจนับเวลาทวีคูณ ช่วงประกาศกฎอัยการศึก", "ต้องการตัวมติ ไม่ใช่ข่าว"),
    ("ระเบียบการฌาปนกิจสงเคราะห์ สำนักงานตำรวจแห่งชาติ (กฌ.ตร.)", "สิทธิเมื่อเสียชีวิตและการส่งเงินหลังเกษียณ"),
    ("แนวทางการจ่ายเงินช่วยพิเศษ 3 เดือน และพระราชกฤษฎีกาการจ่ายเงินเดือน บำเหน็จ บำนาญฯ พ.ศ. 2535 ฉบับปัจจุบัน", "ระบบมีเฉพาะฉบับถอดความ"),
    ("หลักเกณฑ์การกลับไปใช้สิทธิตาม พ.ร.บ.บำเหน็จบำนาญ 2494 (undo)", "กระทบว่าผู้ใช้อยู่กลุ่มใดและใช้สูตรใด"),
    ("ระเบียบบัตรประจำตัว อาวุธปืน เครื่องแบบ และยศ ของข้าราชการตำรวจที่เกษียณ", "หมวดนี้ยังไม่มีคำตอบเลย"),
    ("ข้อบังคับสหกรณ์ออมทรัพย์ตำรวจภูธรภาค 6 เรื่องหนี้และการหักจากบำนาญ", "ต้องขอจากสหกรณ์"),
]


def rights_rows() -> list[list]:
    rules = {r["code"]: r for r in json.loads((ROOT / "config" / "benefit_rules.json").read_text("utf-8"))["rules"]}
    overview = rules["CAL-07"]["values"]
    rows = []
    for i, right in enumerate(overview["rights"], 1):
        who = "สมาชิก กบข." if right.get("members_only") else "ทั้งสองกลุ่ม"
        claim = f"{right['label']}: ผู้เลือกบำนาญได้ / ผู้เลือกบำเหน็จ{'ได้' if right['with_gratuity'] else 'ไม่ได้'}"
        rows.append([f"R-{i:02d}", who, claim, right["reference"]])
    formulas = [
        ("สมาชิก กบข.", "เกษียณอายุ 60 มีเวลาราชการ 10 ปีขึ้นไป เลือกรับบำนาญหรือบำเหน็จได้ ถ้าไม่ถึง 10 ปีได้บำเหน็จ", "พ.ร.บ.กบข. มาตรา 48, 52, 53"),
        ("สมาชิก กบข.", "บำนาญ = เงินเดือนเฉลี่ย 60 เดือนสุดท้าย × เวลาราชการ ÷ 50 ไม่เกินร้อยละ 70 ของเงินเดือนเฉลี่ย", "พ.ร.บ.กบข. มาตรา 63"),
        ("สมาชิก กบข.", "บำเหน็จ = เงินเดือนเดือนสุดท้าย × เวลาราชการ", "พ.ร.บ.กบข. มาตรา 62"),
        ("ไม่เป็นสมาชิก กบข.", "บำนาญ = เงินเดือนเดือนสุดท้าย × เวลาราชการ ÷ 50 (มีเพดานหรือไม่)", "พ.ร.บ.บำเหน็จบำนาญข้าราชการ 2494 มาตรา 32"),
        ("ไม่เป็นสมาชิก กบข.", "บำเหน็จ = เงินเดือนเดือนสุดท้าย × เวลาราชการ", "พ.ร.บ.บำเหน็จบำนาญข้าราชการ 2494 มาตรา 32"),
        ("ทั้งสองกลุ่ม", "บำเหน็จดำรงชีพ = 15 เท่าของบำนาญ อายุต่ำกว่า 65 รับได้ไม่เกิน 200,000 อายุ 65-69 รวมไม่เกิน 400,000 อายุ 70 ขึ้นไปรวมไม่เกิน 500,000", "กฎกระทรวงบำเหน็จดำรงชีพ 2562 ข้อ 3 (ตรวจว่ามีฉบับแก้ไขใหม่กว่าหรือไม่)"),
        ("สมาชิก กบข.", "บำเหน็จตกทอด = 30 เท่าของบำนาญ หักบำเหน็จดำรงชีพที่รับไปแล้ว (รวม ช.ค.บ. ในฐานคำนวณหรือไม่)", "พ.ร.บ.กบข. มาตรา 65"),
        ("ไม่เป็นสมาชิก กบข.", "บำเหน็จตกทอด = 30 เท่าของบำนาญรวม ช.ค.บ. หักบำเหน็จดำรงชีพที่รับไปแล้ว", "พ.ร.บ.บำเหน็จบำนาญข้าราชการ 2494 มาตรา 49"),
        ("ทั้งสองกลุ่ม", "เงินช่วยพิเศษเมื่อผู้รับบำนาญเสียชีวิต = บำนาญรวม ช.ค.บ. 3 เดือน", "พ.ร.ฎ.การจ่ายเงินเดือนฯ 2535 มาตรา 42"),
    ]
    rows += [[f"F-{i:02d}", *f] for i, f in enumerate(formulas, 1)]
    return rows


def build(db_path: Path) -> tuple[list[tuple[str, str]], dict]:
    unsaid = [f["faq_id"] for f in audit(load(db_path)) if f["kind"] == "audience_not_said"]
    db = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        audience = []
        for faq_id in unsaid:
            e = entry(db, faq_id)
            audience.append([faq_id, e["question"], e["answer"], "\n".join(e["sources"])])
        pairs = []
        for a, b in PAIRS:
            first, second = entry(db, a), entry(db, b)
            pairs.append([f"{a} + {b}", first["question"], second["question"], first["answer"], "\n".join(first["sources"])])
        waiting = db.execute(
            "SELECT s.faq_id, s.category, s.question, s.priority FROM faq_status s "
            "WHERE s.stage IN ('question','no_source','damaged_source') AND s.category <> ? "
            "ORDER BY s.priority, s.category_code, s.faq_id", (NOT_FOR_RETIREES,)).fetchall()
    finally:
        db.close()
    unanswered = [[faq_id, category, question, priority] for faq_id, category, question, priority in waiting]
    rights = rights_rows()
    proof = [("คำตอบที่ถูกต้อง (ถ้าต้องแก้)", 45, None, True), ("ข้อความจากเอกสาร คัดตรงตัว", 55, None, True),
             ("ชื่อเอกสาร มาตรา/ข้อ", 30, None, True), ("ลิงก์ฉบับทางการ", 30, None, True), ("หมายเหตุ", 25, None, True)]
    sheets = [
        ("วิธีตอบ", text_page(INSTRUCTIONS)),
        ("1 ตารางสิทธิ", table([("รหัส", 8, None, False), ("ใช้กับ", 16, None, False), ("ข้อความที่ต้องตรวจ", 60, None, False),
                                ("ที่ระบบอ้าง", 30, None, False), ("ผลตรวจ", 13, RIGHT, True), *proof], rights)),
        ("2 ใช้กับใคร", table([("รหัส", 13, None, False), ("คำถาม", 35, None, False), ("คำตอบที่ระบบแสดงอยู่", 65, None, False),
                              ("อ้างอิงเดิม", 25, None, False), ("ใช้กับ", 18, WHO, True), ("คำตอบถูกไหม", 13, RIGHT, True), *proof], audience)),
        ("3 คำตอบน่าสงสัย", table([("รหัส", 18, None, False), ("คำถามที่หนึ่ง", 32, None, False), ("คำถามที่สอง", 32, None, False),
                                  ("คำตอบที่ทั้งสองข้อได้", 60, None, False), ("อ้างอิง", 25, None, False),
                                  ("ข้อหนึ่งตอบตรงไหม", 14, RIGHT, True), ("ข้อสองตอบตรงไหม", 14, RIGHT, True), *proof], pairs)),
        ("4 ยังไม่มีคำตอบ", table([("รหัส", 13, None, False), ("หมวด", 24, None, False), ("คำถาม", 48, None, False),
                                  ("ความสำคัญ (1 มากสุด)", 11, None, False), ("สถานะ", 21, FOUND, True), ("ใช้กับ", 18, WHO, True),
                                  ("คำตอบสั้น 2-4 บรรทัด", 55, None, True), ("เงื่อนไขและข้อยกเว้น", 40, None, True),
                                  ("ข้อความจากเอกสาร คัดตรงตัว", 55, None, True), ("ชื่อเอกสาร มาตรา/ข้อ", 30, None, True),
                                  ("ลิงก์ฉบับทางการ", 30, None, True), ("หมายเหตุ", 25, None, True)], unanswered)),
        ("5 เอกสารที่ขาด", table([("รหัส", 8, None, False), ("เอกสารที่ต้องการ", 65, None, False), ("เพราะอะไร", 40, None, False),
                                 ("พบไหม", 18, ("พบฉบับทางการ", "ไม่พบเผยแพร่", "ต้องขอจากหน่วยงาน"), True),
                                 ("ลิงก์ฉบับทางการ", 45, None, True), ("วันที่ของฉบับที่พบ", 18, None, True), ("หมายเหตุ", 30, None, True)],
                                [[f"D-{i:02d}", name, why] for i, (name, why) in enumerate(DOCUMENTS, 1)])),
    ]
    return sheets, {"rights": len(rights), "audience": len(audience), "pairs": len(pairs),
                    "unanswered": len(unanswered), "documents": len(DOCUMENTS)}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(argv[0]) if argv else ROOT / "data" / "review" / "expert_workbook.xlsx"
    sheets, counts = build(DATABASE)
    write(out, sheets)
    print(out, out.stat().st_size // 1024, "kB", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
