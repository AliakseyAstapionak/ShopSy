from decimal import Decimal
from html import escape
from string import Template

from app.models import PaymentStatusEnum


PAGE = Template("""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Оплата заказа №$order_id</title>
<style>
  body { font-family: system-ui, sans-serif; background: #f4f5f7; margin: 0;
         display: flex; min-height: 100vh; align-items: center; justify-content: center; }
  .card { background: #fff; border-radius: 12px; padding: 32px; max-width: 360px; width: 100%;
          box-shadow: 0 2px 12px rgba(0, 0, 0, .08); text-align: center; }
  h1 { font-size: 20px; margin: 0 0 8px; }
  .amount { font-size: 32px; font-weight: 600; margin: 16px 0 24px; }
  button { width: 100%; padding: 14px; font-size: 16px; border: 0; border-radius: 8px;
           background: #2563eb; color: #fff; cursor: pointer; }
  button:disabled { background: #94a3b8; cursor: default; }
  #message { margin-top: 16px; min-height: 20px; }
  .ok { color: #15803d; }
  .err { color: #b91c1c; }
</style>
</head>
<body>
<div class="card">
  <h1>Заказ №$order_id</h1>
  $content
  <div id="message"></div>
</div>
$script
</body>
</html>
""")

PENDING_CONTENT = """<div class="amount">$amount $currency</div>
  <button id="pay">Оплатить</button>"""

# адрес confirm берём от текущего адреса страницы, поэтому префикс gateway (/payments) подхватывается сам
PAY_SCRIPT = """<script>
  var btn = document.getElementById('pay');
  var msg = document.getElementById('message');

  btn.addEventListener('click', function () {
    btn.disabled = true;               // защита от двойного клика на фронте
    msg.className = '';
    msg.textContent = 'Обработка...';

    var url = window.location.pathname.replace(/\\/+$/, '') + '/confirm';
    fetch(url, { method: 'POST' })
      .then(function (r) {
        return r.json().then(function (d) { return { ok: r.ok, status: r.status, data: d }; });
      })
      .then(function (res) {
        if (res.ok) {
          msg.className = 'ok';
          msg.textContent = res.data.message;
          btn.style.display = 'none';
        } else {
          msg.className = 'err';
          msg.textContent = res.data.detail || 'Ошибка';
          if (res.status === 409) { btn.style.display = 'none'; } else { btn.disabled = false; }
        }
      })
      .catch(function () {
        msg.className = 'err';
        msg.textContent = 'Ошибка сети, попробуйте ещё раз';
        btn.disabled = false;
      });
  });
</script>"""


def render_pay_page(
    order_id: int, amount: Decimal, currency: str, state: PaymentStatusEnum
) -> str:
    script = ""
    if state == PaymentStatusEnum.succeeded:
        content = '<p class="ok">Заказ уже оплачен</p>'
    elif state == PaymentStatusEnum.expired:
        content = '<p class="err">Время на оплату истекло</p>'
    else:
        content = Template(PENDING_CONTENT).substitute(
            amount=f"{amount:.2f}", currency=escape("Br" if currency == "BYN" else currency)
        )
        script = PAY_SCRIPT

    return PAGE.substitute(order_id=order_id, content=content, script=script)
