"""CAL-06: how the death lump sum is divided between the heirs (section 58)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from .common import Calculation, InvalidInput, NoRuleForCase, baht, count, positive

def calculate(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    amount = positive(data, "amount", "จำนวนบำเหน็จตกทอด")
    children = count(data, "children", "จำนวนบุตร", "0")
    spouse = count(data, "spouse", "จำนวนคู่สมรส", "0")
    parents = count(data, "parents", "จำนวนบิดามารดาที่มีชีวิตอยู่", "0")
    if spouse > 1 or parents > 2:
        raise InvalidInput("ระบุคู่สมรสได้ 0 หรือ 1 คน และบิดามารดาได้ไม่เกิน 2 คน")
    weights = {}
    if children:
        many = children >= int(values["many_children_from"])
        weights["children"] = Decimal(str(values["many_children_parts"] if many else values["children_parts"]))
    if spouse:
        weights["spouse"] = Decimal(str(values["spouse_parts"]))
    if parents:
        weights["parents"] = Decimal(str(values["parents_parts"]))
    if not weights:
        raise NoRuleForCase("ไม่มีบุตร คู่สมรส หรือบิดามารดา กฎหมายให้จ่ายตามหนังสือแสดงเจตนา กรุณาติดต่อต้นสังกัด")
    total = sum(weights.values())
    labels = {"children": ("บุตร", children), "spouse": ("คู่สมรส", spouse), "parents": ("บิดามารดา", parents)}
    result, steps = {}, [f"บำเหน็จตกทอด {baht(amount)} บาท แบ่งเป็น {total} ส่วน"]
    for group, parts in weights.items():
        label, people = labels[group]
        share = amount * parts / total
        result[group], result[f"each_{group}"] = share, share / people
        steps.append(f"{label} {people} คน ได้ {parts} ส่วน = {baht(share)} บาท (คนละ {baht(share / people)} บาท)")
    return Calculation(result, tuple(steps))
