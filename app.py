import os, time, threading, requests
from datetime import datetime
from flask import Flask, render_template_string

app = Flask(__name__)

API_KEY = os.environ.get("ALPACA_KEY", "").strip()
API_SECRET = os.environ.get("ALPACA_SECRET", "").strip()
BASE_URL = "https://paper-api.alpaca.markets"
DATA_URL = "https://data.alpaca.markets"


HEADERS = {
    "APCA-API-KEY-ID": API_KEY,
    "APCA-API-SECRET-KEY": API_SECRET
}

estado = {
    "status": "Iniciando agentes...",
    "equity": 100000.0,
    "cash": 100000.0,
    "pnl_dia": 0.0,
    "mercado_aberto": False,
    "ultimo_ciclo": "-",
    "agentes": {
        "SPY": {"nome": "Agente 1 - S&P 500", "papel": "Nucleo USA", "preco": 0.0, "acao": "Aguardando", "pos": 0},
        "QQQ": {"nome": "Agente 2 - Nasdaq Tech", "papel": "Impulso Tech", "preco": 0.0, "acao": "Aguardando", "pos": 0},
        "GLD": {"nome": "Agente 3 - Ouro", "papel": "Escudo Protecao", "preco": 0.0, "acao": "Aguardando", "pos": 0},
    },
    "logs": []
}

def registrar(msg):
    hora = datetime.utcnow().strftime("%H:%M:%S UTC")
    estado["logs"].insert(0, f"[{hora}] {msg}")
    estado["logs"] = estado["logs"][:12]

def ciclo_agentes():
    while True:
        try:
            r_acc = requests.get(f"{BASE_URL}/v2/account", headers=HEADERS, timeout=10)
            if r_acc.status_code != 200:
                estado["status"] = f"Erro API ({r_acc.status_code}) - Verifique chaves"
                time.sleep(30)
                continue

            acc = r_acc.json()
            equity = float(acc.get("equity", 100000))
            last_eq = float(acc.get("last_equity", equity))
            pnl = equity - last_eq
            estado["equity"] = equity
            estado["cash"] = float(acc.get("cash", 0))
            estado["pnl_dia"] = pnl

            r_clk = requests.get(f"{BASE_URL}/v2/clock", headers=HEADERS, timeout=10).json()
            aberto = bool(r_clk.get("is_open", False))
            estado["mercado_aberto"] = aberto

            if pnl <= -750.0:
                estado["status"] = "TRAVA DE RISCO ATIVADA (Perda diaria atingida)"
                registrar("Agente 4 (CEO): Bloqueou novas compras por limite de perda diaria.")
                time.sleep(60)
                continue

            pos_map = {}
            r_pos = requests.get(f"{BASE_URL}/v2/positions", headers=HEADERS, timeout=10)
            if r_pos.status_code == 200:
                for p in r_pos.json():
                    pos_map[p["symbol"]] = float(p["qty"])

            for sym in ["SPY", "QQQ", "GLD"]:
                estado["agentes"][sym]["pos"] = pos_map.get(sym, 0)
                r_bar = requests.get(
                    f"{DATA_URL}/v2/stocks/{sym}/bars?timeframe=15Min&limit=6&feed=iex",
                    headers=HEADERS, timeout=10
                )
                if r_bar.status_code == 200 and r_bar.json().get("bars"):
                    bars = r_bar.json()["bars"]
                    preco_atual = float(bars[-1]["c"])
                    media = sum(float(b["c"]) for b in bars) / len(bars)
                    estado["agentes"][sym]["preco"] = preco_atual

                    if not aberto:
                        estado["agentes"][sym]["acao"] = "Pregao fechado (abre Seg 15h30 ES)"
                        continue

                    qty_atual = pos_map.get(sym, 0)
                    if preco_atual < media * 0.9975 and qty_atual == 0:
                        ord_data = {"symbol": sym, "notional": "2000", "side": "buy", "type": "market", "time_in_force": "day"}
                        ro = requests.post(f"{BASE_URL}/v2/orders", json=ord_data, headers=HEADERS, timeout=10)
                        if ro.status_code in (200, 201):
                            estado["agentes"][sym]["acao"] = "COMPRA EXECUTADA ($2.000)"
                            registrar(f"{sym}: Comprou $2.000 a ${preco_atual:.2f}")
                    elif preco_atual > media * 1.0035 and qty_atual > 0:
                        ro = requests.delete(f"{BASE_URL}/v2/positions/{sym}", headers=HEADERS, timeout=10)
                        if ro.status_code in (200, 204):
                            estado["agentes"][sym]["acao"] = "LUCRO REALIZADO (Venda)"
                            registrar(f"{sym}: Encerrou posicao com lucro a ${preco_atual:.2f}")
                    else:
                        estado["agentes"][sym]["acao"] = "Monitorando preco"

            estado["status"] = "ONLINE - Agentes Conectados a Bolsa EUA"
            estado["ultimo_ciclo"] = datetime.utcnow().strftime("%H:%M:%S UTC")
        except Exception as e:
            estado["status"] = f"Reconectando: {str(e)[:40]}"
        time.sleep(30)

HTML = """
<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="20">
<title>Escritorio EUA - Alpaca Lab</title>
<style>
body{font-family:sans-serif;background:#0f172a;color:#f8fafc;padding:16px;margin:0}
.card{background:#1e293b;border-radius:12px;padding:16px;margin-bottom:12px;border:1px solid #334155}
.ok{color:#22c55e;font-weight:bold} .warn{color:#facc15;font-weight:bold}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.val{font-size:20px;font-weight:bold;margin-top:4px}
small{color:#94a3b8}
</style>
</head>
<body>
<h2>Escritorio de Agentes EUA (Lab)</h2>
<div class="card">
  <div class="{{ 'ok' if 'ONLINE' in e.status else 'warn' }}">{{ e.status }}</div>
  <small>Ultima leitura: {{ e.ultimo_ciclo }} | Mercado EUA: {{ 'ABERTO' if e.mercado_aberto else 'FECHADO (Abre Seg 15h30 ES)' }}</small>
  <div class="grid" style="margin-top:12px">
    <div><small>Patrimonio Simulado</small><div class="val">${{ "%.2f"|format(e.equity) }}</div></div>
    <div><small>Resultado do Dia</small><div class="val" style="color:{{ '#22c55e' if e.pnl_dia>=0 else '#ef4444' }}">${{ "%.2f"|format(e.pnl_dia) }}</div></div>
  </div>
</div>
{% for sym, a in e.agentes.items() %}
<div class="card">
  <strong>{{ a.nome }} ({{ sym }})</strong> <small>• {{ a.papel }}</small><br>
  <div style="margin-top:6px">Preco: <b>${{ "%.2f"|format(a.preco) }}</b> | Posicao: <b>{{ "%.4f"|format(a.pos) }}</b></div>
  <div class="warn" style="margin-top:4px">{{ a.acao }}</div>
</div>
{% endfor %}
<div class="card">
  <strong>Agente 4 - Gestor de Risco (CEO)</strong><br>
  <small>Trava diaria ativa: -$750.00 | Caixa livre: ${{ "%.2f"|format(e.cash) }}</small>
</div>
<div class="card">
  <strong>Diario de Operacoes</strong><br>
  {% for l in e.logs %}<div style="font-size:12px;color:#cbd5e1;margin-top:4px">{{ l }}</div>{% else %}<small>Nenhuma ordem executada ainda.</small>{% endfor %}
</div>
</body>
</html>
"""
iniciado = False
@app.route("/")
def home():
    global iniciado
    if not iniciado:
        iniciado = True
        threading.Thread(target=ciclo_agentes, daemon=True).start()
    return render_template_string(HTML, e=estado)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
