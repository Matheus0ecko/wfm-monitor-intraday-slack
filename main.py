"""Replay de um dia real de operação como se o monitor estivesse rodando ao vivo.

Uso:
  python main.py                         # escolhe o dia útil recente com maior desvio
  python main.py --dia 1999-12-05 --ate 14:00
  SLACK_WEBHOOK_URL=https://hooks.slack.com/... python main.py   # envia ao Slack

Previsto = média ponderada das 4 semanas anteriores (mesmo dia da semana).
Escalados = agentes que de fato atenderam no intervalo; SL = nível de serviço real.
"""
import argparse

import pandas as pd

DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

from monitor import build_message, evaluate, send_to_slack


def load(path: str) -> pd.DataFrame:
    g = pd.read_csv(path, parse_dates=["interval_start"])
    g["date"] = g.interval_start.dt.normalize()
    g["slot"] = g.interval_start.dt.strftime("%H:%M")
    return g


def forecast(g: pd.DataFrame, day: pd.Timestamp, weeks: int = 4) -> pd.Series:
    past = {day - pd.Timedelta(weeks=k): weeks + 1 - k for k in range(1, weeks + 1)}
    h = g[g.date.isin(past)].assign(w=lambda d: d.date.map(past))
    # intervalos sem ligação não aparecem na gold: divide pelo peso total, não só dos presentes
    return (h.offered * h.w).groupby(h.slot).sum() / sum(past.values())


def pick_day(g: pd.DataFrame) -> pd.Timestamp:
    """Dia útil (dom-qui) das últimas 8 semanas com maior desvio absoluto entre previsto e real."""
    days = [d for d in sorted(g.date.unique())[-56:] if pd.Timestamp(d).day_of_week in (6, 0, 1, 2, 3)]
    def dev(d):
        f = forecast(g, d)
        real = g[g.date == d].set_index("slot").offered.reindex(f.index, fill_value=0)
        return abs(real - f).sum() / max(f.sum(), 1)
    return max(days, key=dev)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data/demanda_intervalo.csv")
    p.add_argument("--dia", help="AAAA-MM-DD (padrão: dia com maior desvio)")
    p.add_argument("--ate", default="23:59", help="hora 'atual' do replay, HH:MM")
    args = p.parse_args()

    g = load(args.data)
    day = pd.Timestamp(args.dia) if args.dia else pick_day(g)
    real = g[(g.date == day) & (g.slot <= args.ate) & (g.agents_active > 0)].set_index("slot")
    fc = forecast(g, day).reindex(real.index).fillna(0)
    print(f"Replay de {day:%d/%m/%Y} ({DIAS[day.day_of_week]}) até {args.ate}: "
          f"{real.offered.sum():.0f} ligações reais x {fc.sum():.0f} previstas\n")

    statuses = evaluate(real.index, fc, real.offered, real.agents_active,
                        real.aht_s.fillna(real.aht_s.mean()), real.service_level)
    send_to_slack(build_message(statuses))


if __name__ == "__main__":
    main()
