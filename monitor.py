"""Monitor intraday: previsto x realizado por intervalo, alerta de desvio e impacto financeiro."""
import json
import math
import os
import urllib.request
from dataclasses import dataclass

AHT_S = 240
INTERVAL_S = 1800
SL_TARGET = 0.80
TARGET_S = 20
DEVIATION_LIMIT = 0.15      # alerta acima de 15% de desvio de volume
AGENT_HOUR_COST = 32.0      # R$ por hora-agente (custo carregado)


def service_level(calls: float, agents: int, aht_s: float = AHT_S) -> float:
    traffic = calls * aht_s / INTERVAL_S
    if agents <= traffic:
        return 0.0
    b = 1.0
    for k in range(1, agents + 1):
        b = traffic * b / (k + traffic * b)
    c = agents * b / (agents - traffic * (1 - b))
    return 1 - c * math.exp(-(agents - traffic) * TARGET_S / aht_s)


def agents_required(calls: float, aht_s: float = AHT_S) -> int:
    if calls <= 0:
        return 0
    n = math.ceil(calls * aht_s / INTERVAL_S) or 1
    while service_level(calls, n, aht_s) < SL_TARGET:
        n += 1
    return n


@dataclass
class IntervalStatus:
    interval: str
    forecast: float
    actual: float
    scheduled: int
    required: int
    sl: float

    @property
    def deviation(self) -> float:
        return (self.actual - self.forecast) / self.forecast if self.forecast else 0.0

    @property
    def gap(self) -> int:
        """Positivo = faltam agentes; negativo = sobram."""
        return self.required - self.scheduled

    @property
    def alert(self) -> bool:
        return abs(self.deviation) > DEVIATION_LIMIT and (self.sl < SL_TARGET or self.gap < -2)


def evaluate(intervals, forecast, actual, scheduled, aht, sl_real) -> list[IntervalStatus]:
    """Um status por intervalo: agentes necessários pelo volume real x agentes que estavam operando."""
    return [IntervalStatus(i, f, a, int(s), agents_required(a, t), sl)
            for i, f, a, s, t, sl in zip(intervals, forecast, actual, scheduled, aht, sl_real)]


def financial_impact(statuses: list[IntervalStatus]) -> dict:
    hours = INTERVAL_S / 3600
    over = sum(max(0, -s.gap) for s in statuses) * hours
    under = sum(max(0, s.gap) for s in statuses) * hours
    return {"horas_ociosas": over, "custo_ocioso": over * AGENT_HOUR_COST, "horas_faltantes": under}


def _staffing(gap: int) -> str:
    if gap > 0:
        return f"faltam {gap} agentes"
    if gap < 0:
        return f"sobram {-gap} agentes"
    return "equipe no tamanho do Erlang C"


def build_message(statuses: list[IntervalStatus], top: int = 5) -> dict:
    """Resumo para o Slack: só os piores intervalos, para o alerta não virar ruído."""
    alerts = [s for s in statuses if s.alert]
    worst = sorted(alerts, key=lambda s: (-abs(s.gap), s.sl))[:top]
    impact = financial_impact(statuses)
    lines = [f"*{s.interval}* volume {s.deviation:+.0%} (prev {s.forecast:.0f} / real {s.actual:.0f}) "
             f"| SL {s.sl:.0%} | {_staffing(s.gap)}"
             for s in sorted(worst, key=lambda s: s.interval)]
    more = f"\n_+{len(alerts) - len(worst)} intervalo(s) com alerta menor_" if len(alerts) > len(worst) else ""
    text = (f":rotating_light: *WFM intraday* — {len(alerts)} intervalo(s) fora da curva; os {len(worst)} piores:\n"
            + "\n".join(lines) + more
            + f"\n_Acumulado do dia:_ {impact['horas_faltantes']:.1f} h-agente faltando, "
              f"{impact['horas_ociosas']:.1f} h ociosas (R$ {impact['custo_ocioso']:,.0f})")
    return {"text": text}


def send_to_slack(message: dict) -> None:
    """Envia via Incoming Webhook. Sem SLACK_WEBHOOK_URL, só imprime (modo dry-run)."""
    url = os.environ.get("SLACK_WEBHOOK_URL")
    if not url:
        print("[dry-run] defina SLACK_WEBHOOK_URL para enviar ao Slack:\n")
        print(message["text"])
        return
    req = urllib.request.Request(url, data=json.dumps(message).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Slack respondeu {resp.status}")
