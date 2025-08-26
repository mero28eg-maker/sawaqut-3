# -*- coding: utf-8 -*-
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Tuple
import pandas as pd
import calendar, random

@dataclass
class Inputs:
    # dates
    start_date: pd.Timestamp
    end_date: pd.Timestamp
    # readings
    B2_STOT: float
    C2_SPREV: float
    D2_SCUR: float
    E2_START_BAL: float
    B3_ETOT: float
    C3_EPREV: float   # إلزامي للشهر الأخير
    D3_ECUR: float
    E3_END_BAL: float
    # topups
    topup1_net: float
    topup2_net: float
    # pricing
    p1: float
    stamp: float
    monthly_fee: float
    # options
    zero_tail: int     # عدد الشهور بدون استهلاك (قبل الأخير)
    manual: Dict[str, float]   # {"MM/YYYY": quantity}
    dist_min: float
    dist_max: float

def tiers_from_p1(p1: float) -> Tuple[float, float]:
    p1r = round(p1, 2)
    mapping = {2.35:(3.1,3.6), 2.5:(3.25,3.75), 2.6:(3.35,4.0), 3.0:(4.0,5.0), 4.0:(5.0,7.0)}
    return mapping.get(p1r, (p1+0.75, p1+1.25))

def price_no_fee(q: float, p1: float, p2: float, p3: float, stamp: float) -> float:
    """قيمة الاستهلاك فقط (سعر الشريحة + دمغة) بدون الرسوم الشهرية.
       ملاحظة: إذا q=0 ترجع 0؛ سنضيف الرسوم الشهرية خارجًا."""
    t1, t2, t3 = p1+stamp, p2+stamp, p3+stamp
    if q <= 30:   v = q*t1
    elif q <= 60: v = 30*t1 + (q-30)*t2
    else:         v = 30*t1 + 30*t2 + (q-60)*t3
    return v

def months_between(start_date: pd.Timestamp, end_date: pd.Timestamp) -> List[pd.Timestamp]:
    s = pd.Timestamp(start_date.year, start_date.month, 1)
    e = pd.Timestamp(end_date.year, end_date.month, 1)
    e_prev = e - pd.offsets.MonthBegin(1)
    total = (e_prev.year - s.year)*12 + (e_prev.month - s.month) + 1
    total = max(1, total)
    out, cur = [], s
    for _ in range(total):
        out.append(cur)
        cur = cur + pd.offsets.MonthBegin(1)
    return out

def first_month_quantity_rule(start_date: pd.Timestamp, d2_scur: float) -> float:
    """كمية الشهر الأول = متوسط يومي (د2/30 تقريبًا) × أيام الشهر. تقرّب لـ 0.1 وتمنع السالب."""
    ndays = calendar.monthrange(start_date.year, start_date.month)[1]
    days_used = 30.0 if ndays >= 30 else float(ndays)
    daily = 0.0 if days_used == 0 else d2_scur / days_used
    return round(max(0.0, daily * ndays), 1)

def compute_targets(inp: Inputs) -> Tuple[float, float]:
    """حساب المستهدفات بنفس ضوابطك."""
    p2, p3 = tiers_from_p1(inp.p1)
    F6  = round(inp.E2_START_BAL + inp.topup1_net + inp.topup2_net, 3)
    F10 = price_no_fee(inp.D2_SCUR, inp.p1, p2, p3, inp.stamp)
    F11 = price_no_fee(inp.D3_ECUR, inp.p1, p2, p3, inp.stamp)
    q_target = max(0.0, round(inp.B3_ETOT - inp.D3_ECUR - inp.B2_STOT + inp.D2_SCUR, 1))
    v_target = max(0.0, round((F6 + F10) - (inp.E3_END_BAL + F11), 3))
    return q_target, v_target

def distribute(inp: Inputs, seed: int|None=None):
    if seed is None:
        seed = int(pd.Timestamp.now().value % 2_147_483_647)
    random.seed(seed)

    p2, p3 = tiers_from_p1(inp.p1)
    months = months_between(inp.start_date, inp.end_date)
    labels = [pd.Timestamp(m).strftime("%m/%Y") for m in months]
    ndays  = [calendar.monthrange(m.year, m.month)[1] for m in months]

    q_target, v_target = compute_targets(inp)

    # 1) بناء قيود التثبيت (الشهر الأول إن لم يثبّت يدويًا + الشهر الأخير = C3 + zero-tail = 0)
    manual = dict(inp.manual or {})
    if labels:
        # الشهر الأول
        if labels[0] not in manual:
            manual[labels[0]] = first_month_quantity_rule(inp.start_date, inp.D2_SCUR)
        # الشهر الأخير = C3
        manual[labels[-1]] = float(inp.C3_EPREV)
        # صفر الذيل
        z = max(0, min(inp.zero_tail, len(labels)-1))
        if z:
            for idx in range(len(labels)-1 - z, len(labels)-1):
                manual[labels[idx]] = 0.0

    # 2) المتوسط اليومي من الشهور المثبّتة (إن وُجد)
    tot_q_manual, tot_days_manual = 0.0, 0
    for lab, m in zip(labels, months):
        if lab in manual:
            tot_q_manual += float(manual[lab])
            tot_days_manual += calendar.monthrange(m.year, m.month)[1]
    all_days = sum(ndays)
    avg_daily = (tot_q_manual / tot_days_manual) if tot_days_manual>0 else ((q_target/all_days) if all_days>0 else 0.0)

    # 3) توليد الكميات للشهور غير المثبتة وفق المدى (بدون سالب)
    results = []
    free_idx = []
    for i,(lab,days) in enumerate(zip(labels, ndays), start=1):
        if lab in manual:
            q = round(max(0.0, float(manual[lab])), 1)
            locked=True
        else:
            factor = random.uniform(inp.dist_min, inp.dist_max)
            q = round(max(0.0, factor*avg_daily*days), 1)
            locked=False
            free_idx.append(i-1)
        # القيمة = قيمة استهلاك + رسوم شهرية؛ لو q=0 تبقى = الرسوم الشهرية فقط
        consumption_value = price_no_fee(q, inp.p1, p2, p3, inp.stamp)
        v = round((0.0 if q==0 else consumption_value) + inp.monthly_fee, 3) if q==0 else round(consumption_value + inp.monthly_fee, 3)
        results.append([i, lab, q, v, locked])

    # 4) ضبط كميات الشهور الحرة لتساوي q_target بالضبط (مع منع السالب)
    current_q = sum(r[2] for r in results)
    diff = round(q_target - current_q, 1)
    k=0
    while abs(diff) >= 0.1 - 1e-9 and free_idx:
        i = free_idx[k % len(free_idx)]
        step = 0.1 if diff>0 else -0.1
        candidate = round(results[i][2] + step, 1)
        if candidate >= 0:
            results[i][2] = candidate
            cons_val = price_no_fee(results[i][2], inp.p1, p2, p3, inp.stamp)
            results[i][3] = round((0.0 if results[i][2]==0 else cons_val) + inp.monthly_fee, 3) if results[i][2]==0 else round(cons_val + inp.monthly_fee, 3)
            current_q = sum(r[2] for r in results)
            diff = round(q_target - current_q, 1)
        k += 1
        if k>200000: break

    # 5) تجميع الداتا
    import pandas as pd
    df = pd.DataFrame(results, columns=["مسلسل","الشهر","الكمية (م³)","القيمة (ج)","مثبت"])
    total_row = pd.DataFrame([{
        "مسلسل":"المجموع",
        "الشهر":"",
        "الكمية (م³)": round(df["الكمية (م³)"].sum(), 1),
        "القيمة (ج)": round(df["القيمة (ج)"].sum(), 3),
        "مثبت": ""
    }])
    df = pd.concat([df, total_row], ignore_index=True)
    return df, q_target, v_target
