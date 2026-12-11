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

    out = {
        "ok": True,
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
  :root{--bg:#0a0f14;--card:#121a23;--line:#1f2b38;--txt:#e8eef5;--dim:#8b9aab;
    --green:#22c55e;--green2:#16a34a;--amber:#facc15;--red:#fca5a5}
  html,body{margin:0;padding:0;background:var(--bg);color:var(--txt)}
  body{font-family:"Segoe UI","Noto Sans Arabic","Noto Kufi Arabic",Tahoma,Arial,sans-serif;
    min-height:100vh;padding:18px 14px 40px;
    background:radial-gradient(900px 420px at 50% -140px, rgba(34,197,94,.16), transparent 70%), var(--bg)}
  .wrap{max-width:620px;margin:0 auto}
  header{text-align:center;padding:14px 0 18px}
  .logo{width:64px;height:64px;border-radius:20px;margin:0 auto 12px;
    background:linear-gradient(180deg,var(--green),var(--green2));display:flex;align-items:center;
    justify-content:center;font-size:30px;font-weight:900;color:#04170b;
    box-shadow:0 12px 30px rgba(34,197,94,.25)}
  h1{margin:0;font-size:26px;letter-spacing:-.5px}
  .sub{margin:6px 0 0;color:var(--dim);font-size:14px;line-height:1.7}
  form{display:block;margin-top:16px}
  .field{position:relative}
  input{width:100%;height:52px;padding:0 16px;border-radius:14px;border:1px solid var(--line);
    background:var(--card);color:var(--txt);font-size:17px;font-family:inherit;outline:none}
  input:focus{border-color:rgba(34,197,94,.5)}
  .go{display:flex;align-items:center;justify-content:center;width:100%;margin-top:12px;height:56px;
    border:0;border-radius:16px;background:linear-gradient(180deg,var(--green),var(--green2));
    color:#04170b;font-size:18px;font-weight:800;font-family:inherit;cursor:pointer;
    box-shadow:0 10px 24px rgba(34,197,94,.22)}
  .go:active{transform:translateY(1px)}
  .go[disabled]{opacity:.6;cursor:default}
  .msg{margin-top:14px;padding:13px 15px;border-radius:14px;font-size:14px;line-height:1.8;
    border:1px solid rgba(239,68,68,.35);background:rgba(239,68,68,.09);color:var(--red)}
  .card{margin-top:16px;background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px}
  .card h2{margin:0 0 4px;font-size:17px}
  .badge{display:inline-block;font-size:12px;font-weight:800;border-radius:8px;padding:3px 9px;
    background:rgba(34,197,94,.15);color:#86efac;border:1px solid rgba(34,197,94,.35)}
  .badge.bad{background:rgba(239,68,68,.12);color:#fca5a5;border-color:rgba(239,68,68,.35)}
  .rows{margin-top:12px;display:grid;gap:10px}
  .row{display:flex;justify-content:space-between;gap:12px;padding-bottom:10px;
    border-bottom:1px dashed var(--line);font-size:15px}
  .row:last-child{border-bottom:0;padding-bottom:0}
  .row b{color:var(--dim);font-weight:600;font-size:13.5px}
  .row span{text-align:left;direction:ltr;unicode-bidi:plaintext}
  .note{margin-top:12px;padding:11px 13px;border-radius:12px;font-size:13px;line-height:1.8;
    background:rgba(234,179,8,.10);border:1px solid rgba(234,179,8,.30);color:var(--amber)}
  h3{margin:26px 0 10px;font-size:16px;color:var(--dim)}
  .steps{margin:0;padding-inline-start:20px;font-size:14.5px;line-height:2}
  .steps li{margin-bottom:2px}
  .link{display:inline-flex;align-items:center;gap:6px;margin-top:12px;padding:11px 16px;
    border-radius:12px;background:rgba(34,197,94,.12);border:1px solid rgba(34,197,94,.35);
    color:#86efac;text-decoration:none;font-size:14px;font-weight:700}
  .link:active{transform:translateY(1px)}
  .plats{display:grid;gap:14px}
  .plat{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px}
  .plat h4{margin:0 0 10px;font-size:16px}
  .honest{margin-top:22px;padding:14px 15px;border-radius:16px;font-size:13.5px;line-height:1.9;
    background:rgba(56,189,248,.08);border:1px solid rgba(56,189,248,.28);color:#bae6fd}
  footer{margin-top:26px;text-align:center;color:var(--dim);font-size:12.5px;line-height:1.9}
  .hidden{display:none}
  .spin{width:18px;height:18px;border-radius:50%;border:2.5px solid rgba(4,23,11,.25);
    border-top-color:#04170b;animation:sp .7s linear infinite;margin-inline-end:8px}
  @keyframes sp{to{transform:rotate(360deg)}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="logo">؟</div>
    <h1>رقمك.</h1>
    <p class="sub">اكتب رقمك ونقولك هو تابع لإيه، وإزاي تشيله من مواقع الأرقام وتقفل الظهور بيه.</p>
  </header>

  <form id="form" autocomplete="off">
    <div class="field">
      <input id="num" type="tel" inputmode="tel" placeholder="01xxxxxxxxx أو +20xxxxxxxxxx" dir="ltr" spellcheck="false">
    </div>
    <button type="submit" class="go" id="go">افحص الرقم</button>
  </form>

  <div id="msg" class="msg hidden"></div>

  <section class="card hidden" id="result">
    <div><span id="badge" class="badge">رقم صحيح</span></div>
    <h2 id="numtitle" dir="ltr" style="margin-top:10px;text-align:right"></h2>
    <div class="rows" id="rows"></div>
    <div class="note hidden" id="note"></div>
  </section>

  <div class="honest">
    الموقع ده مش بيعرف صاحب الرقم ومش بيجيب اسم ولا حسابات سوشيال ولا بيانات مسرّبة.
    كل اللي بيقولك عليه هو حاجات خطة الترقيم العامة (البلد والشبكة ونوع الخط)، وبعدها خطوات
    إنك تشيل رقمك من مواقع الأرقام وتقفل الظهور بيه. مفيش أي حاجة بتتبعت لأي جهة.
  </div>

  <h3>١) شيل رقمك من مواقع الأرقام</h3>

  <section class="plat">
    <h4>Truecaller</h4>
    <ol class="steps">
      <li>افتح صفحة الإزالة الرسمية من اللينك اللي تحت.</li>
      <li>اكتب رقمك بالكود الدولي (مثال: ‎+201234567890) وكمّل التحقق بالكود اللي هيوصلك.</li>
      <li>بعد ما تتأكد، اضغط Unlist / Deactivate، والرقم بيتشال من البحث العام.</li>
      <li>لو عندك حساب، اقفله كمان من التطبيق: الإعدادات ← إعدادات الحساب ← إلغاء تنشيط الحساب.</li>
    </ol>
    <a class="link" href="https://www.truecaller.com/unlisting" target="_blank" rel="noopener">صفحة الإزالة الرسمية ↗</a>
  </section>

  <section class="plat">
    <h4>GetContact</h4>
    <ol class="steps">
      <li>افتح صفحة إدارة الخصوصية الرسمية من اللينك اللي تحت.</li>
      <li>سجّل دخولك بالرقم اللي عايز تشيله، واستقبل كود التحقق.</li>
      <li>من الصفحة اختار إلغاء تنشيط الحساب / حذف البيانات (Deactivate).</li>
      <li>وبعدها من التطبيق نفسه: الإعدادات ← حسابي ← إلغاء تنشيط الحساب، عشان يتشال من التطبيق كمان.</li>
    </ol>
    <a class="link" href="https://getcontact.com/manage" target="_blank" rel="noopener">صفحة إدارة الخصوصية ↗</a>
  </section>

  <h3>٢) اقفل إن حد يلاقيك برقمك</h3>

  <div class="plats">
    <section class="plat">
      <h4>واتساب</h4>
      <ol class="steps">
        <li>افتح واتساب ← الإعدادات ← الخصوصية.</li>
        <li>اضغط «رقم الهاتف» ← «من يمكنه رؤية رقم هاتفي».</li>
        <li>اختار «جهات الاتصال الخاصة بي» أو «لا أحد» بدل «الجميع».</li>
      </ol>
      <a class="link" href="https://faq.whatsapp.com/3307102709559968/?cms_platform=web" target="_blank" rel="noopener">شرح واتساب الرسمي ↗</a>
    </section>

    <section class="plat">
      <h4>تليجرام</h4>
      <ol class="steps">
        <li>افتح تليجرام ← الإعدادات ← الخصوصية والأمان.</li>
        <li>اضغط «رقم الهاتف» ← «من يمكنه رؤية رقم هاتفي» واختار «جهات الاتصال» أو «لا أحد».</li>
        <li>وفي نفس الصفحة: «من يمكنه إيجادي برقم هاتفي» ← «جهات الاتصال».</li>
      </ol>
      <a class="link" href="https://www.telegram.org/faq" target="_blank" rel="noopener">أسئلة تليجرام الشائعة ↗</a>
    </section>

    <section class="plat">
      <h4>فيسبوك</h4>
      <ol class="steps">
        <li>الإعدادات والخصوصية ← الإعدادات ← «الجمهور والظهور».</li>
        <li>«كيف يمكن للأشخاص إيجادك والتواصل معك» ← «رقم الهاتف».</li>
        <li>«من يمكنه استخدام رقم الهاتف الذي أضفته للعثور عليّ؟» ← «أنا فقط».</li>
        <li>ولو مش لاقي الاختيار، دوّر على كلمة «رقم الهاتف» في نفس صفحة الإعدادات.</li>
      </ol>
      <a class="link" href="https://www.facebook.com/settings?tab=privacy" target="_blank" rel="noopener">إعدادات الخصوصية ↗</a>
    </section>

    <section class="plat">
      <h4>إنستجرام</h4>
      <ol class="steps">
        <li>افتح إنستجرام ← الإعدادات ← الخصوصية.</li>
        <li>اضغط «مزامنة جهات الاتصال» واقفلها (Sync contacts off).</li>
        <li>وفي نفس الصفحة اقفل «اقتراحات الحسابات المشابهة» لو موجودة، عشان حسابك ميبقاش مقترح لحد عنده رقمك.</li>
      </ol>
      <a class="link" href="https://www.instagram.com/accounts/contact_sync/" target="_blank" rel="noopener">إعدادات مزامنة جهات الاتصال ↗</a>
    </section>
  </div>

  <footer>
    الحساب بيحصل على السيرفر من خطة الترقيم العامة، من غير أي API خارجي.<br>
    لو السيرفر كان نايم، أول فتح بياخد حوالي دقيقة.
  </footer>
</div>

<script>
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var form = $('form'), numIn = $('num'), goBtn = $('go'), msg = $('msg');
  var result = $('result'), badge = $('badge'), numtitle = $('numtitle'), rows = $('rows'), note = $('note');
  var busy = false;

  function showMsg(t) { msg.textContent = t; msg.className = 'msg'; }
  function hideMsg() { msg.className = 'msg hidden'; }
  function setBusy(b) {
    busy = b; goBtn.disabled = b;
    goBtn.innerHTML = b ? '<span class="spin"></span>بنتحقق…' : 'افحص الرقم';
  }
  function row(label, value) {
    if (!value) return '';
    return '<div class="row"><b>' + label + '</b><span>' + value + '</span></div>';
  }

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    if (busy) return;
    var v = numIn.value.trim();
    if (!v) { showMsg('اكتب رقمك الأول.'); return; }
    hideMsg(); setBusy(true);
    fetch('/api/check', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ number: v })
    }).then(function (r) { return r.json(); }).then(function (d) {
      setBusy(false);
      if (!d.ok) { result.classList.add('hidden'); showMsg(d.error || 'حصلت مشكلة.'); return; }
      numtitle.textContent = d.international;
      badge.textContent = d.valid ? 'رقم صحيح' : 'الرقم مش مظبوط';
      badge.className = 'badge' + (d.valid ? '' : ' bad');
      rows.innerHTML = [
        row('البلد', d.country),
        row('الشبكة / المشغّل', d.carrier),
        row('نوع الخط', d.type),
        row('المنطقة', d.region),
        row('بالصيغة الدولية', d.international),
        row('بالصيغة المحلية', d.national)
      ].join('');
      if (d.note) { note.textContent = d.note; note.className = 'note'; }
      else { note.className = 'note hidden'; }
      result.classList.remove('hidden');
      result.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }).catch(function () {
      setBusy(false); showMsg('مش عارف أوصل للسيرفر. جرّب تاني.');
    });
  });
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
