# -*- coding: utf-8 -*-
import streamlit as st, pandas as pd
from io import BytesIO
from datetime import date
from core import Inputs, distribute, tiers_from_p1

st.set_page_config(page_title="حساب استهلاكات السواقط", layout="wide")
st.markdown("<h2 style='text-align:center;margin:6px 0;'>حساب استهلاكات السواقط</h2>", unsafe_allow_html=True)

c1, c2 = st.columns(2)
card_q = c1.empty()
card_v = c2.empty()

col_out, col_in = st.columns([1.25, 1.2])
with col_in:
    st.markdown("### المعطيات")
    rr, ll = st.columns(2)
    with rr:
        sdate = st.date_input("تاريخ قراءة بداية الفترة (YYYY/MM/DD)", value=date.today().replace(day=1))
        b2 = st.text_input("الاستهلاك الكلي (بداية)", "")
        c2 = st.text_input("استهلاك الشهر السابق (بداية)", "")
        d2 = st.text_input("الاستهلاك الحالي (بداية)", "")
        e2 = st.text_input("الرصيد الحالي (بداية)", "")
        c7 = st.text_input("قيمة الشحنة (الأولى)", "")
    with ll:
        edate = st.date_input("تاريخ قراءة نهاية الفترة (YYYY/MM/DD)", value=date.today())
        b3 = st.text_input("الاستهلاك الكلي (نهاية)", "")
        c3 = st.text_input("استهلاك الشهر السابق (نهاية) (C3)", "")
        d3 = st.text_input("الاستهلاك الحالي (نهاية)", "")
        e3 = st.text_input("الرصيد الحالي (نهاية)", "")
        c8 = st.text_input("قيمة الشحنة (الثانية)", "")

    # شرائح
    p1 = st.selectbox("سعر الشريحة (الأولى)", [2.35,2.50,2.60,3.00,4.00], index=1)
    p2, p3 = tiers_from_p1(float(p1))  # للعرض فقط
    st.caption(f"سعر الشريحة الثانية = {p2} والثالثة = {p3} (أوتوماتيك)")
    # دمغة ثابتة
    stamp = st.text_input("دمغة الاستهلاك (ثابتة)", value="0.036", disabled=True)
    # الرسوم الشهرية
    monthly_opt = [6.20,7.10,12.0,13.68,17.5,19.5,0.0,"حر"]
    msel = st.selectbox("الرسوم الشهرية", monthly_opt, index=4)
    monthly_fee = float(st.text_input("رسوم شهرية مخصصة", value="0")) if msel=="حر" else float(msel)
    # صفر الذيل
    zero_tail = st.text_input("عدد الشهور بدون استهلاك (قبل الأخير)", value="0")

    st.markdown("### تثبيت شهور يدويًا")
    st.caption("أدخل صيغة الشهر مثل 11/2023 أو 03/2025، فعّل (ثبت؟) واكتب الكمية.")
    manual_df = pd.DataFrame([{"الشهر":"","كمية يدوية (م³)":"","ثبت؟":False}])
    man_table = st.data_editor(manual_df, num_rows="dynamic", use_container_width=True)

    st.markdown("### مدى التوزيع العشوائي (نسبة من المتوسط اليومي)")
    dist_min, dist_max = st.slider("اختر المدى", 0.5, 2.0, (0.75, 1.5), 0.05)

    go = st.button("احسب", use_container_width=True, type="primary")

with col_out:
    st.markdown("### المخرجات")
    grid_ph = st.empty()
    dl_place = st.empty()

def num(x, d=0.0):
    try:
        s = str(x).strip().replace(",", ".")
        return float(s) if s != "" else d
    except: return d

def to_xlsx_bytes(df: pd.DataFrame) -> bytes:
    bio = BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name="النتيجة")
    return bio.getvalue()

if go:
    manual_dict = {}
    for _, row in man_table.iterrows():
        if bool(row.get("ثبت؟")) and str(row.get("الشهر","")).strip():
            try:
                manual_dict[str(row["الشهر"]).strip()] = float(str(row["كمية يدوية (م³)"]).strip().replace(",", "."))
            except: pass

    inp = Inputs(
        start_date=pd.Timestamp(sdate), end_date=pd.Timestamp(edate),
        B2_STOT=num(b2), C2_SPREV=num(c2), D2_SCUR=num(d2), E2_START_BAL=num(e2),
        B3_ETOT=num(b3), C3_EPREV=num(c3), D3_ECUR=num(d3), E3_END_BAL=num(e3),
        topup1_net=num(c7), topup2_net=num(c8),
        p1=float(p1), stamp=num(stamp,0.036), monthly_fee=float(monthly_fee),
        zero_tail=int(num(zero_tail,0)), manual=manual_dict,
        dist_min=float(dist_min), dist_max=float(dist_max)
    )
    df, q_target, v_target = distribute(inp)

    card_q.markdown(f"<div style='background:#14532d;color:#fff;padding:12px;border-radius:12px;text-align:center;'>الكمية المستهدفة (م³): {q_target:.1f}</div>", unsafe_allow_html=True)
    card_v.markdown(f"<div style='background:#0f766e;color:#fff;padding:12px;border-radius:12px;text-align:center;'>القيمة المستهدفة (ج): {v_target:.3f}</div>", unsafe_allow_html=True)

    def hi_locked(row):
        return ["background-color: #ffebcc" if (str(row.get('مثبت'))=='True') else "" for _ in row]

    styled = df.style.apply(hi_locked, axis=1)
    grid_ph.dataframe(styled, use_container_width=True, hide_index=True,
        column_config={
            "الكمية (م³)": st.column_config.NumberColumn(format="%.1f"),
            "القيمة (ج)": st.column_config.NumberColumn(format="%.3f"),
        })

    dl_place.download_button("تحميل Excel", data=to_xlsx_bytes(df), file_name="sawaqat.xlsx")
