#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
رقمك — موقع بيعرّفك برقمك وبيمنع الناس تلاقيك بيه
=================================================
كل الحسابات بتحصل من خطة الترقيم العامة (مكتبة phonenumbers) على السيرفر،
من غير أي API خارجي ومن غير أي بحث عن صاحب الرقم.
"""

import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import phonenumbers
from phonenumbers import carrier, geocoder

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

APP_NAME = "رقمك"
VERSION = "1.0"
DEFAULT_PORT = int(os.environ.get("PORT") or 8765)

TYPE_AR = {
    phonenumbers.PhoneNumberType.MOBILE: ("موبايل", "m"),
    phonenumbers.PhoneNumberType.FIXED_LINE: ("أرضي", "f"),
    phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE: ("أرضي أو موبايل", "f"),
    phonenumbers.PhoneNumberType.TOLL_FREE: ("رقم مجاني", "t"),
    phonenumbers.PhoneNumberType.PREMIUM_RATE: ("رقم مدفوع", "t"),
    phonenumbers.PhoneNumberType.SHARED_COST: ("رقم مشترك التكلفة", "t"),
    phonenumbers.PhoneNumberType.VOIP: ("إنترنت (VoIP)", "v"),
    phonenumbers.PhoneNumberType.PERSONAL_NUMBER: ("رقم شخصي", "v"),
    phonenumbers.PhoneNumberType.PAGER: ("بيجر", "v"),
    phonenumbers.PhoneNumberType.UAN: ("رقم موحّد للشركات", "v"),
    phonenumbers.PhoneNumberType.VOICEMAIL: ("بريد صوتي", "v"),
}

# شبكات المحمول المصرية حسب البادئة (خطة الترقيم العامة)
EG_PREFIX = {
    "10": "Vodafone",
    "11": "Etisalat (e&)",
    "12": "Orange",
    "15": "WE (TE)",
}

COUNTRY_AR = {
    "EG": "مصر", "SA": "السعودية", "AE": "الإمارات", "KW": "الكويت", "QA": "قطر",
    "BH": "البحرين", "OM": "عمان", "JO": "الأردن", "LB": "لبنان", "IQ": "العراق",
    "PS": "فلسطين", "SY": "سوريا", "YE": "اليمن", "SD": "السودان", "LY": "ليبيا",
    "TN": "تونس", "DZ": "الجزائر", "MA": "المغرب", "TR": "تركيا", "US": "أمريكا",
    "GB": "بريطانيا", "DE": "ألمانيا", "FR": "فرنسا", "IT": "إيطاليا",
}


def split_parts(num, cc, type_key):
    """بنقسّم الرقم حسب خطة الترقيم: الكود الدولي / البادئة / باقي الرقم."""
    nat = phonenumbers.national_significant_number(num) or ""
    if cc == 20:
        if type_key == "m" and len(nat) > 2:
            pref, rest = nat[:2], nat[2:]
        elif nat[:1] in ("2", "3") and len(nat) > 1:
            pref, rest = nat[:1], nat[1:]
        elif len(nat) > 2:
            pref, rest = nat[:2], nat[2:]
        else:
            pref, rest = "", nat
    else:
        cut = 2 if len(nat) > 4 else 0
        pref, rest = nat[:cut], nat[cut:]
    return {"cc": "+%d" % cc, "prefix": pref, "subscriber": rest}


def check_number(raw, region="EG"):
    """بيرجع حقائق خطة الترقيم بس — مفيش أي بيانات عن صاحب الرقم."""
    raw = (raw or "").strip()
    if not raw:
        return {"ok": False, "error": "اكتب الرقم الأول."}
    cleaned = re.sub(r"[^\d+]", "", raw)
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    if len(re.sub(r"\D", "", cleaned)) < 4:
        return {"ok": False, "error": "الرقم قصير أوي، اتأكد منه."}
    try:
        num = phonenumbers.parse(cleaned, region)
    except phonenumbers.NumberParseException:
        return {"ok": False, "error": "مش عارف أقرا الرقم ده. جرّب تكتبه بالكود الدولي زي ‎+201234567890."}

    valid = phonenumbers.is_valid_number(num)
    possible = phonenumbers.is_possible_number(num)
    ntype = phonenumbers.number_type(num)
    type_ar, type_key = TYPE_AR.get(ntype, ("مش معروف", "u"))
    if ntype == phonenumbers.PhoneNumberType.UNKNOWN:
        type_ar, type_key = ("مش معروف", "u")

    cc = num.country_code
    reg = phonenumbers.region_code_for_number(num) or ""
    country = COUNTRY_AR.get(reg) or geocoder.region_code_for_number(num) or reg or "مش معروف"

    car = carrier.name_for_number(num, "en") or carrier.name_for_number(num, "ar") or ""
    if not car and cc == 20 and type_key == "m":
        nat = str(num.national_number)
        car = EG_PREFIX.get(nat[:2], "")
    if not car:
        car = "مش معروف (خطة الترقيم مش بتحدده)"

    region_txt = geocoder.description_for_number(num, "ar") or ""
    if region_txt in ("مصر", ""):
        region_txt = ""

    parts = split_parts(num, cc, type_key)
    out = {
        "ok": True,
        "parts": parts,
        "valid": valid,
        "possible": possible,
        "country_code": cc,
        "country": country,
        "carrier": car,
        "type": type_ar,
        "type_key": type_key,
        "region": region_txt,
        "national": phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.NATIONAL),
        "international": phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
        "e164": phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164),
        "digits": phonenumbers.national_significant_number(num),
    }
    if not valid:
        out["note"] = ("الرقم مش مطابق لخطة الترقيم، يعني غالبًا مكتوب غلط أو ناقص رقم. "
                       "لو هو رقمك وانت متأكد منه، جرّب تكتبه بالكود الدولي كامل.")
    return out


# ----------------------------------------------------------------------------
# الصفحة
# ----------------------------------------------------------------------------
PAGE = r"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0a0f14">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="رقمك">
<meta name="application-name" content="رقمك">
<title>رقمك — اعرف رقمك واقفل ظهورك</title>
<style>
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  :root{--bg:#080d12;--card:#101820;--card2:#0c141c;--line:#1d2a37;--txt:#e9eff6;--dim:#8b9aab;
    --green:#22c55e;--green2:#16a34a;--sky:#38bdf8;--amber:#facc15;--red:#fca5a5}
  html,body{margin:0;padding:0;background:var(--bg);color:var(--txt);overflow-x:hidden}
  body{font-family:"Segoe UI","Noto Sans Arabic","Noto Kufi Arabic",Tahoma,Arial,sans-serif;
    min-height:100vh;padding:16px 14px 44px;
    background:
      radial-gradient(680px 340px at 50% -120px, rgba(34,197,94,.20), transparent 70%),
      radial-gradient(520px 320px at 100% 22%, rgba(56,189,248,.08), transparent 70%),
      var(--bg)}
  .wrap{max-width:640px;margin:0 auto}
  .hidden{display:none !important}

  /* ---------- hero ---------- */
  header.hero{text-align:center;padding:10px 0 6px}
  .mark{width:62px;height:62px;border-radius:20px;margin:0 auto 12px;position:relative;
    background:linear-gradient(180deg,var(--green),var(--green2));display:flex;align-items:center;
    justify-content:center;font-size:28px;font-weight:900;color:#04170b;
    box-shadow:0 14px 34px rgba(34,197,94,.28)}
  .mark::after{content:"";position:absolute;inset:-6px;border-radius:24px;border:1px solid rgba(34,197,94,.35);
    animation:breathe 3.6s ease-in-out infinite}
  @keyframes breathe{0%,100%{transform:scale(1);opacity:.5}50%{transform:scale(1.06);opacity:.15}}
  h1{margin:0;font-size:27px;letter-spacing:-.5px}
  h1 .dot{color:var(--green)}
  .sub{margin:7px 0 0;color:var(--dim);font-size:13.5px;line-height:1.8}

  /* ---------- input ---------- */
  form{margin-top:16px}
  .field{display:flex;gap:8px;align-items:center}
  input{flex:1;min-width:0;height:56px;padding:0 16px;border-radius:16px;border:1px solid var(--line);
    background:var(--card);color:var(--txt);font-size:18px;letter-spacing:.5px;
    font-family:inherit;outline:none;transition:border-color .25s, box-shadow .25s}
  input:focus{border-color:rgba(34,197,94,.55);box-shadow:0 0 0 4px rgba(34,197,94,.08)}
  .paste{height:56px;padding:0 14px;border-radius:16px;border:1px solid var(--line);background:var(--card2);
    color:var(--txt);font-family:inherit;font-size:14px;font-weight:600;cursor:pointer;flex:0 0 auto}
  .go{width:100%;margin-top:10px;height:56px;border:0;border-radius:16px;
    background:linear-gradient(180deg,var(--green),var(--green2));color:#04170b;font-size:18px;
    font-weight:800;font-family:inherit;cursor:pointer;display:flex;align-items:center;
    justify-content:center;gap:8px;box-shadow:0 12px 26px rgba(34,197,94,.22);
    transition:transform .15s}
  .go:active{transform:translateY(1px)}
  .go[disabled]{opacity:.65;cursor:default}
  .spin{width:18px;height:18px;border-radius:50%;border:2.5px solid rgba(4,23,11,.25);
    border-top-color:#04170b;animation:sp .7s linear infinite}
  @keyframes sp{to{transform:rotate(360deg)}}

  /* ---------- number split chips ---------- */
  .split{display:flex;gap:8px;justify-content:center;margin-top:14px;flex-wrap:wrap;
    min-height:0;transition:gap .5s ease}
  .split.open{gap:14px}
  .chip{opacity:0;transform:translateY(8px) scale(.96);transition:opacity .35s ease, transform .45s cubic-bezier(.2,.9,.2,1);
    background:var(--card);border:1px solid var(--line);border-radius:14px;padding:9px 12px;
    text-align:center;min-width:74px}
  .chip.in{opacity:1;transform:none}
  .chip b{display:block;font-size:16px;letter-spacing:1px;direction:ltr;unicode-bidi:plaintext;color:#d7f8e3}
  .chip span{display:block;margin-top:3px;font-size:10.5px;color:var(--dim);white-space:nowrap}
  .chip.cc b{color:#86efac}
  .chip.prefix b{color:#bae6fd}

  /* ---------- radar scan ---------- */
  .scan{margin-top:18px;text-align:center}
  .radar{position:relative;width:170px;height:170px;margin:0 auto;border-radius:50%;
    background:radial-gradient(circle at 50% 50%, rgba(34,197,94,.12), rgba(34,197,94,0) 70%);
    border:1px solid rgba(34,197,94,.22);display:flex;align-items:center;justify-content:center;
    overflow:hidden}
  .radar::before{content:"";position:absolute;inset:0;border-radius:50%;
    background:conic-gradient(from 0deg, rgba(34,197,94,.55), rgba(34,197,94,0) 38%, rgba(34,197,94,0) 100%);
    animation:sweep 1.5s linear infinite}
  .radar::after{content:"";position:absolute;inset:16px;border-radius:50%;border:1px solid rgba(34,197,94,.18)}
  @keyframes sweep{to{transform:rotate(360deg)}}
  .radar i{position:absolute;inset:34px;border-radius:50%;border:1px solid rgba(34,197,94,.35);
    animation:pulse 2.1s ease-out infinite}
  .radar i:nth-child(2){animation-delay:.7s}
  .radar i:nth-child(3){animation-delay:1.4s}
  @keyframes pulse{0%{transform:scale(.55);opacity:.75}100%{transform:scale(1.25);opacity:0}}
  .radar span{position:relative;z-index:2;font-size:12.5px;color:#bbf7d0;direction:ltr;
    unicode-bidi:plaintext;background:rgba(8,13,18,.82);padding:5px 9px;border-radius:9px;
    border:1px solid rgba(34,197,94,.3)}
  .scan p{margin:12px 0 0;color:var(--dim);font-size:13px;letter-spacing:.2px}
  .scan p::after{content:"";animation:dots 1.4s steps(4,end) infinite}
  @keyframes dots{0%{content:""}25%{content:"."}50%{content:".."}75%{content:"..."}}

  /* ---------- messages + empty ---------- */
  .msg{margin-top:14px;padding:13px 15px;border-radius:14px;font-size:14px;line-height:1.8;
    border:1px solid rgba(239,68,68,.35);background:rgba(239,68,68,.09);color:var(--red)}
  .empty{margin-top:18px;padding:26px 18px;border-radius:20px;text-align:center;
    border:1px dashed var(--line);background:linear-gradient(180deg,rgba(16,24,32,.9),rgba(12,20,28,.9))}
  .empty .ico{width:46px;height:46px;margin:0 auto 12px;color:rgba(34,197,94,.8)}
  .empty .ico svg{width:46px;height:46px;stroke:currentColor;fill:none;stroke-width:1.6}
  .hintline{margin:9px 0 0;text-align:center;color:var(--dim);font-size:11.5px}
  .empty p{margin:0 0 14px;color:var(--dim);font-size:13.5px;line-height:1.9}
  .ghost{height:44px;padding:0 18px;border-radius:13px;background:rgba(34,197,94,.12);
    border:1px solid rgba(34,197,94,.35);color:#86efac;font-family:inherit;font-size:14px;
    font-weight:700;cursor:pointer;direction:ltr}

  /* ---------- verdict + cards ---------- */
  .verdict{margin-top:18px;padding:16px;border-radius:20px;background:var(--card);
    border:1px solid var(--line);display:flex;align-items:center;gap:12px}
  .verdict .vico{width:44px;height:44px;border-radius:14px;flex:0 0 auto;display:flex;
    align-items:center;justify-content:center;background:rgba(34,197,94,.14);
    border:1px solid rgba(34,197,94,.35);font-size:20px}
  .verdict.bad .vico{background:rgba(239,68,68,.12);border-color:rgba(239,68,68,.35)}
  .verdict h2{margin:0;font-size:19px;direction:ltr;unicode-bidi:plaintext;text-align:right}
  .verdict p{margin:3px 0 0;font-size:12.5px;color:var(--dim)}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}
  .fcard{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:13px;
    opacity:0;transform:translateY(14px);animation:rise .5s cubic-bezier(.2,.9,.2,1) forwards}
  @keyframes rise{to{opacity:1;transform:none}}
  .fcard .k{display:flex;align-items:center;gap:6px;color:var(--dim);font-size:11.5px;margin-bottom:7px}
  .fcard .k svg{width:14px;height:14px;stroke:var(--green);fill:none;stroke-width:1.8}
  .fcard .v{font-size:15px;font-weight:700;line-height:1.5;direction:ltr;unicode-bidi:plaintext;text-align:right}
  .fcard.wide{grid-column:1 / -1}
  .note{margin-top:12px;padding:11px 13px;border-radius:12px;font-size:13px;line-height:1.8;
    background:rgba(234,179,8,.10);border:1px solid rgba(234,179,8,.30);color:var(--amber)}

  /* ---------- before / after ---------- */
  .ba{margin-top:18px;background:var(--card);border:1px solid var(--line);border-radius:20px;padding:14px}
  .ba h3{margin:0 0 6px;font-size:14px;color:var(--dim);font-weight:700}
  .bacap{margin:0 0 10px;color:var(--dim);font-size:11.5px;line-height:1.75}
  .netcap{margin:10px 0 0;color:var(--dim);font-size:11.5px;line-height:1.75}
  .segs{display:flex;gap:6px;background:var(--card2);border:1px solid var(--line);border-radius:13px;padding:4px}
  .segs button{flex:1;height:38px;border:0;border-radius:10px;background:transparent;color:var(--dim);
    font-family:inherit;font-size:13.5px;font-weight:700;cursor:pointer;transition:.25s}
  .segs button.on{background:rgba(34,197,94,.16);color:#86efac}
  .balist{margin-top:12px;display:grid;gap:9px}
  .baitem{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 12px;
    border-radius:13px;background:var(--card2);border:1px solid var(--line);font-size:13.5px;line-height:1.6}
  .baitem .st{font-size:11.5px;font-weight:800;padding:3px 9px;border-radius:8px;white-space:nowrap}
  .st.off{background:rgba(239,68,68,.12);color:#fca5a5;border:1px solid rgba(239,68,68,.3)}
  .st.on{background:rgba(34,197,94,.14);color:#86efac;border:1px solid rgba(34,197,94,.32)}
  .st.same{background:rgba(139,154,171,.12);color:#c7d2de;border:1px solid rgba(139,154,171,.28)}

  /* ---------- plan ---------- */
  .planhead{display:flex;align-items:center;gap:14px;margin:26px 0 12px}
  .ring{position:relative;width:62px;height:62px;flex:0 0 auto}
  .ring svg{transform:rotate(-90deg)}
  .ring circle{fill:none;stroke-width:6;stroke-linecap:round}
  .ring .bg{stroke:#182430}
  .ring .fg{stroke:url(#grad);transition:stroke-dashoffset .6s ease}
  .ring b{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
    font-size:14px;color:#d7f8e3}
  .planhead h3{margin:0;font-size:16px}
  .planhead p{margin:3px 0 0;font-size:12.5px;color:var(--dim)}
  .step{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:14px;margin-bottom:10px;
    transition:border-color .3s, background .3s}
  .step.done{border-color:rgba(34,197,94,.45);background:linear-gradient(180deg,rgba(34,197,94,.07),rgba(16,24,32,1))}
  .step .top{display:flex;align-items:center;gap:10px}
  .tick{width:26px;height:26px;border-radius:9px;border:1.5px solid var(--line);background:var(--card2);
    display:flex;align-items:center;justify-content:center;cursor:pointer;flex:0 0 auto;transition:.2s}
  .tick svg{width:14px;height:14px;stroke:#04170b;fill:none;stroke-width:3;opacity:0;
    transition:opacity .2s, transform .2s;transform:scale(.6)}
  .step.done .tick{background:linear-gradient(180deg,var(--green),var(--green2));border-color:transparent}
  .step.done .tick svg{opacity:1;transform:none}
  .step h4{margin:0;font-size:15.5px;flex:1}
  .step .n{font-size:11px;color:var(--dim);background:var(--card2);border:1px solid var(--line);
    border-radius:8px;padding:2px 7px}
  .step ol{margin:10px 0 0;padding-inline-start:20px;font-size:13.5px;line-height:1.95;color:#cfdae6}
  .step a{display:inline-flex;align-items:center;gap:6px;margin-top:11px;padding:9px 13px;
    border-radius:11px;background:rgba(34,197,94,.10);border:1px solid rgba(34,197,94,.3);
    color:#86efac;text-decoration:none;font-size:12.5px;font-weight:700}
  .planfoot{display:flex;gap:8px;margin-top:6px}
  .planfoot button{flex:1;height:46px;border-radius:13px;background:var(--card2);border:1px solid var(--line);
    color:var(--txt);font-family:inherit;font-size:13.5px;font-weight:700;cursor:pointer}
  .planfoot button.primary{background:rgba(34,197,94,.14);border-color:rgba(34,197,94,.35);color:#86efac}

  .honest{margin-top:22px;padding:14px 15px;border-radius:18px;font-size:13px;line-height:1.95;
    background:rgba(56,189,248,.07);border:1px solid rgba(56,189,248,.25);color:#bae6fd}
  footer{margin-top:24px;text-align:center;color:var(--dim);font-size:12px;line-height:1.9}
  .toast{position:fixed;inset-inline:16px;bottom:18px;z-index:50;padding:13px 16px;border-radius:14px;
    background:rgba(16,24,32,.97);border:1px solid rgba(34,197,94,.4);color:#d7f8e3;font-size:13.5px;
    text-align:center;opacity:0;transform:translateY(12px);transition:.3s;pointer-events:none}
  .toast.on{opacity:1;transform:none}
  @media (prefers-reduced-motion: reduce){
    *{animation-duration:.001s !important;animation-iteration-count:1 !important;transition-duration:.001s !important}
  }
</style>
</head>
<body>
<div class="wrap">

  <header class="hero">
    <div class="mark">؟</div>
    <h1>رقمك<span class="dot">.</span></h1>
    <p class="sub">اكتب رقمك، شوف بيتقسّم إزاي على خطة الترقيم، واقفل ظهورك بيه خطوة بخطوة.</p>
  </header>

  <form id="form" autocomplete="off">
    <div class="field">
      <input id="num" type="tel" inputmode="tel" placeholder="01001234567" dir="ltr" spellcheck="false" maxlength="20">
      <button type="button" class="paste" id="paste">لصق</button>
    </div>
    <button type="submit" class="go" id="go">افحص الرقم</button>
    <p class="hintline">اكتبه من غير +20 أو بالكود الدولي، الاتنين شغالين.</p>
  </form>

  <div class="split" id="split">
    <div class="chip cc" id="chip-cc"><b>+20</b><span>الكود الدولي</span></div>
    <div class="chip prefix" id="chip-prefix"><b>10</b><span>بادئة الشبكة</span></div>
    <div class="chip sub" id="chip-sub"><b>01234567</b><span>باقي الرقم</span></div>
  </div>

  <div class="scan hidden" id="scan">
    <div class="radar"><i></i><i></i><i></i><span id="scanNum">+20 …</span></div>
    <p id="scanText">بندوّر في خطة الترقيم</p>
  </div>

  <div class="msg hidden" id="msg"></div>

  <section class="empty" id="empty">
    <div class="ico"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/></svg></div>
    <p>لسه مفيش رقم. اكتب رقمك فوق، أو جرّب مثال بسيط.</p>
    <button type="button" class="ghost" id="sample">جرّب 01001234567</button>
  </section>

  <section id="result" class="hidden">
    <div class="verdict" id="verdict">
      <div class="vico" id="vico">✓</div>
      <div style="flex:1">
        <h2 id="numtitle"></h2>
        <p id="verdictsub"></p>
      </div>
    </div>
    <div class="grid" id="cards"></div>
    <p class="netcap" id="netcap">الشبكة دي هي الشبكة اللي الرقم اتسجل عليها أول مرة. مصر بتسمح لك تنقل شبكتك وتفضل بنفس الرقم، فمش بالضرورة دي شبكتك الحالية.</p>
    <div class="note hidden" id="note"></div>

    <div class="ba">
      <h3>قبل / بعد</h3>
      <p class="bacap">ده توضيح لتأثير الخطوات اللي علّمت عليها، مش دليل إن أي بروفايل اتشال أو اتقفل فعلاً.</p>
      <div class="segs">
        <button type="button" id="segNow" class="on">دلوقتي</button>
        <button type="button" id="segAfter">بعد ما تخلّص الخطوات</button>
      </div>
      <div class="balist" id="balist"></div>
    </div>
  </section>

  <div class="planhead">
    <div class="ring">
      <svg width="62" height="62" viewBox="0 0 62 62">
        <defs><linearGradient id="grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#22c55e"/><stop offset="1" stop-color="#16a34a"/>
        </linearGradient></defs>
        <circle class="bg" cx="31" cy="31" r="26"/>
        <circle class="fg" id="ringFg" cx="31" cy="31" r="26"
          stroke-dasharray="163.4" stroke-dashoffset="163.4"/>
      </svg>
      <b id="ringTxt">0/6</b>
    </div>
    <div>
      <h3>خطة القفل</h3>
      <p id="planSub">علّم على كل خطوة تخلّصها، والموقع بيفتكرها لك.</p>
    </div>
  </div>

  <div id="plan"></div>

  <div class="planfoot">
    <button type="button" class="primary" id="shareBtn">انسخ النتيجة</button>
    <button type="button" id="resetBtn">ابدأ من جديد</button>
  </div>

  <div class="honest">
    الموقع مش بيعرف صاحب الرقم ومش بيجيب اسم ولا حسابات سوشيال ولا بيانات مسرّبة، ومفيش أي رقم تقييم أو نسبة.
    كل اللي بيقولك عليه هو حاجات خطة الترقيم العامة (البلد والشبكة الأصلية ونوع الخط) وخطوات الإزالة والقفل اللي انت بتعملها بنفسك.
  </div>

  <footer>
    الحساب بيحصل على السيرفر من خطة الترقيم العامة، من غير أي API خارجي.<br>
    لو السيرفر كان نايم، أول فتح بياخد حوالي دقيقة.
  </footer>
</div>

<div class="toast" id="toast"></div>

<script>
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var form = $('form'), numIn = $('num'), goBtn = $('go'), msg = $('msg');
  var split = $('split'), chipCc = $('chip-cc'), chipPre = $('chip-prefix'), chipSub = $('chip-sub');
  var scan = $('scan'), scanNum = $('scanNum'), scanText = $('scanText');
  var empty = $('empty'), result = $('result'), verdict = $('verdict'), vico = $('vico');
  var numtitle = $('numtitle'), verdictsub = $('verdictsub'), cards = $('cards'), note = $('note');
  var balist = $('balist'), segNow = $('segNow'), segAfter = $('segAfter');
  var ringFg = $('ringFg'), ringTxt = $('ringTxt'), planEl = $('plan'), planSub = $('planSub');
  var toast = $('toast');

  var busy = false, last = null, showAfter = false;

  var STEPS = [
    { id: 'tc', name: 'Truecaller', hint: 'شيل رقمك من بحث Truecaller',
      steps: ['افتح صفحة الإزالة الرسمية من اللينك تحت.',
              'اكتب رقمك بالكود الدولي (مثال ‎+201234567890) وكمّل التحقق بالكود.',
              'اضغط Unlist / Deactivate بعد ما تتأكد.',
              'ولو عندك حساب: الإعدادات ← إعدادات الحساب ← إلغاء تنشيط الحساب.'],
      link: 'https://www.truecaller.com/unlisting', linkText: 'صفحة الإزالة الرسمية' },
    { id: 'gc', name: 'GetContact', hint: 'شيل بياناتك من GetContact',
      steps: ['افتح صفحة إدارة الخصوصية الرسمية.',
              'سجّل دخولك بالرقم واستقبل كود التحقق.',
              'اختار إلغاء تنشيط الحساب / حذف البيانات.',
              'ومن التطبيق: الإعدادات ← حسابي ← إلغاء تنشيط الحساب.'],
      link: 'https://getcontact.com/manage', linkText: 'صفحة إدارة الخصوصية' },
    { id: 'wa', name: 'واتساب', hint: 'اقفل مين يشوف رقمك',
      steps: ['واتساب ← الإعدادات ← الخصوصية.',
              '«رقم الهاتف» ← «من يمكنه رؤية رقم هاتفي».',
              'اختار «جهات الاتصال الخاصة بي» أو «لا أحد».'],
      link: 'https://faq.whatsapp.com/3307102709559968/?cms_platform=web', linkText: 'شرح واتساب الرسمي' },
    { id: 'tg', name: 'تليجرام', hint: 'اقفل الظهور بالرقم',
      steps: ['تليجرام ← الإعدادات ← الخصوصية والأمان.',
              '«رقم الهاتف» ← «من يمكنه رؤية رقم هاتفي»: جهات الاتصال أو لا أحد.',
              'وفي نفس الصفحة: «من يمكنه إيجادي برقم هاتفي» ← جهات الاتصال.'],
      link: 'https://www.telegram.org/faq', linkText: 'أسئلة تليجرام الشائعة' },
    { id: 'fb', name: 'فيسبوك', hint: 'خلي البحث بالرقم لك انت بس',
      steps: ['الإعدادات والخصوصية ← الإعدادات ← «الجمهور والظهور».',
              '«كيف يمكن للأشخاص إيجادك والتواصل معك» ← «رقم الهاتف».',
              '«من يمكنه استخدام رقم هاتفي للعثور عليّ؟» ← «أنا فقط».'],
      link: 'https://www.facebook.com/settings?tab=privacy', linkText: 'إعدادات الخصوصية' },
    { id: 'ig', name: 'إنستجرام', hint: 'اقفل مزامنة جهات الاتصال',
      steps: ['إنستجرام ← الإعدادات ← الخصوصية.',
              'اقفل «مزامنة جهات الاتصال».',
              'واقفل «اقتراحات الحسابات المشابهة» لو موجودة.'],
      link: 'https://www.instagram.com/accounts/contact_sync/', linkText: 'إعدادات المزامنة' }
  ];

  var KEY = 'raqam.plan.v2';
  function loadPlan() {
    try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function savePlan(p) {
    try { localStorage.setItem(KEY, JSON.stringify(p)); } catch (e) {}
  }
  var plan = loadPlan();

  function showToast(t) {
    toast.textContent = t;
    toast.className = 'toast on';
    clearTimeout(showToast._t);
    showToast._t = setTimeout(function () { toast.className = 'toast'; }, 2600);
  }

  /* ---------- hero split ---------- */
  function guessSplit(raw) {
    var v = (raw || '').replace(/[^\d+]/g, '');
    if (!v) return null;
    var cc = '', rest = v;
    if (v.charAt(0) === '+') {
      cc = v.slice(0, 3); rest = v.slice(3);
    } else if (v.indexOf('00') === 0) {
      cc = '+' + v.slice(2, 4); rest = v.slice(4);
    } else if (v.indexOf('0') === 0) {
      cc = '+20'; rest = v.slice(1);
    } else {
      cc = '+20'; rest = v;
    }
    var pref = rest.slice(0, 2), sub = rest.slice(2);
    if (rest.charAt(0) === '2' || rest.charAt(0) === '3') { pref = rest.slice(0, 1); sub = rest.slice(1); }
    return { cc: cc, prefix: pref, subscriber: sub };
  }

  function paintSplit(parts, animate) {
    if (!parts) { split.classList.remove('open');
      [chipCc, chipPre, chipSub].forEach(function (c) { c.classList.remove('in'); });
      return; }
    chipCc.querySelector('b').textContent = parts.cc || '—';
    chipPre.querySelector('b').textContent = parts.prefix || '—';
    chipSub.querySelector('b').textContent = parts.subscriber || '—';
    [chipCc, chipPre, chipSub].forEach(function (c, i) {
      if (animate) { c.classList.remove('in'); void c.offsetWidth;
        setTimeout(function () { c.classList.add('in'); }, 60 + i * 90); }
      else { c.classList.add('in'); }
    });
    if (animate) setTimeout(function () { split.classList.add('open'); }, 40);
  }

  numIn.addEventListener('input', function () {
    var g = guessSplit(numIn.value);
    if (g && numIn.value.replace(/\D/g, '').length >= 6) paintSplit(g, false);
    else paintSplit(null, false);
  });

  $('paste').addEventListener('click', async function () {
    try {
      var t = await navigator.clipboard.readText();
      if (t) { numIn.value = t.trim(); numIn.dispatchEvent(new Event('input')); msg.className = 'msg hidden'; }
    } catch (e) { numIn.focus(); showToast('مقدرتش أقرا الحافظة، الصق بإيدك.'); }
  });

  $('sample').addEventListener('click', function () {
    numIn.value = '01001234567';
    numIn.dispatchEvent(new Event('input'));
    form.dispatchEvent(new Event('submit'));
  });

  /* ---------- icons ---------- */
  function icon(kind) {
    var p = {
      globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 2.5 15.4 0 18M12 3c-2.5 2.6-2.5 15.4 0 18"/>',
      signal: '<path d="M4 20V10M10 20V5M16 20v-8M22 20V8"/>',
      sim: '<rect x="6" y="3" width="12" height="18" rx="3"/><path d="M9 8h6M9 12h6"/>',
      pin: '<path d="M12 21s7-5.5 7-11a7 7 0 1 0-14 0c0 5.5 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/>',
      hash: '<path d="M4 9h16M4 15h16M10 4l-2 16M16 4l-2 16"/>'
    }[kind] || '';
    return '<svg viewBox="0 0 24 24">' + p + '</svg>';
  }

  function card(kind, label, value, wide, delay) {
    return '<div class="fcard' + (wide ? ' wide' : '') + '" style="animation-delay:' + delay + 'ms">' +
      '<div class="k">' + icon(kind) + '<span>' + label + '</span></div>' +
      '<div class="v">' + value + '</div></div>';
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
    });
  }

  /* ---------- lookup ---------- */
  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    if (busy) return;
    var v = numIn.value.trim();
    if (!v) { msg.textContent = 'اكتب رقمك الأول.'; msg.className = 'msg'; return; }
    msg.className = 'msg hidden';
    busy = true;
    goBtn.disabled = true;
    goBtn.innerHTML = '<span class="spin"></span>بنتحقق…';
    empty.classList.add('hidden');
    result.classList.add('hidden');
    scan.classList.remove('hidden');
    scanNum.textContent = v;
    var t0 = Date.now();

    fetch('/api/check', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ number: v })
    }).then(function (r) { return r.json(); }).then(function (d) {
      var wait = Math.max(0, 950 - (Date.now() - t0));
      setTimeout(function () { finish(d); }, wait);
    }).catch(function () {
      scan.classList.add('hidden');
      busy = false; goBtn.disabled = false; goBtn.textContent = 'افحص الرقم';
      msg.textContent = 'مش عارف أوصل للسيرفر. جرّب تاني.';
      msg.className = 'msg';
      empty.classList.remove('hidden');
    });
  });

  function finish(d) {
    scan.classList.add('hidden');
    busy = false; goBtn.disabled = false; goBtn.textContent = 'افحص الرقم';
    if (!d.ok) {
      msg.textContent = d.error || 'حصلت مشكلة.';
      msg.className = 'msg';
      empty.classList.remove('hidden');
      paintSplit(null, false);
      return;
    }
    last = d;
    paintSplit(d.parts || guessSplit(numIn.value), true);

    numtitle.textContent = d.international;
    if (d.valid) {
      verdict.className = 'verdict';
      vico.textContent = '✓';
      verdictsub.textContent = 'الرقم مطابق لخطة الترقيم.';
    } else {
      verdict.className = 'verdict bad';
      vico.textContent = '!';
      verdictsub.textContent = 'الرقم مش مطابق لخطة الترقيم، غالبًا فيه غلطة.';
    }
    scanText.textContent = 'بندوّر في خطة الترقيم';

    var parts = d.parts || {};
    var html = '';
    html += card('globe', 'البلد', esc(d.country), false, 0);
    html += card('signal', 'الشبكة الأصلية', esc(d.carrier), false, 70);
    html += card('sim', 'نوع الخط', esc(d.type), false, 140);
    html += card('pin', 'المنطقة', esc(d.region || 'مش محددة في خطة الترقيم'), false, 210);
    html += card('hash', 'التقسيم', esc((parts.cc || '') + ' · ' + (parts.prefix || '') + ' · ' + (parts.subscriber || '')), true, 280);
    html += card('hash', 'بالصيغة الدولية', esc(d.international), false, 350);
    html += card('hash', 'بالصيغة المحلية', esc(d.national), false, 420);
    cards.innerHTML = html;

    if (d.note) { note.textContent = d.note; note.className = 'note'; }
    else { note.className = 'note hidden'; }

    result.classList.remove('hidden');
    renderBA();
    result.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  /* ---------- before / after ---------- */
  function renderBA() {
    if (!last) return;
    var after = showAfter;
    var items = [];
    items.push({ t: 'البلد والشبكة الأصلية ونوع الخط معروفين لأي حد من الرقم',
      st: 'مش بيتغير', cls: 'same' });
    items.push({ t: 'رقمك بيظهر في Truecaller و GetContact',
      st: (after || (plan.tc && plan.gc)) ? 'اتشال' : 'ظاهر',
      cls: (after || (plan.tc && plan.gc)) ? 'on' : 'off' });
    items.push({ t: 'حد يلاقيك بالرقم على واتساب وتليجرام',
      st: (after || (plan.wa && plan.tg)) ? 'مقفول' : 'ممكن',
      cls: (after || (plan.wa && plan.tg)) ? 'on' : 'off' });
    items.push({ t: 'حد يلاقيك بالرقم على فيسبوك وإنستجرام',
      st: (after || (plan.fb && plan.ig)) ? 'مقفول' : 'ممكن',
      cls: (after || (plan.fb && plan.ig)) ? 'on' : 'off' });
    balist.innerHTML = items.map(function (i) {
      return '<div class="baitem"><span>' + esc(i.t) + '</span><span class="st ' + i.cls + '">' + i.st + '</span></div>';
    }).join('');
  }

  segNow.addEventListener('click', function () {
    showAfter = false; segNow.classList.add('on'); segAfter.classList.remove('on'); renderBA();
  });
  segAfter.addEventListener('click', function () {
    showAfter = true; segAfter.classList.add('on'); segNow.classList.remove('on'); renderBA();
  });

  /* ---------- plan ---------- */
  function renderPlan() {
    planEl.innerHTML = STEPS.map(function (s, i) {
      var done = !!plan[s.id];
      return '<section class="step' + (done ? ' done' : '') + '" data-id="' + s.id + '">' +
        '<div class="top">' +
          '<div class="tick" role="checkbox" tabindex="0" aria-checked="' + (done ? 'true' : 'false') +
            '" aria-label="' + esc(s.hint) + '"><svg viewBox="0 0 24 24"><path d="M4 12.5l5.2 5L20 6.5"/></svg></div>' +
          '<h4>' + esc(s.name) + '</h4><span class="n">' + (i + 1) + '/' + STEPS.length + '</span>' +
        '</div>' +
        '<ol>' + s.steps.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ol>' +
        '<a href="' + s.link + '" target="_blank" rel="noopener">' + esc(s.linkText) + ' ↗</a>' +
      '</section>';
    }).join('');

    Array.prototype.forEach.call(planEl.querySelectorAll('.tick'), function (t) {
      t.addEventListener('click', function () { toggle(t); });
      t.addEventListener('keydown', function (e) { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); toggle(t); } });
    });
    updateRing();
  }

  function toggle(tickEl) {
    var step = tickEl.closest('.step');
    var id = step.getAttribute('data-id');
    plan[id] = !plan[id];
    savePlan(plan);
    step.classList.toggle('done', !!plan[id]);
    tickEl.setAttribute('aria-checked', plan[id] ? 'true' : 'false');
    updateRing();
    renderBA();
  }

  function updateRing() {
    var done = STEPS.filter(function (s) { return !!plan[s.id]; }).length;
    var C = 163.4;
    ringFg.style.strokeDashoffset = String(C - (C * done / STEPS.length));
    ringTxt.textContent = done + '/' + STEPS.length;
    planSub.textContent = done === 0 ? 'علّم على كل خطوة تخلّصها، والموقع بيفتكرها لك.'
      : (done === STEPS.length ? 'خلّصت كل الخطوات. تمام كده.' : 'خلّصت ' + done + ' من ' + STEPS.length + '. كمّل الباقي.');
  }

  $('resetBtn').addEventListener('click', function () {
    plan = {}; savePlan(plan); renderPlan(); renderBA(); showToast('مسحنا العلامات. ابدأ من جديد.');
  });

  /* ---------- copy / share ---------- */
  $('shareBtn').addEventListener('click', function () {
    var done = STEPS.filter(function (s) { return !!plan[s.id]; }).length;
    var lines = [];
    if (last) {
      lines.push('رقمي ' + last.international);
      lines.push('البلد: ' + last.country + ' | الشبكة الأصلية: ' + last.carrier + ' | نوع الخط: ' + last.type);
      if (last.region) lines.push('المنطقة: ' + last.region);
    } else {
      lines.push('خطة قفل الرقم');
    }
    lines.push('خطوات الحماية: ' + done + ' من ' + STEPS.length);
    lines.push('من موقع رقمك');
    var text = lines.join('\n');
    if (navigator.share) {
      navigator.share({ text: text }).catch(function () {});
      return;
    }
    if (navigator.clipboard) {
      navigator.clipboard.writeText(text).then(function () { showToast('اتنسخت. الصقها في أي مكان.'); },
        function () { showToast('مقدرتش أنسخ، علّم وانسخ بإيدك.'); });
    } else {
      showToast('المتصفح ده مش بيدعم النسخ.');
    }
  });

  renderPlan();
})();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "Raqmak/" + VERSION

    def _send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}")
        except Exception:
            return {}

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/healthz":
            self._send(200, b"ok", "text/plain; charset=utf-8")
        elif path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8")
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/check":
            data = self._body()
            self._json(check_number(data.get("number"), data.get("region") or "EG"))
        else:
            self._json({"error": "not found"}, 404)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main():
    port = DEFAULT_PORT
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    print("%s شغال على %s:%d" % (APP_NAME, host, port))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
