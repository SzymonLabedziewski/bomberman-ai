"""Analiza wyników: przedziały ufności Wilsona, wykresy, `summary.json` (ekran wyników w Godocie)
i `tables.md` (tabele do sprawozdania, porównania wariantów bez/z ruchomymi przeszkodami,
zużycie zasobów CPU/RAM/czas oraz analiza Break-Even)."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from bomberman.config import PROJECT_ROOT  # noqa: E402
from bomberman.experiments.runner import RESULTS_DIR  # noqa: E402

BOT_ORDER = ["Random", "RandomSafe", "Planner", "MonteCarlo", "Q-Learning (AI)"]
VARIANT_ORDER = [
    "bez fizyki",
    "bez fizyki + przeszkody",
    "z fizyką",
    "z fizyką + przeszkody",
]
E6_VARIANT_ORDER = VARIANT_ORDER
COLORS = {"win": "#4caf50", "draw": "#9e9e9e", "loss": "#e57373"}
ASSUMED_CPU_WATTS = 15.0

TOURNAMENT_SPECS = (
    ("E1", "bez fizyki (bez przeszkód)", "bez fizyki"),
    ("E1_obs", "bez fizyki + ruchome przeszkody", "bez fizyki + przeszkody"),
    ("E2", "z fizyką (kopanie + odrzut, bez przeszkód)", "z fizyką"),
    ("E2_obs", "z fizyką (kopanie + odrzut) + ruchome przeszkody", "z fizyką + przeszkody"),
)


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float, float]:
    """Odsetek k/n z 95% przedziałem ufności Wilsona."""
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    center = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return p, max(0.0, (center - margin) / d), min(1.0, (center + margin) / d)


def _ordered(labels) -> list[str]:
    labels = list(labels)
    return sorted(labels, key=lambda b: (BOT_ORDER.index(b) if b in BOT_ORDER else len(BOT_ORDER), b))


def aggregate_matches(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Metryki dla grup wierszy (gra, gracz)."""
    rows = []
    for key, g in df.groupby(keys, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        n = len(g)
        wins, draws, losses = (g["result"] == "win").sum(), (g["result"] == "draw").sum(), (g["result"] == "loss").sum()
        win, win_lo, win_hi = wilson(wins, n)
        loss, loss_lo, loss_hi = wilson(losses, n)
        esc, esc_lo, esc_hi = wilson(g["escapable_success"].sum(), g["escapable_episodes"].sum())
        hopeless = g["escape_episodes"].sum() - g["escapable_episodes"].sum()
        hopeless_ok = g["escape_success"].sum() - g["escapable_success"].sum()
        deaths = g["died"].sum()
        dec_mean = g["decision_ms_mean"].mean()
        dec_sum = g["decision_ms_sum"].mean() if "decision_ms_sum" in g else (dec_mean * g["ticks"].mean())
        cpu_mean = g["cpu_ms_mean"].mean() if "cpu_ms_mean" in g else dec_mean
        cpu_sum = g["cpu_ms_sum"].mean() if "cpu_ms_sum" in g else dec_sum
        ops_mean = g["ops_mean"].mean() if "ops_mean" in g else 0.0
        ops_sum = g["ops_sum"].mean() if "ops_sum" in g else (ops_mean * g["ticks"].mean())
        rss_mean = g["rss_kb_mean"].mean() if "rss_kb_mean" in g else 0.0
        rss_max = g["rss_kb_max"].max() if "rss_kb_max" in g else rss_mean
        energy_mwh_game = (cpu_sum / 1000.0) / 3600.0 * ASSUMED_CPU_WATTS * 1000.0
        rows.append({
            **dict(zip(keys, key)),
            "games": n, "wins": int(wins), "draws": int(draws), "losses": int(losses),
            "win_rate": win, "win_lo": win_lo, "win_hi": win_hi,
            "draw_rate": draws / n, "loss_rate": loss, "loss_lo": loss_lo, "loss_hi": loss_hi,
            "suicides_per_100": 100 * g["suicides"].sum() / max(1, g["ticks"].sum()),
            "suicides_per_game": g["suicides"].mean(),
            "self_kill_rate": g["self_kill"].mean(),
            "escape_rate": esc, "escape_lo": esc_lo, "escape_hi": esc_hi,
            "escapable_episodes": int(g["escapable_episodes"].sum()),
            "hopeless_episodes": int(hopeless), "hopeless_survived": int(hopeless_ok),
            "escape_ticks": g["escape_ticks_sum"].sum() / max(1, g["escape_success"].sum()),
            "decision_ms": dec_mean,
            "decision_ms_max": g["decision_ms_max"].max(),
            "decision_ms_sum": dec_sum,
            "cpu_ms_mean": cpu_mean,
            "cpu_ms_sum": cpu_sum,
            "energy_mwh_game": energy_mwh_game,
            "ops_mean": ops_mean,
            "ops_sum": ops_sum,
            "rss_kb_mean": rss_mean,
            "rss_kb_max": rss_max,
            "family": g["family"].mode().iloc[0] if "family" in g and len(g["family"].dropna()) else "",
            "ticks": g["ticks"].mean(), "kicks_per_game": g["kicks"].mean(),
            "bombs_per_game": g["bombs_placed"].mean(),
            "deaths": int(deaths), "physics_death_share": g["death_physics"].sum() / deaths if deaths else 0.0,
        })
    return pd.DataFrame(rows)


def aggregate_escape(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (variant, bot), g in df.groupby(["variant", "bot"], sort=False):
        rate, lo, hi = wilson(g["success"].sum(), len(g))
        e = g[g["escapable"] == 1]
        e_rate, e_lo, e_hi = wilson(e["success"].sum(), len(e))
        ok = g[g["success"] == 1]
        rows.append({"variant": variant, "bot": bot, "scenarios": len(g), "success_rate": rate,
                     "success_lo": lo, "success_hi": hi, "escapable": len(e), "escapable_rate": e_rate,
                     "escapable_lo": e_lo, "escapable_hi": e_hi,
                     "hopeless": len(g) - len(e), "hopeless_survived": int(g[g["escapable"] == 0]["success"].sum()),
                     "ticks_to_safety": ok["ticks"].mean() if len(ok) else 0.0})
    return pd.DataFrame(rows)


# --- wykresy ---

def _chart(cid: str, title: str, ylabel: str, labels: list[str], series: list[dict[str, Any]],
           percent: bool = True) -> dict[str, Any]:
    return {"id": cid, "title": title, "ylabel": ylabel, "labels": labels, "series": series, "percent": percent}


def _series(name: str, values, lo=None, hi=None) -> dict[str, Any]:
    s = {"name": name, "values": [round(float(v), 4) for v in values]}
    if lo is not None:
        s["ci_low"] = [round(float(v), 4) for v in lo]
        s["ci_high"] = [round(float(v), 4) for v in hi]
    return s


def _plot_grouped(chart: dict[str, Any], path: Path) -> None:
    labels, series = chart["labels"], chart["series"]
    fig, ax = plt.subplots(figsize=(max(6.8, 1.45 * len(labels) + 2.2), 4.5))
    width = 0.82 / max(1, len(series))
    scale = 100 if chart["percent"] else 1
    for i, s in enumerate(series):
        xs = [j + (i - (len(series) - 1) / 2) * width for j in range(len(labels))]
        vals = [v * scale for v in s["values"]]
        err = None
        if "ci_low" in s:
            err = [[max(0.0, (v - lo) * scale) for v, lo in zip(s["values"], s["ci_low"])],
                   [max(0.0, (hi - v) * scale) for v, hi in zip(s["values"], s["ci_high"])]]
        ax.bar(xs, vals, width, yerr=err, capsize=3, label=s["name"])
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=15 if len(labels) > 4 else 0, ha="right" if len(labels) > 4 else "center")
    ax.set_ylabel(chart["ylabel"])
    ax.set_title(chart["title"])
    if chart["percent"]:
        ax.set_ylim(0, 120 if len(series) > 1 else 105)
    if len(series) > 1:
        ax.legend(loc="upper center", ncol=min(len(series), 4), fontsize=8.5, framealpha=0.95)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _plot_matchups(agg: pd.DataFrame, title: str, path: Path) -> dict[str, Any]:
    """Wygrane / remisy / porażki pierwszego bota z pary, para po parze (słupki skumulowane)."""
    pairs = []
    for matchup, g in agg.groupby("matchup", sort=False):
        first = matchup.split(" vs ")[0]
        r = g[g["bot"] == first].iloc[0]
        pairs.append((matchup, r["win_rate"], r["draw_rate"], r["loss_rate"]))
    fig, ax = plt.subplots(figsize=(8.6, 0.55 * len(pairs) + 1.6))
    for i, (label, w, d, l) in enumerate(pairs):
        ax.barh(i, w * 100, color=COLORS["win"])
        ax.barh(i, d * 100, left=w * 100, color=COLORS["draw"])
        ax.barh(i, l * 100, left=(w + d) * 100, color=COLORS["loss"])
    ax.set_yticks(range(len(pairs)))
    ax.set_yticklabels([p[0] for p in pairs])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("% gier (zielony: wygrywa pierwszy bot, szary: remis, czerwony: wygrywa drugi)")
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return _chart(path.stem, title, "% gier", [p[0] for p in pairs],
                  [_series("wygrana pierwszego", [p[1] for p in pairs]), _series("remis", [p[2] for p in pairs]),
                   _series("wygrana drugiego", [p[3] for p in pairs])])


def _sort_kd(agg: pd.DataFrame) -> pd.DataFrame:
    """Warianty E4 w kolejności liczbowej (K, potem D), a nie alfabetycznej."""
    agg = agg.copy()
    agg["K"] = agg["variant"].str.extract(r"K=(\d+)", expand=False).astype(int)
    agg["D"] = agg["variant"].str.extract(r"D=(\d+)", expand=False).astype(int)
    return agg.sort_values(["K", "D"]).reset_index(drop=True)


def _plot_e4(agg: pd.DataFrame, path: Path) -> list[dict[str, Any]]:
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for d, g in agg.sort_values("K").groupby("D"):
        axes[0].plot(g["K"], g["loss_rate"] * 100, marker="o", label=f"D={d}")
        axes[1].plot(g["K"], g["suicides_per_100"], marker="o", label=f"D={d}")
        axes[2].plot(g["K"], g["decision_ms"], marker="o", label=f"D={d}")
    titles = ["Porażki Monte Carlo [%]", "Ruchy samobójcze na 100 ticków", "Czas decyzji [ms]"]
    for ax, t in zip(axes, titles):
        ax.set_xscale("log")
        ax.set_xticks([10, 30, 100])
        ax.set_xticklabels(["10", "30", "100"])
        ax.set_xlabel("liczba symulacji K")
        ax.set_title(t)
        ax.grid(alpha=0.3)
        ax.legend()
    axes[2].set_yscale("log")
    fig.suptitle("E4: Monte Carlo przeciw Plannerowi, kompromis jakość / czas")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    labels = list(agg["variant"])
    return [
        _chart("E4_outcomes", "E4: wyniki Monte Carlo przeciw Plannerowi", "% gier", labels,
               [_series("wygrane MC", agg["win_rate"], agg["win_lo"], agg["win_hi"]),
                _series("porażki MC", agg["loss_rate"], agg["loss_lo"], agg["loss_hi"])]),
        _chart("E4_time", "E4: czas decyzji Monte Carlo", "ms", labels,
               [_series("czas decyzji [ms]", agg["decision_ms"])], percent=False),
    ]


def _load_training_costs(results_dir: Path) -> dict[str, Any]:
    """Wczytuje koszty treningu modeli docelowych (`q_pure*.train.meta.json`) oraz ledger historyczny."""
    models_dir = PROJECT_ROOT / "bomberman" / "ai" / "models"
    no_phys_meta_path = models_dir / "q_pure.train.meta.json"
    phys_meta_path = models_dir / "q_pure_physics.train.meta.json"
    ledger_path = results_dir / "ai_cost_ledger.json"
    if not ledger_path.exists():
        ledger_path = RESULTS_DIR / "ai_cost_ledger.json"

    out: dict[str, Any] = {
        "q_pure": {},
        "q_pure_physics": {},
        "active_models_energy_wh": 0.0,
        "active_models_wall_s": 0.0,
        "active_models_cpu_s": 0.0,
        "active_models_episodes": 0,
        "ledger_total_energy_wh": 0.0,
        "ledger_total_wall_s": 0.0,
        "ledger_total_cpu_s": 0.0,
        "ledger_total_episodes": 0,
        "model_files_kb": {},
    }
    for key, p in (("q_pure", no_phys_meta_path), ("q_pure_physics", phys_meta_path)):
        if p.exists():
            try:
                m = json.loads(p.read_text(encoding="utf-8"))
                out[key] = m
                out["active_models_energy_wh"] += float(m.get("energy_wh_est", 0.0))
                out["active_models_wall_s"] += float(m.get("wall_seconds", 0.0))
                out["active_models_cpu_s"] += float(m.get("cpu_seconds_est", 0.0))
                out["active_models_episodes"] += int(m.get("episodes", 0))
            except Exception:
                pass
        json_file = models_dir / f"{key}.json"
        if json_file.exists():
            out["model_files_kb"][key] = round(json_file.stat().st_size / 1024.0, 1)

    if ledger_path.exists():
        try:
            led = json.loads(ledger_path.read_text(encoding="utf-8"))
            out["ledger_total_energy_wh"] = float(led.get("total_energy_wh_est", 0.0))
            out["ledger_total_wall_s"] = float(led.get("total_wall_seconds", 0.0))
            out["ledger_total_cpu_s"] = float(led.get("total_cpu_seconds_est", 0.0))
            out["ledger_total_episodes"] = int(led.get("total_episodes", 0))
        except Exception:
            pass
    return out


def _plot_efficiency_and_breakeven(both: pd.DataFrame, train_info: dict[str, Any], path: Path) -> dict[str, Any]:
    """3-panelowy wykres: skuteczność vs czas ruchu, CPU/grę oraz próg opłacalności (Break-Even) z człowiekiem."""
    overall = both.groupby("bot", as_index=False).agg({
        "games": "sum",
        "wins": "sum",
        "draws": "sum",
        "losses": "sum",
        "decision_ms": "mean",
        "decision_ms_max": "max",
        "decision_ms_sum": "mean",
        "cpu_ms_mean": "mean",
        "cpu_ms_sum": "mean",
        "energy_mwh_game": "mean",
        "ops_mean": "mean",
        "ops_sum": "mean",
        "rss_kb_mean": "mean",
    })
    overall["win_rate"] = overall["wins"] / overall["games"].clip(lower=1)
    labels = _ordered(overall["bot"].unique())
    overall = overall.set_index("bot").reindex(labels).reset_index()

    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.6))

    ax0 = axes[0]
    for _, r in overall.iterrows():
        x = max(0.005, float(r["decision_ms"]))
        y = float(r["win_rate"]) * 100.0
        ax0.scatter(x, y, s=95, zorder=3, label=r["bot"])
        ax0.annotate(r["bot"], (x, y), textcoords="offset points", xytext=(6, 5), fontsize=8.5)
    ax0.set_xscale("log")
    ax0.set_xlabel("Średni czas decyzji na ruch [ms, skala log]")
    ax0.set_ylabel("Odsetek zwycięstw ogółem [%]")
    ax0.set_title("Skuteczność vs czas ruchu")
    ax0.set_ylim(0, 100)
    ax0.grid(alpha=0.3)

    ax1 = axes[1]
    vals_cpu = [max(0.1, float(v)) for v in overall["cpu_ms_sum"]]
    bars = ax1.bar(range(len(labels)), vals_cpu, color="#42a5f5")
    ax1.set_yscale("log")
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, rotation=18, ha="right")
    ax1.set_ylabel("Czas CPU na 1 grę [ms, skala log]")
    ax1.set_title("Obciążenie procesora na 1 rozgrywkę")
    ax1.grid(axis="y", alpha=0.3)
    for b, v in zip(bars, vals_cpu):
        ax1.text(b.get_x() + b.get_width() / 2, v * 1.12, f"{v:.0f} ms",
                 ha="center", va="bottom", fontsize=8)

    ax2 = axes[2]
    mc_mwh = float(overall.loc[overall["bot"] == "MonteCarlo", "energy_mwh_game"].iloc[0]) \
        if "MonteCarlo" in overall["bot"].values else 0.04
    pl_mwh = float(overall.loc[overall["bot"] == "Planner", "energy_mwh_game"].iloc[0]) \
        if "Planner" in overall["bot"].values else 0.001
    ql_mwh = float(overall.loc[overall["bot"] == "Q-Learning (AI)", "energy_mwh_game"].iloc[0]) \
        if "Q-Learning (AI)" in overall["bot"].values else 0.0008

    active_wh = float(train_info.get("active_models_energy_wh") or 7.74)
    max_games = 300_000
    if mc_mwh > ql_mwh and active_wh > 0:
        be_games = int((active_wh * 1000.0) / (mc_mwh - ql_mwh))
        max_games = max(10_000, int(be_games * 1.6))
    xs = [0, max_games // 4, max_games // 2, (3 * max_games) // 4, max_games]
    ax2.plot(xs, [n * mc_mwh / 1000.0 for n in xs], label="MonteCarlo (0 Wh start + gra)", linewidth=2)
    ax2.plot(xs, [n * pl_mwh / 1000.0 for n in xs], label="Planner (0 Wh start + gra)", linewidth=2)
    ax2.plot(xs, [active_wh + n * ql_mwh / 1000.0 for n in xs],
             label=f"Q-Learning ({active_wh:.1f} Wh trening + gra)", linewidth=2, linestyle="--")
    if mc_mwh > ql_mwh and active_wh > 0:
        be_n = (active_wh * 1000.0) / (mc_mwh - ql_mwh)
        be_y = active_wh + be_n * ql_mwh / 1000.0
        ax2.scatter([be_n], [be_y], color="red", zorder=5)
        ax2.annotate(f"Break-even:\n~{int(round(be_n)):,} gier".replace(",", " "),
                     (be_n, be_y), textcoords="offset points", xytext=(-55, -28), fontsize=8.5,
                     arrowprops={"arrowstyle": "->", "color": "red"})
    ax2.set_xlabel("Liczba rozegranych rund z człowiekiem")
    ax2.set_ylabel("Skumulowana energia [Wh]")
    ax2.set_title("Koszt środowiskowy: AI vs algorytmy")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)

    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)

    return _chart(
        "bot_efficiency_cost",
        "Porównanie zasobów: czas CPU na grę [ms] i czas decyzji [ms]",
        "ms",
        labels,
        [
            _series("decyzja śr. [ms]", overall["decision_ms"]),
            _series("CPU na grę [s]", [v / 1000.0 for v in overall["cpu_ms_sum"]]),
        ],
        percent=False,
    )


def _compare_obstacles_pair(
    base_bots: pd.DataFrame,
    obs_bots: pd.DataFrame,
    base_label: str,
    obs_label: str,
    prefix: str,
    title_prefix: str,
    plots: Path,
) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    """Tworzy wykresy i tabelę porównawczą: wariant bez przeszkód vs wariant z ruchomymi przeszkodami."""
    labels = _ordered(set(base_bots["bot"]).union(set(obs_bots["bot"])))
    b_idx = base_bots.set_index("bot").reindex(labels).fillna(0)
    o_idx = obs_bots.set_index("bot").reindex(labels).fillna(0)

    # 1. Wykres skuteczności (win_rate, escape_rate)
    ch_win = _chart(
        f"{prefix}_winrate",
        f"{title_prefix}: odsetek zwycięstw (bez przeszkód vs ruchome przeszkody)",
        "% gier",
        labels,
        [
            _series(base_label, b_idx["win_rate"], b_idx["win_lo"], b_idx["win_hi"]),
            _series(obs_label, o_idx["win_rate"], o_idx["win_lo"], o_idx["win_hi"]),
        ],
        percent=True,
    )
    _plot_grouped(ch_win, plots / f"{prefix}_winrate.png")

    # 2. Wykres ucieczek i samobójstw
    ch_esc = _chart(
        f"{prefix}_escape",
        f"{title_prefix}: skuteczność ucieczki (bez przeszkód vs ruchome przeszkody)",
        "% epizodów",
        labels,
        [
            _series(base_label, b_idx["escape_rate"], b_idx["escape_lo"], b_idx["escape_hi"]),
            _series(obs_label, o_idx["escape_rate"], o_idx["escape_lo"], o_idx["escape_hi"]),
        ],
        percent=True,
    )
    _plot_grouped(ch_esc, plots / f"{prefix}_escape.png")

    # 3. Wykres zasobów (czas decyzji w ms)
    ch_cost = _chart(
        f"{prefix}_cost",
        f"{title_prefix}: średni czas decyzji [ms] (bez przeszkód vs ruchome przeszkody)",
        "ms",
        labels,
        [
            _series(f"{base_label} [ms]", b_idx["decision_ms"]),
            _series(f"{obs_label} [ms]", o_idx["decision_ms"]),
        ],
        percent=False,
    )
    _plot_grouped(ch_cost, plots / f"{prefix}_cost.png")

    # Tabela różnic (delta)
    comp_rows = []
    for bot in labels:
        rb = b_idx.loc[bot]
        ro = o_idx.loc[bot]
        comp_rows.append({
            "bot": bot,
            "wr_no_obs": float(rb["win_rate"]),
            "wr_obs": float(ro["win_rate"]),
            "wr_diff_pp": round((float(ro["win_rate"]) - float(rb["win_rate"])) * 100.0, 2),
            "esc_no_obs": float(rb["escape_rate"]),
            "esc_obs": float(ro["escape_rate"]),
            "suic_no_obs": float(rb["suicides_per_100"]),
            "suic_obs": float(ro["suicides_per_100"]),
            "ms_no_obs": float(rb["decision_ms"]),
            "ms_obs": float(ro["decision_ms"]),
            "cpu_game_no_obs": float(rb["cpu_ms_sum"]),
            "cpu_game_obs": float(ro["cpu_ms_sum"]),
            "ops_no_obs": float(rb["ops_mean"]),
            "ops_obs": float(ro["ops_mean"]),
            "ram_no_obs": float(rb["rss_kb_mean"]),
            "ram_obs": float(ro["rss_kb_mean"]),
        })
    return [ch_win, ch_esc, ch_cost], pd.DataFrame(comp_rows)


# --- główna funkcja ---

def analyze(results_dir: Path = RESULTS_DIR) -> dict[str, Any]:
    plots = results_dir / "plots"
    plots.mkdir(parents=True, exist_ok=True)
    charts: list[dict[str, Any]] = []
    tables: dict[str, list[dict[str, Any]]] = {}
    md: list[str] = ["# Wyniki eksperymentów i analiza zasobów", ""]

    def load(name: str) -> pd.DataFrame | None:
        path = results_dir / f"{name}.csv"
        return pd.read_csv(path) if path.exists() else None

    per_bot: list[pd.DataFrame] = []
    bots_by_exp: dict[str, pd.DataFrame] = {}
    tournament_frames: list[pd.DataFrame] = []

    for name, title, short_var in TOURNAMENT_SPECS:
        df = load(name)
        if df is None:
            continue
        df = df.copy()
        df["variant"] = short_var
        tournament_frames.append(df)
        pairs = aggregate_matches(df, ["matchup", "bot"])
        charts.append(_plot_matchups(pairs, f"{name}: {title} — wyniki par", plots / f"{name}_matchups.png"))
        bots = aggregate_matches(df, ["bot"])
        bots["experiment"] = name
        bots["variant"] = short_var
        per_bot.append(bots)
        bots_by_exp[name] = bots
        tables[f"{name}_pairs"] = _records(pairs)
        tables[f"{name}_bots"] = _records(bots)
        md += _md_table(f"{name} ({title}): wyniki par (z perspektywy pierwszego bota w nazwie pary)",
                        pairs[pairs.apply(lambda r: r["matchup"].startswith(r["bot"] + " vs"), axis=1)],
                        ["matchup", "games", "wins", "draws", "losses", "win_rate", "draw_rate", "loss_rate"])
        md += _md_table(f"{name} ({title}): skuteczność i bezpieczeństwo botów (wszystkie gry)", bots,
                        ["bot", "games", "wins", "draws", "losses", "win_rate", "win_lo", "win_hi",
                         "suicides_per_100", "self_kill_rate", "escape_rate", "escape_ticks",
                         "bombs_per_game", "kicks_per_game", "physics_death_share"])
        md += _md_table(f"{name} ({title}): zużycie zasobów obliczeniowych i pamięci", bots,
                        ["bot", "family", "ticks", "decision_ms", "decision_ms_max", "decision_ms_sum",
                         "cpu_ms_mean", "cpu_ms_sum", "ops_mean", "ops_sum", "rss_kb_mean", "rss_kb_max",
                         "energy_mwh_game"])

    # Klasyczne wykresy E1 vs E2 (bez ruchomych przeszkód)
    if "E1" in bots_by_exp and "E2" in bots_by_exp:
        e1_e2_both = pd.concat([bots_by_exp["E1"], bots_by_exp["E2"]], ignore_index=True)
        labels = _ordered(e1_e2_both["bot"].unique())
        for metric, cid, title, ylabel, ci in (
            ("win_rate", "E1_E2_winrate", "Odsetek zwycięstw (95% CI): E1 (bez fizyki) vs E2 (z fizyką)", "% gier", ("win_lo", "win_hi")),
            ("escape_rate", "E1_E2_escape", "Skuteczność ucieczki: E1 (bez fizyki) vs E2 (z fizyką)",
             "% epizodów", ("escape_lo", "escape_hi")),
            ("suicides_per_100", "E1_E2_suicides", "Ruchy samobójcze na 100 ticków: E1 vs E2", "liczba", None),
        ):
            series = []
            for exp_id, var_name in (("E1", "bez fizyki"), ("E2", "z fizyką")):
                g = bots_by_exp[exp_id].set_index("bot").reindex(labels).fillna(0)
                series.append(_series(var_name, g[metric],
                                      g[ci[0]] if ci else None, g[ci[1]] if ci else None))
            chart = _chart(cid, title, ylabel, labels, series, percent=metric != "suicides_per_100")
            _plot_grouped(chart, plots / f"{cid}.png")
            charts.append(chart)
    elif per_bot:
        both_tmp = pd.concat(per_bot, ignore_index=True)
        labels = _ordered(both_tmp["bot"].unique())
        for metric, cid, title, ylabel, ci in (
            ("win_rate", "E1_E2_winrate", "Odsetek zwycięstw (95% CI), wszystkie pary", "% gier", ("win_lo", "win_hi")),
            ("escape_rate", "E1_E2_escape", "Skuteczność ucieczki z sytuacji, z których dało się uciec",
             "% epizodów", ("escape_lo", "escape_hi")),
            ("suicides_per_100", "E1_E2_suicides", "Ruchy samobójcze na 100 ticków", "liczba", None),
        ):
            series = []
            for exp_id, g in both_tmp.groupby("experiment", sort=False):
                g = g.set_index("bot").reindex(labels).fillna(0)
                series.append(_series(str(exp_id), g[metric],
                                      g[ci[0]] if ci else None, g[ci[1]] if ci else None))
            chart = _chart(cid, title, ylabel, labels, series, percent=metric != "suicides_per_100")
            _plot_grouped(chart, plots / f"{cid}.png")
            charts.append(chart)

    # Porównanie 1: (bez fizyki, bez ruchomych) vs (bez fizyki + ruchome przeszkody) [E1 vs E1_obs]
    if "E1" in bots_by_exp and "E1_obs" in bots_by_exp:
        c_list, comp_df = _compare_obstacles_pair(
            bots_by_exp["E1"],
            bots_by_exp["E1_obs"],
            "bez fizyki (bez przeszkód)",
            "bez fizyki + ruchome przeszkody",
            "E1_vs_E1_obs",
            "Porównanie bez fizyki (E1 vs E1_obs)",
            plots,
        )
        charts.extend(c_list)
        tables["compare_no_physics_obstacles"] = _records(comp_df)
        md += _md_table(
            "Porównanie: (bez fizyki, bez przeszkód) vs (bez fizyki + ruchome przeszkody) [E1 vs E1_obs]",
            comp_df,
            ["bot", "wr_no_obs", "wr_obs", "wr_diff_pp", "esc_no_obs", "esc_obs",
             "suic_no_obs", "suic_obs", "ms_no_obs", "ms_obs", "cpu_game_no_obs", "cpu_game_obs",
             "ops_no_obs", "ops_obs", "ram_no_obs", "ram_obs"],
        )

    # Porównanie 2: (z fizyką, bez ruchomych) vs (z fizyką + ruchome przeszkody) [E2 vs E2_obs]
    if "E2" in bots_by_exp and "E2_obs" in bots_by_exp:
        c_list, comp_df = _compare_obstacles_pair(
            bots_by_exp["E2"],
            bots_by_exp["E2_obs"],
            "z fizyką (bez przeszkód)",
            "z fizyką + ruchome przeszkody",
            "E2_vs_E2_obs",
            "Porównanie z fizyką (E2 vs E2_obs)",
            plots,
        )
        charts.extend(c_list)
        tables["compare_physics_obstacles"] = _records(comp_df)
        md += _md_table(
            "Porównanie: (z fizyką, bez przeszkód) vs (z fizyką + ruchome przeszkody) [E2 vs E2_obs]",
            comp_df,
            ["bot", "wr_no_obs", "wr_obs", "wr_diff_pp", "esc_no_obs", "esc_obs",
             "suic_no_obs", "suic_obs", "ms_no_obs", "ms_obs", "cpu_game_no_obs", "cpu_game_obs",
             "ops_no_obs", "ops_obs", "ram_no_obs", "ram_obs"],
        )

    # Zestawienie wszystkich 4 wariantów środowiska na wspólnych wykresach (gdy dostępne >= 3 warianty)
    if len(per_bot) >= 3:
        all_both = pd.concat(per_bot, ignore_index=True)
        labels = _ordered(all_both["bot"].unique())
        for metric, cid, title, ylabel, ci, is_pct in (
            ("win_rate", "all4_variants_winrate", "Porównanie 4 wariantów środowiska: odsetek zwycięstw", "% gier", ("win_lo", "win_hi"), True),
            ("escape_rate", "all4_variants_escape", "Porównanie 4 wariantów środowiska: skuteczność ucieczki", "% epizodów", ("escape_lo", "escape_hi"), True),
            ("suicides_per_100", "all4_variants_suicides", "Porównanie 4 wariantów środowiska: ruchy samobójcze / 100 t.", "liczba", None, False),
            ("decision_ms", "all4_variants_cost", "Porównanie 4 wariantów środowiska: czas decyzji [ms]", "ms", None, False),
        ):
            series = []
            for exp_id, _, short_var in TOURNAMENT_SPECS:
                if exp_id not in bots_by_exp:
                    continue
                g = bots_by_exp[exp_id].set_index("bot").reindex(labels).fillna(0)
                series.append(_series(short_var, g[metric],
                                      g[ci[0]] if ci else None, g[ci[1]] if ci else None))
            ch = _chart(cid, title, ylabel, labels, series, percent=is_pct)
            _plot_grouped(ch, plots / f"{cid}.png")
            charts.append(ch)

    if per_bot:
        both = pd.concat(per_bot, ignore_index=True)
        train_info = _load_training_costs(results_dir)
        eff_chart = _plot_efficiency_and_breakeven(both, train_info, plots / "bot_efficiency_cost.png")
        charts.append(eff_chart)

        if len(tournament_frames) >= 2:
            combined_df = pd.concat(tournament_frames, ignore_index=True)
            comb_pairs = aggregate_matches(combined_df, ["matchup", "bot"])
            comb_bots = aggregate_matches(combined_df, ["bot"])
            tables["combined_pairs"] = _records(comb_pairs)
            tables["combined_bots"] = _records(comb_bots)
            md += _md_table(
                "Turniej łączny (wszystkie warianty łącznie) — wyniki par",
                comb_pairs[comb_pairs.apply(lambda r: r["matchup"].startswith(r["bot"] + " vs"), axis=1)],
                ["matchup", "games", "wins", "draws", "losses", "win_rate", "draw_rate", "loss_rate"],
            )
            md += _md_table(
                "Turniej łączny (wszystkie warianty łącznie) — ranking i zasoby botów",
                comb_bots,
                ["bot", "family", "games", "wins", "draws", "losses", "win_rate",
                 "decision_ms", "cpu_ms_sum", "ops_mean", "rss_kb_mean", "energy_mwh_game"],
            )

        be_rows = _build_breakeven_rows(both, train_info)
        if be_rows:
            tables["break_even"] = be_rows
            be_df = pd.DataFrame(be_rows)
            md += _md_table(
                "Analiza środowiskowa i próg opłacalności (Break-Even) przy grze z człowiekiem",
                be_df,
                ["variant", "reference_bot", "ref_ms_game", "q_ms_game", "saved_ms_game",
                 "saved_mwh_game", "train_energy_wh", "breakeven_games_model",
                 "ledger_energy_wh", "breakeven_games_ledger"],
            )

    df = load("E4")
    if df is not None:
        agg = _sort_kd(aggregate_matches(df[df["bot"].str.startswith("MC")], ["variant"]))
        charts += _plot_e4(agg, plots / "E4_grid.png")
        tables["E4"] = _records(agg)
        md += _md_table("E4: Monte Carlo (K, D) przeciw Plannerowi, bez fizyki", agg,
                        ["variant", "games", "win_rate", "draw_rate", "loss_rate", "suicides_per_100",
                         "escape_rate", "decision_ms", "decision_ms_max"])

    df = load("E5")
    if df is not None:
        agg = aggregate_escape(df)
        labels = _ordered(agg["bot"].unique())
        for metric, cid, title in (("success_rate", "E5_all", "E5: przeżyte sytuacje zagrożenia (wszystkie)"),
                                   ("escapable_rate", "E5_escapable", "E5: przeżyte sytuacje, z których dało się uciec")):
            series = []
            prefix = metric.split("_")[0]
            for variant, g in agg.groupby("variant", sort=False):
                g = g.set_index("bot").reindex(labels).fillna(0)
                series.append(_series(variant, g[metric], g[f"{prefix}_lo"], g[f"{prefix}_hi"]))
            chart = _chart(cid, title, "% sytuacji", labels, series)
            _plot_grouped(chart, plots / f"{cid}.png")
            charts.append(chart)
        tables["E5"] = _records(agg)
        md += _md_table("E5: ucieczka z 500 losowych sytuacji zagrożenia", agg,
                        ["variant", "bot", "scenarios", "success_rate", "escapable", "escapable_rate",
                         "hopeless", "hopeless_survived", "ticks_to_safety"])

    # E6: wyodrębnienie pojedynków Q-Learning (AI) ze wszystkich dostępnych turniejów
    df_e6 = load("E6")
    if df_e6 is None and tournament_frames:
        combined_q = pd.concat(tournament_frames, ignore_index=True)
        q_games = combined_q[
            (combined_q["bot"] == "Q-Learning (AI)") | (combined_q["opponent"] == "Q-Learning (AI)")
        ].copy()
        if len(q_games) > 0:
            df_e6 = q_games

    if df_e6 is not None and len(df_e6) > 0:
        ql = df_e6[df_e6["bot"] == "Q-Learning (AI)"]
        if len(ql) > 0:
            agg = aggregate_matches(ql, ["variant", "opponent", "bot"])
            agg["matchup"] = "Q-Learning (AI) vs " + agg["opponent"]
            agg = agg.sort_values(
                ["variant", "opponent"],
                key=lambda s: s.map(
                    lambda v: E6_VARIANT_ORDER.index(v) if v in E6_VARIANT_ORDER
                    else (BOT_ORDER.index(v) if v in BOT_ORDER else 99)
                ),
            ).reset_index(drop=True)
            labels = [f"{r['variant']}: {r['opponent']}" for _, r in agg.iterrows()]
            chart = _chart(
                "E6_winrate",
                "Q-Learning (AI) — odsetek zwycięstw i remisów vs wszystkie boty",
                "% gier",
                labels,
                [_series("wygrane Q", agg["win_rate"], agg["win_lo"], agg["win_hi"]),
                 _series("remisy Q", agg["draw_rate"]),
                 _series("porażki Q", agg["loss_rate"], agg["loss_lo"], agg["loss_hi"])],
            )
            _plot_grouped(chart, plots / "E6_winrate.png")
            charts.append(chart)
            cost = _chart(
                "E6_cost",
                "Koszt decyzji Q-Learning vs przeciwnik (ms / ops)",
                "ms",
                labels,
                [_series("decyzja Q [ms]", agg["decision_ms"]),
                 _series("ops Q (śr.)", agg["ops_mean"])],
                percent=False,
            )
            _plot_grouped(cost, plots / "E6_cost.png")
            charts.append(cost)
            opp = df_e6[df_e6["bot"] != "Q-Learning (AI)"]
            opp_agg = aggregate_matches(opp, ["variant", "bot", "family"])
            tables["E6_q"] = _records(agg)
            tables["E6_opponents"] = _records(opp_agg)
            md += _md_table(
                "Q-Learning (AI) — bezpośrednie pojedynki i koszty (wszystkie warianty)",
                agg,
                ["variant", "matchup", "games", "wins", "draws", "losses", "win_rate", "draw_rate", "loss_rate",
                 "decision_ms", "cpu_ms_sum", "ops_mean", "rss_kb_mean", "kicks_per_game"],
            )
            md += _md_table(
                "Koszty przeciwników w pojedynkach z Q-Learning (AI)",
                opp_agg,
                ["variant", "bot", "family", "games", "win_rate", "decision_ms", "cpu_ms_sum", "ops_mean", "rss_kb_mean"],
            )

    meta = {}
    for path in sorted(results_dir.glob("E*.meta.json")):
        if path.name.startswith("E_rt"):
            continue
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
        meta[path.name.split(".")[0]] = {"title": m["config"].get("title", ""), "seconds": m["seconds"],
                                         "tasks": m["tasks"], "workers": m["workers"], "scale": m["scale"]}
    summary = {"generated": time.strftime("%Y-%m-%d %H:%M"), "experiments": meta, "charts": charts,
               "tables": tables}
    with open(results_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    with open(results_dir / "tables.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print(f"Analiza: {len(charts)} wykresów w {plots}, podsumowanie w {results_dir / 'summary.json'}")
    return summary


def _build_breakeven_rows(both: pd.DataFrame, train_info: dict[str, Any]) -> list[dict[str, Any]]:
    """Oblicza po ilu rundach z człowiekiem zwraca się koszt treningu Q-Learningu względem MonteCarlo i Plannera."""
    rows: list[dict[str, Any]] = []
    ledger_wh = float(train_info.get("ledger_total_energy_wh") or 0.0)
    q_pure_wh = float((train_info.get("q_pure") or {}).get("energy_wh_est") or 0.0)
    q_phys_wh = float((train_info.get("q_pure_physics") or {}).get("energy_wh_est") or 0.0)
    active_wh = float(train_info.get("active_models_energy_wh") or (q_pure_wh + q_phys_wh))

    for exp, var_label, is_phys in (
        ("E1", "bez fizyki", False),
        ("E1_obs", "bez fizyki + przeszkody", False),
        ("E2", "z fizyką", True),
        ("E2_obs", "z fizyką + przeszkody", True),
    ):
        model_wh = (q_phys_wh if q_phys_wh > 0 else active_wh / 2) if is_phys else (q_pure_wh if q_pure_wh > 0 else active_wh / 2)
        sub = both[both["experiment"] == exp]
        if len(sub) == 0 or "Q-Learning (AI)" not in sub["bot"].values:
            continue
        q_row = sub[sub["bot"] == "Q-Learning (AI)"].iloc[0]
        q_ms_game = float(q_row["cpu_ms_sum"])
        q_mwh_game = float(q_row["energy_mwh_game"])
        for ref_bot in ("MonteCarlo", "Planner"):
            if ref_bot not in sub["bot"].values:
                continue
            r_row = sub[sub["bot"] == ref_bot].iloc[0]
            ref_ms_game = float(r_row["cpu_ms_sum"])
            ref_mwh_game = float(r_row["energy_mwh_game"])
            saved_ms = ref_ms_game - q_ms_game
            saved_mwh = ref_mwh_game - q_mwh_game
            if saved_mwh > 1e-9:
                be_model = int(math.ceil((model_wh * 1000.0) / saved_mwh))
                be_ledger = int(math.ceil((ledger_wh * 1000.0) / saved_mwh))
            else:
                be_model = -1
                be_ledger = -1
            rows.append({
                "variant": var_label,
                "reference_bot": ref_bot,
                "ref_ms_game": round(ref_ms_game, 1),
                "q_ms_game": round(q_ms_game, 1),
                "saved_ms_game": round(saved_ms, 1),
                "saved_mwh_game": round(saved_mwh, 4),
                "train_energy_wh": round(model_wh, 2),
                "breakeven_games_model": be_model,
                "ledger_energy_wh": round(ledger_wh, 2),
                "breakeven_games_ledger": be_ledger,
            })
    return rows


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    out = []
    for rec in df.to_dict("records"):
        out.append({k: (round(v, 4) if isinstance(v, float) else (int(v) if hasattr(v, "item") else v))
                    for k, v in rec.items()})
    return out


PERCENT_COLUMNS = {
    "win_rate", "win_lo", "win_hi", "draw_rate", "loss_rate", "self_kill_rate", "escape_rate",
    "physics_death_share", "success_rate", "escapable_rate",
    "wr_no_obs", "wr_obs", "esc_no_obs", "esc_obs",
    "wr_pu_off", "wr_pu_on", "selfkill_pu_off", "selfkill_pu_on", "difficulty",
}
HEADERS = {
    "matchup": "para", "bot": "bot", "variant": "wariant", "games": "gry",
    "wins": "W", "draws": "R", "losses": "P",
    "win_rate": "wygrane", "win_lo": "CI od", "win_hi": "CI do", "draw_rate": "remisy", "loss_rate": "porażki",
    "suicides_per_100": "samobójcze/100 t.", "self_kill_rate": "śmierć od własnej bomby",
    "escape_rate": "udane ucieczki", "escape_ticks": "ticki do bezp. pola",
    "decision_ms": "decyzja śr. [ms]", "decision_ms_max": "max decyzja [ms]",
    "decision_ms_sum": "czas decyzji/grę [ms]",
    "cpu_ms_mean": "CPU/ruch [ms]", "cpu_ms_sum": "CPU/grę [ms]",
    "energy_mwh_game": "energia/grę [mWh]",
    "ops_mean": "ops/ruch", "ops_sum": "ops/grę",
    "rss_kb_mean": "RAM śr. [KiB]", "rss_kb_max": "RAM max [KiB]",
    "family": "rodzina", "ticks": "śr. ticków", "bombs_per_game": "bomby/grę", "kicks_per_game": "kopnięcia/grę",
    "physics_death_share": "śmierci z fizyką", "scenarios": "sytuacje", "success_rate": "przeżyte",
    "escapable": "do uniknięcia", "escapable_rate": "przeżyte (do uniknięcia)", "hopeless": "bez wyjścia",
    "hopeless_survived": "przeżyte bez wyjścia", "ticks_to_safety": "ticki do bezp. pola",
    "reference_bot": "bot odniesienia", "ref_ms_game": "CPU odniesienia/grę [ms]",
    "q_ms_game": "CPU Q-Learning/grę [ms]", "saved_ms_game": "oszczędność CPU/grę [ms]",
    "saved_mwh_game": "oszczędność energii/grę [mWh]", "train_energy_wh": "koszt treningu modelu [Wh]",
    "breakeven_games_model": "próg zwrotu (1 model) [gier]",
    "ledger_energy_wh": "całkowity koszt R&D [Wh]", "breakeven_games_ledger": "próg zwrotu (całe R&D) [gier]",
    "wr_no_obs": "WR (bez przeszkód)", "wr_obs": "WR (+ przeszkody)", "wr_diff_pp": "zmiana WR [p.p.]",
    "esc_no_obs": "ucieczki (bez przeszk.)", "esc_obs": "ucieczki (+ przeszk.)",
    "suic_no_obs": "samob./100t (bez)", "suic_obs": "samob./100t (+ przeszk.)",
    "ms_no_obs": "decyzja [ms] (bez)", "ms_obs": "decyzja [ms] (+ przeszk.)",
    "cpu_game_no_obs": "CPU/grę [ms] (bez)", "cpu_game_obs": "CPU/grę [ms] (+ przeszk.)",
    "ops_no_obs": "ops/ruch (bez)", "ops_obs": "ops/ruch (+ przeszk.)",
    "ram_no_obs": "RAM [KiB] (bez)", "ram_obs": "RAM [KiB] (+ przeszk.)",
    "n_players": "gracze", "lineup": "skład", "board_size": "plansza", "box_density": "gęstość skrzyń",
    "floor": "podłoże", "powerup_rate": "szansa power-up", "bomb_timer": "zapalnik", "bomb_radius": "promień",
    "placement_mean": "śr. miejsce", "survival_s": "czas przeżycia [s]", "duration_s": "czas meczu [s]",
    "throws_per_game": "rzuty/grę", "boxes_per_game": "skrzynie/grę", "powerups_per_game": "nagrody/grę",
    "opponent": "przeciwnik", "opponents_group": "przeciwnicy w meczu",
    "pu_bomb_up": "BombUp/grę", "pu_fire_up": "FireUp/grę",
    "pu_speed_up": "SpeedUp/grę", "pu_kick": "Kick/grę", "pu_throw": "Throw/grę",
    "bomb_label": "bomba (t×r)",
    "powerups_mode": "ulepszenia", "wr_pu_off": "WR (bez ulepszeń)", "wr_pu_on": "WR (z ulepszeniami)",
    "wr_pu_diff_pp": "zmiana WR [p.p.]",
    "ms_pu_off": "decyzja [ms] (bez)", "ms_pu_on": "decyzja [ms] (z)",
    "cpu_game_pu_off": "CPU/grę [ms] (bez)", "cpu_game_pu_on": "CPU/grę [ms] (z)",
    "ops_pu_off": "ops/ruch (bez)", "ops_pu_on": "ops/ruch (z)",
    "energy_pu_off": "energia/grę [mWh] (bez)", "energy_pu_on": "energia/grę [mWh] (z)",
    "selfkill_pu_off": "self-kill (bez)", "selfkill_pu_on": "self-kill (z)",
    "kicks_pu_off": "kopnięcia (bez)", "kicks_pu_on": "kopnięcia (z)",
    "throws_pu_off": "rzuty (bez)", "throws_pu_on": "rzuty (z)",
    "energy_mwh_game": "energia/grę [mWh]", "cpu_ms_mean": "CPU/ruch [ms]",
    "ops_sum": "ops/grę", "rss_kb_max": "RAM max [KiB]",
    "wins_per_wh": "wygrane / Wh", "wr_per_cpu_s": "WR / s CPU",
    "cpu_per_wr": "CPU [ms] / WR", "difficulty": "trudność przeciwnika",
    "challenge_cost_ms": "koszt wyzwania [ms CPU]",
    "ref_bot": "bot odniesienia", "ref_cpu_ms": "CPU odniesienia/grę [ms]",
    "bot_cpu_ms": "CPU bota/grę [ms]", "saved_cpu_ms": "oszczędność CPU/grę [ms]",
    "saved_mwh": "oszczędność energii/grę [mWh]",
    "breakeven_vs_mc_games": "próg opłacalności vs MC [gier]",
}

POWERUP_TYPE_COLS = (
    ("powerups_bomb_up", "pu_bomb_up", "BombUp"),
    ("powerups_fire_up", "pu_fire_up", "FireUp"),
    ("powerups_speed_up", "pu_speed_up", "SpeedUp"),
    ("powerups_kick", "pu_kick", "Kick"),
    ("powerups_throw", "pu_throw", "Throw"),
)


def aggregate_realtime(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Agreguje statystyki rozgrywek w czasie rzeczywistym dla dowolnego przekroju `keys`."""
    rows = []
    for key, g in df.groupby(keys, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        n = len(g)
        wins = (g["result"] == "win").sum()
        draws = (g["result"] == "draw").sum()
        losses = (g["result"] == "loss").sum()
        win, win_lo, win_hi = wilson(wins, n)
        loss, loss_lo, loss_hi = wilson(losses, n)
        dec_mean = g["decision_ms_mean"].mean()
        cpu_sum = g["cpu_ms_sum"].mean() if "cpu_ms_sum" in g else g["decision_ms_sum"].mean()
        cpu_mean = g["cpu_ms_mean"].mean() if "cpu_ms_mean" in g else dec_mean
        ops_mean = g["ops_mean"].mean() if "ops_mean" in g else 0.0
        ops_sum = g["ops_sum"].mean() if "ops_sum" in g else 0.0
        rss_mean = g["rss_kb_mean"].mean() if "rss_kb_mean" in g else 0.0
        rss_max = g["rss_kb_max"].max() if "rss_kb_max" in g else rss_mean
        energy_mwh = (cpu_sum / 1000.0) / 3600.0 * ASSUMED_CPU_WATTS * 1000.0
        row = {
            **dict(zip(keys, key)),
            "games": int(n),
            "wins": int(wins),
            "draws": int(draws),
            "losses": int(losses),
            "win_rate": win,
            "win_lo": win_lo,
            "win_hi": win_hi,
            "draw_rate": draws / n if n else 0.0,
            "loss_rate": loss,
            "loss_lo": loss_lo,
            "loss_hi": loss_hi,
            "placement_mean": g["placement"].mean() if "placement" in g else 0.0,
            "survival_s": g["survival_time_s"].mean() if "survival_time_s" in g else 0.0,
            "duration_s": g["match_duration_s"].mean() if "match_duration_s" in g else 0.0,
            "self_kill_rate": g["self_kill"].mean() if "self_kill" in g else 0.0,
            "bombs_per_game": g["bombs_placed"].mean() if "bombs_placed" in g else 0.0,
            "boxes_per_game": g["boxes_destroyed"].mean() if "boxes_destroyed" in g else 0.0,
            "kicks_per_game": g["kicks"].mean() if "kicks" in g else 0.0,
            "throws_per_game": g["throws"].mean() if "throws" in g else 0.0,
            "powerups_per_game": g["powerups_picked"].mean() if "powerups_picked" in g else 0.0,
            "decision_ms": dec_mean,
            "decision_ms_max": g["decision_ms_max"].max() if "decision_ms_max" in g else 0.0,
            "cpu_ms_mean": cpu_mean,
            "cpu_ms_sum": cpu_sum,
            "ops_mean": ops_mean,
            "ops_sum": ops_sum,
            "rss_kb_mean": rss_mean,
            "rss_kb_max": rss_max,
            "energy_mwh_game": energy_mwh,
        }
        for src, dst, _label in POWERUP_TYPE_COLS:
            row[dst] = g[src].mean() if src in g else 0.0
        rows.append(row)
    return pd.DataFrame(rows)


def _rt_bot_series(agg: pd.DataFrame, bots: list[str], index_vals, index_col: str,
                   value_col: str, with_ci: bool = False) -> list[dict[str, Any]]:
    series = []
    for bot in bots:
        sub = agg[agg["bot"] == bot].set_index(index_col).reindex(index_vals)
        vals = sub[value_col].fillna(0)
        if with_ci and "win_lo" in sub.columns and "win_hi" in sub.columns:
            series.append(_series(bot, vals, sub["win_lo"].fillna(0), sub["win_hi"].fillna(0)))
        else:
            series.append(_series(bot, vals))
    return series


def _plot_rt_efficiency_cost(overall: pd.DataFrame, path: Path) -> dict[str, Any]:
    """3 panele jak klasyczne `bot_efficiency_cost`: WR vs ms, CPU/grę, skumulowana energia rozrywki."""
    labels = _ordered(overall["bot"].unique())
    o = overall.set_index("bot").reindex(labels).reset_index()

    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.6))

    ax0 = axes[0]
    for _, r in o.iterrows():
        x = max(0.005, float(r["decision_ms"]))
        y = float(r["win_rate"]) * 100.0
        ax0.scatter(x, y, s=95, zorder=3)
        ax0.annotate(r["bot"], (x, y), textcoords="offset points", xytext=(6, 5), fontsize=8.5)
    ax0.set_xscale("log")
    ax0.set_xlabel("Średni czas decyzji na ruch [ms, skala log]")
    ax0.set_ylabel("Odsetek zwycięstw [%]")
    ax0.set_title("Skuteczność vs czas decyzji")
    ax0.set_ylim(0, 100)
    ax0.grid(alpha=0.3)

    ax1 = axes[1]
    vals_cpu = [max(0.1, float(v)) for v in o["cpu_ms_sum"]]
    bars = ax1.bar(range(len(labels)), vals_cpu, color="#42a5f5")
    ax1.set_yscale("log")
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, rotation=18, ha="right")
    ax1.set_ylabel("Czas CPU na 1 grę [ms, skala log]")
    ax1.set_title("Obciążenie procesora na 1 rozgrywkę")
    ax1.grid(axis="y", alpha=0.3)
    for b, v in zip(bars, vals_cpu):
        ax1.text(b.get_x() + b.get_width() / 2, v * 1.12, f"{v:.0f} ms",
                 ha="center", va="bottom", fontsize=8)

    ax2 = axes[2]
    energy = {r["bot"]: float(r["energy_mwh_game"]) for _, r in o.iterrows()}
    max_games = 50_000
    xs = [0, max_games // 4, max_games // 2, (3 * max_games) // 4, max_games]
    for bot in labels:
        mwh = energy.get(bot, 0.0)
        ax2.plot(xs, [n * mwh / 1000.0 for n in xs], label=bot, linewidth=2)
    # Break-even tańszy bot vs MonteCarlo (oszczędność energii przy tej samej liczbie gier)
    if "MonteCarlo" in energy and len(labels) > 1:
        mc = energy["MonteCarlo"]
        cheapest = min((b for b in labels if b != "MonteCarlo"), key=lambda b: energy.get(b, 1e9))
        cheap = energy.get(cheapest, 0.0)
        if mc > cheap > 0:
            # nie ma kosztu treningu — pokazujemy ile Wh oszczędzamy vs MC po N grach
            ax2.annotate(
                f"vs MC: {cheapest} tańszy o\n~{(mc - cheap):.3f} mWh/grę",
                (max_games * 0.55, max_games * 0.55 * mc / 1000.0),
                fontsize=8.5, color="#c62828",
            )
    ax2.set_xlabel("Liczba rozegranych rund (np. z człowiekiem)")
    ax2.set_ylabel("Skumulowana energia [Wh]")
    ax2.set_title("Koszt energetyczny rozrywki (bot jako przeciwnik)")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)

    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)

    return _chart(
        path.stem,
        "bot_efficiency_cost (realtime): skuteczność, CPU i energia",
        "ms / mWh",
        labels,
        [
            _series("decyzja śr. [ms]", o["decision_ms"]),
            _series("CPU na grę [s]", [v / 1000.0 for v in o["cpu_ms_sum"]]),
            _series("energia/grę [mWh]", o["energy_mwh_game"]),
        ],
        percent=False,
    )


def _rt_efficiency_rows(overall: pd.DataFrame) -> pd.DataFrame:
    """Metryki efektywności: ile skuteczności za jednostkę CPU / energii."""
    rows = []
    for _, r in overall.iterrows():
        wr = float(r["win_rate"])
        cpu = float(r["cpu_ms_sum"])
        energy = float(r["energy_mwh_game"])
        cpu_s = cpu / 1000.0
        rows.append({
            "bot": r["bot"],
            "games": int(r["games"]),
            "win_rate": wr,
            "decision_ms": float(r["decision_ms"]),
            "cpu_ms_mean": float(r.get("cpu_ms_mean", 0.0)),
            "cpu_ms_sum": cpu,
            "ops_mean": float(r["ops_mean"]),
            "ops_sum": float(r.get("ops_sum", 0.0)),
            "rss_kb_mean": float(r.get("rss_kb_mean", 0.0)),
            "rss_kb_max": float(r.get("rss_kb_max", 0.0)),
            "energy_mwh_game": energy,
            "wins_per_wh": (wr / (energy / 1000.0)) if energy > 0 else 0.0,
            "wr_per_cpu_s": (wr / cpu_s) if cpu_s > 0 else 0.0,
            "cpu_per_wr": (cpu / wr) if wr > 0 else float("inf"),
        })
    return pd.DataFrame(rows)


def _rt_breakeven_vs_reference(overall: pd.DataFrame, ref_bot: str = "MonteCarlo") -> pd.DataFrame:
    """Oszczędność CPU/energii tańszych botów względem drogiego odniesienia (np. MonteCarlo)."""
    if ref_bot not in set(overall["bot"]):
        return pd.DataFrame()
    ref = overall[overall["bot"] == ref_bot].iloc[0]
    ref_cpu = float(ref["cpu_ms_sum"])
    ref_e = float(ref["energy_mwh_game"])
    rows = []
    for _, r in overall.iterrows():
        if r["bot"] == ref_bot:
            continue
        bot_cpu = float(r["cpu_ms_sum"])
        bot_e = float(r["energy_mwh_game"])
        saved_cpu = ref_cpu - bot_cpu
        saved_e = ref_e - bot_e
        rows.append({
            "bot": r["bot"],
            "ref_bot": ref_bot,
            "ref_cpu_ms": ref_cpu,
            "bot_cpu_ms": bot_cpu,
            "saved_cpu_ms": saved_cpu,
            "saved_mwh": saved_e,
            "win_rate": float(r["win_rate"]),
            # ile gier trzeba, by skumulowana oszczędność „zrównoważyła” różnicę w wyzwaniu —
            # tu: próg przy którym tańszy bot zużywa łącznie tyle samo energii co 1 gra MC
            "breakeven_vs_mc_games": int(round(ref_e / bot_e)) if bot_e > 0 else -1,
        })
    return pd.DataFrame(rows)


def _rt_powerups_on_off_compare(df: pd.DataFrame, bots: list[str]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Porównanie bez ulepszeń (rate=0) vs z ulepszeniami (rate>0) — analog klasycznego off/on fizyki."""
    off = df[df["powerup_rate"] <= 0] if "powerup_rate" in df.columns else df.iloc[0:0]
    on = df[df["powerup_rate"] > 0] if "powerup_rate" in df.columns else df.iloc[0:0]
    agg_off = aggregate_realtime(off, ["bot"]) if len(off) else pd.DataFrame()
    agg_on = aggregate_realtime(on, ["bot"]) if len(on) else pd.DataFrame()
    if agg_off.empty or agg_on.empty:
        return pd.DataFrame(), agg_off, agg_on

    o_idx = agg_off.set_index("bot").reindex(bots)
    n_idx = agg_on.set_index("bot").reindex(bots)
    rows = []
    for bot in bots:
        rb, rn = o_idx.loc[bot], n_idx.loc[bot]
        if pd.isna(rb.get("games", float("nan"))) or pd.isna(rn.get("games", float("nan"))):
            continue
        rows.append({
            "bot": bot,
            "wr_pu_off": float(rb["win_rate"]),
            "wr_pu_on": float(rn["win_rate"]),
            "wr_pu_diff_pp": round((float(rn["win_rate"]) - float(rb["win_rate"])) * 100.0, 2),
            "selfkill_pu_off": float(rb["self_kill_rate"]),
            "selfkill_pu_on": float(rn["self_kill_rate"]),
            "kicks_pu_off": float(rb["kicks_per_game"]),
            "kicks_pu_on": float(rn["kicks_per_game"]),
            "throws_pu_off": float(rb["throws_per_game"]),
            "throws_pu_on": float(rn["throws_per_game"]),
            "ms_pu_off": float(rb["decision_ms"]),
            "ms_pu_on": float(rn["decision_ms"]),
            "cpu_game_pu_off": float(rb["cpu_ms_sum"]),
            "cpu_game_pu_on": float(rn["cpu_ms_sum"]),
            "ops_pu_off": float(rb["ops_mean"]),
            "ops_pu_on": float(rn["ops_mean"]),
            "energy_pu_off": float(rb["energy_mwh_game"]),
            "energy_pu_on": float(rn["energy_mwh_game"]),
        })
    return pd.DataFrame(rows), agg_off, agg_on


def _plot_heatmap(matrix: pd.DataFrame, title: str, path: Path, fmt: str = ".1%",
                  cmap: str = "RdYlGn") -> None:
    """Prosta mapa ciepła (wiersz = bot, kolumna = przeciwnik / kategoria)."""
    fig, ax = plt.subplots(figsize=(max(5.5, 1.1 * len(matrix.columns) + 2.2),
                                    max(4.0, 0.7 * len(matrix.index) + 1.8)))
    data = matrix.to_numpy(dtype=float)
    im = ax.imshow(data, cmap=cmap, aspect="auto", vmin=0.0, vmax=1.0 if fmt.endswith("%") else None)
    ax.set_xticks(range(len(matrix.columns)))
    ax.set_xticklabels([str(c) for c in matrix.columns], rotation=30, ha="right")
    ax.set_yticks(range(len(matrix.index)))
    ax.set_yticklabels([str(r) for r in matrix.index])
    ax.set_title(title)
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data[i, j]
            if math.isnan(v):
                txt = "—"
            elif fmt.endswith("%"):
                txt = f"{100 * v:.1f}%"
            else:
                txt = format(v, fmt)
            ax.text(j, i, txt, ha="center", va="center", fontsize=8.5,
                    color="black" if (math.isnan(v) or 0.25 < v < 0.75 or not fmt.endswith("%")) else "white")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _split_opponents(opponents_val: Any) -> list[str]:
    """Rozbija kolumnę `opponents` (np. 'Planner+MonteCarlo') na unikalnych rywali z zachowaniem kolejności."""
    if not isinstance(opponents_val, str) or not opponents_val.strip():
        return []
    seen: list[str] = []
    for part in opponents_val.split("+"):
        p = part.strip()
        if p and p not in seen:
            seen.append(p)
    return seen


def _explode_by_opponent(df: pd.DataFrame) -> pd.DataFrame:
    """Rozwija każdy wiersz gracza na osobne wiersze dla każdego unikalnego typu rywala w meczu.

    W 2p daje 1:1 (dokładny przeciwnik). W 3p/4p pozwala odpowiedzieć na pytanie:
    „jak radzi sobie bot X, gdy w meczu uczestniczy rywal Y” (niezależnie od liczby graczy).
    """
    if "opponents" not in df.columns or df.empty:
        return pd.DataFrame()
    tmp = df.copy()
    tmp["opponent"] = tmp["opponents"].map(_split_opponents)
    tmp = tmp.explode("opponent")
    tmp = tmp[tmp["opponent"].notna() & (tmp["opponent"] != "")]
    return tmp.reset_index(drop=True)


def _head_to_head_matrix(df: pd.DataFrame, bots: list[str],
                         n_players: int | None = 2) -> pd.DataFrame:
    """Macierz WR: wiersz = bot, kolumna = obecny w meczu rywal.

    Dla `n_players=2` to klasyczna macierz 1v1; dla `n_players=None` lub 3/4 pokazuje odsetek wygranych
    wiersza w meczach, w których uczestniczył dany rywal z kolumny.
    """
    mat = pd.DataFrame(index=bots, columns=bots, dtype=float)
    sub = df[df["n_players"] == n_players] if (n_players is not None and "n_players" in df.columns) else df
    exp = _explode_by_opponent(sub)
    if exp.empty:
        return mat
    for bot in bots:
        for opp in bots:
            if bot == opp:
                g = exp[(exp["bot"] == bot) & (exp["opponent"] == opp)]
                mat.loc[bot, opp] = (g["result"] == "win").mean() if len(g) > 0 else float("nan")
                continue
            g = exp[(exp["bot"] == bot) & (exp["opponent"] == opp)]
            if len(g) == 0:
                mat.loc[bot, opp] = float("nan")
            else:
                mat.loc[bot, opp] = (g["result"] == "win").mean()
    return mat


def _placement_matrix(df: pd.DataFrame, bots: list[str],
                      n_players: int | None = None) -> pd.DataFrame:
    """Macierz średniego miejsca (1 = najlepsze): wiersz = bot, kolumna = obecny w meczu rywal."""
    mat = pd.DataFrame(index=bots, columns=bots, dtype=float)
    sub = df[df["n_players"] == n_players] if (n_players is not None and "n_players" in df.columns) else df
    exp = _explode_by_opponent(sub)
    if exp.empty or "placement" not in exp.columns:
        return mat
    for bot in bots:
        for opp in bots:
            g = exp[(exp["bot"] == bot) & (exp["opponent"] == opp)]
            mat.loc[bot, opp] = float(g["placement"].mean()) if len(g) > 0 else float("nan")
    return mat


def analyze_realtime(results_dir: Path = RESULTS_DIR, stem: str | None = None) -> dict[str, Any]:
    """Tworzy tabele, wykresy i JSON dla `E_rt*.csv` w osobnym katalogu `results/realtime/<stem>/`."""
    if stem:
        target = results_dir / (stem if stem.endswith(".csv") else f"{stem}.csv")
        csv_files = [target] if target.exists() else []
    else:
        csv_files = sorted(results_dir.glob("E_rt*.csv"))

    if not csv_files:
        print(f"Brak plików eksperymentów realtime (E_rt*.csv) w {results_dir}.")
        return {}

    frames = []
    for p in csv_files:
        try:
            df_part = pd.read_csv(p)
            if len(df_part) > 0:
                df_part["_source_file"] = p.stem
                frames.append(df_part)
        except Exception:
            pass

    if not frames:
        print(f"Pliki E_rt*.csv w {results_dir} są puste.")
        return {}

    df = pd.concat(frames, ignore_index=True)
    if "task_id" in df.columns and "seat" in df.columns:
        df = df.drop_duplicates(subset=["task_id", "seat"], keep="last").reset_index(drop=True)

    out_prefix = csv_files[0].stem if len(csv_files) == 1 else "E_rt_combined"
    out_dir = results_dir / "realtime" / out_prefix
    plots = out_dir / "plots"
    plots.mkdir(parents=True, exist_ok=True)

    charts: list[dict[str, Any]] = []
    tables: dict[str, list[dict[str, Any]]] = {}
    unique_games = df["task_id"].nunique() if "task_id" in df.columns else len(df) // 2
    md: list[str] = [
        f"# Raport diagnostyczny i statystyczny Realtime (`{out_prefix}`)",
        "",
        f"Źródło CSV: `{', '.join(p.name for p in csv_files)}`.",
        f"Łącznie gier: **{unique_games}**, wierszy graczy: **{len(df)}**.",
        f"Wyniki zapisane w: `{out_dir.as_posix()}` (oddzielnie od klasycznego trybu).",
        "",
    ]

    bots_order = _ordered(df["bot"].unique())

    def _save_grouped(cid: str, title: str, ylabel: str, labels: list[str],
                      series: list[dict[str, Any]], percent: bool = True) -> None:
        ch = _chart(cid, title, ylabel, labels, series, percent=percent)
        _plot_grouped(ch, plots / f"{cid}.png")
        charts.append(ch)

    # --- 1. Ogólny ranking ---
    overall = aggregate_realtime(df, ["bot"])
    overall = overall.set_index("bot").reindex(bots_order).reset_index()
    tables["overall_bots"] = _records(overall)
    md += _md_table(
        "1. Ogólny ranking botów (wszystkie rozgrywki łącznie)",
        overall,
        ["bot", "games", "wins", "draws", "losses", "win_rate", "win_lo", "win_hi",
         "placement_mean", "survival_s", "self_kill_rate", "bombs_per_game", "boxes_per_game",
         "kicks_per_game", "throws_per_game", "powerups_per_game",
         "pu_bomb_up", "pu_fire_up", "pu_speed_up", "pu_kick", "pu_throw",
         "decision_ms", "cpu_ms_sum", "ops_mean", "energy_mwh_game"],
    )
    _save_grouped(
        f"{out_prefix}_overall_winrate",
        "Ogólny odsetek zwycięstw botów",
        "% wygranych",
        bots_order,
        [_series("win rate", overall.set_index("bot").reindex(bots_order)["win_rate"],
                 overall.set_index("bot").reindex(bots_order)["win_lo"],
                 overall.set_index("bot").reindex(bots_order)["win_hi"])],
    )

    # --- 2. Head-to-head (kto z kim) ---
    by_lineup = aggregate_realtime(df, ["n_players", "lineup", "bot"])
    tables["by_lineup"] = _records(by_lineup)
    md += _md_table(
        "2. Wyniki head-to-head w składach (kto z kim)",
        by_lineup,
        ["n_players", "lineup", "bot", "games", "wins", "draws", "losses",
         "win_rate", "draw_rate", "placement_mean", "survival_s", "decision_ms"],
    )
    if (df["n_players"] == 2).any():
        h2h = by_lineup[by_lineup["n_players"] == 2].copy()
        h2h["matchup"] = h2h["lineup"]
        charts.append(_plot_matchups(
            h2h, "Head-to-head 2p: wygrana pierwszego / remis / wygrana drugiego",
            plots / f"{out_prefix}_head_to_head.png",
        ))
        wr_mat = _head_to_head_matrix(df, bots_order, n_players=2)
        tables["head_to_head_matrix"] = _records(
            wr_mat.reset_index().rename(columns={"index": "bot"})
        )
        _plot_heatmap(
            wr_mat,
            "Macierz zwycięstw 2p (wiersz vs kolumna)",
            plots / f"{out_prefix}_h2h_heatmap.png",
        )
        md += [
            "### Macierz zwycięstw 2p (odsetek wygranych wiersza przeciw kolumnie)",
            "",
            "| bot \\ przeciwnik | " + " | ".join(bots_order) + " |",
            "|" + "---|" * (len(bots_order) + 1),
        ]
        for bot in bots_order:
            cells = []
            for opp in bots_order:
                v = wr_mat.loc[bot, opp]
                cells.append("—" if pd.isna(v) else f"{100 * float(v):.1f}%")
            md.append(f"| {bot} | " + " | ".join(cells) + " |")
        md.append("")

    # Składy 3p i 4p + obecność konkretnego rywala w meczu
    for np_multi in (3, 4):
        sub_np = by_lineup[by_lineup["n_players"] == np_multi]
        if sub_np.empty:
            continue
        lineups_np = list(dict.fromkeys(sub_np["lineup"]))
        _save_grouped(
            f"{out_prefix}_lineups_{np_multi}p_winrate",
            f"Składy {np_multi}-osobowe: odsetek zwycięstw wg składu",
            "% wygranych",
            lineups_np,
            _rt_bot_series(sub_np, bots_order, lineups_np, "lineup", "win_rate", with_ci=True),
        )
        _save_grouped(
            f"{out_prefix}_lineups_{np_multi}p_placement",
            f"Składy {np_multi}-osobowe: średnie miejsce (1 = najlepsze)",
            "średnie miejsce",
            lineups_np,
            _rt_bot_series(sub_np, bots_order, lineups_np, "lineup", "placement_mean"),
            percent=False,
        )

    exp_all = _explode_by_opponent(df)
    if not exp_all.empty:
        by_vs_opp = aggregate_realtime(exp_all, ["n_players", "bot", "opponent"]).sort_values(
            ["n_players", "bot", "opponent"]
        )
        tables["by_opponent_presence"] = _records(by_vs_opp)
        md += _md_table(
            "2b. Skuteczność bota, gdy w meczu uczestniczy dany rywal (2p / 3p / 4p)",
            by_vs_opp,
            ["n_players", "bot", "opponent", "games", "wins", "draws", "losses",
             "win_rate", "draw_rate", "placement_mean", "survival_s", "self_kill_rate", "decision_ms"],
        )
        # Jeśli są gry 3p lub 4p, dorzuć łączną macierz WR i średniego miejsca względem obecności rywala
        if (df["n_players"] > 2).any():
            wr_any = _head_to_head_matrix(df, bots_order, n_players=None)
            tables["opponent_presence_winrate_matrix"] = _records(
                wr_any.reset_index().rename(columns={"index": "bot"})
            )
            _plot_heatmap(
                wr_any,
                "Odsetek wygranych, gdy w meczu jest dany rywal (wszystkie tryby)",
                plots / f"{out_prefix}_opp_presence_wr_heatmap.png",
            )
            pl_any = _placement_matrix(df, bots_order, n_players=None)
            tables["opponent_presence_placement_matrix"] = _records(
                pl_any.reset_index().rename(columns={"index": "bot"})
            )
            _plot_heatmap(
                pl_any,
                "Średnie miejsce (1=najlepsze), gdy w meczu jest dany rywal",
                plots / f"{out_prefix}_opp_presence_place_heatmap.png",
                fmt=".2f",
                cmap="RdYlGn_r",
            )

    # --- 3. Liczba graczy ---
    by_np = aggregate_realtime(df, ["n_players", "bot"])
    tables["by_n_players"] = _records(by_np)
    md += _md_table(
        "3. Skuteczność wg liczby graczy (2 / 3 / 4)",
        by_np,
        ["n_players", "bot", "games", "wins", "draws", "losses", "win_rate", "draw_rate",
         "placement_mean", "survival_s", "self_kill_rate", "bombs_per_game", "powerups_per_game"],
    )
    np_vals = sorted(df["n_players"].unique())
    if len(np_vals) > 1:
        _save_grouped(
            f"{out_prefix}_by_players",
            "Odsetek zwycięstw wg liczby graczy",
            "% wygranych",
            [f"{n} graczy" for n in np_vals],
            _rt_bot_series(by_np, bots_order, np_vals, "n_players", "win_rate", with_ci=True),
        )
        _save_grouped(
            f"{out_prefix}_placement_by_players",
            "Średnie miejsce wg liczby graczy (1 = najlepsze)",
            "średnie miejsce",
            [f"{n} graczy" for n in np_vals],
            _rt_bot_series(by_np, bots_order, np_vals, "n_players", "placement_mean"),
            percent=False,
        )
        _save_grouped(
            f"{out_prefix}_survival_by_players",
            "Średni czas przeżycia wg liczby graczy",
            "sekundy",
            [f"{n} graczy" for n in np_vals],
            _rt_bot_series(by_np, bots_order, np_vals, "n_players", "survival_s"),
            percent=False,
        )

    # Przekroje łączone z liczbą graczy: (n_players × podłoże), (n_players × rozmiar), (n_players × gęstość)
    if len(np_vals) > 1:
        by_np_floor = aggregate_realtime(df, ["n_players", "floor", "bot"]).sort_values(
            ["n_players", "floor", "bot"]
        )
        tables["by_n_players_floor"] = _records(by_np_floor)
        md += _md_table(
            "3b. Liczba graczy × podłoże (jak zmienia się przewaga na lodzie/piasku przy 2/3/4 graczach)",
            by_np_floor,
            ["n_players", "floor", "bot", "games", "win_rate", "placement_mean",
             "survival_s", "self_kill_rate", "decision_ms"],
        )
        by_np_size = aggregate_realtime(df, ["n_players", "board_size", "bot"]).sort_values(
            ["n_players", "board_size", "bot"]
        )
        tables["by_n_players_board_size"] = _records(by_np_size)
        md += _md_table(
            "3c. Liczba graczy × rozmiar planszy (ciasnota mapy przy 2/3/4 graczach)",
            by_np_size,
            ["n_players", "board_size", "bot", "games", "win_rate", "placement_mean",
             "survival_s", "self_kill_rate", "decision_ms"],
        )
        by_np_dens = aggregate_realtime(df, ["n_players", "box_density", "bot"]).sort_values(
            ["n_players", "box_density", "bot"]
        )
        tables["by_n_players_box_density"] = _records(by_np_dens)
        md += _md_table(
            "3d. Liczba graczy × gęstość skrzyń",
            by_np_dens,
            ["n_players", "box_density", "bot", "games", "win_rate", "placement_mean",
             "survival_s", "boxes_per_game", "powerups_per_game"],
        )

    # --- 4. Podłoże ---
    by_floor = aggregate_realtime(df, ["floor", "bot"])
    tables["by_floor"] = _records(by_floor)
    md += _md_table(
        "4. Wpływ podłoża (grass / ice / sand / mixed)",
        by_floor,
        ["floor", "bot", "games", "win_rate", "draw_rate", "placement_mean", "survival_s",
         "self_kill_rate", "kicks_per_game", "throws_per_game", "decision_ms"],
    )
    floor_vals = [f for f in ("grass", "ice", "sand", "mixed") if f in set(df["floor"].unique())]
    if floor_vals:
        _save_grouped(
            f"{out_prefix}_by_floor",
            "Odsetek zwycięstw wg podłoża",
            "% wygranych",
            floor_vals,
            _rt_bot_series(by_floor, bots_order, floor_vals, "floor", "win_rate", with_ci=True),
        )
        _save_grouped(
            f"{out_prefix}_survival_by_floor",
            "Średni czas przeżycia wg podłoża",
            "sekundy",
            floor_vals,
            _rt_bot_series(by_floor, bots_order, floor_vals, "floor", "survival_s"),
            percent=False,
        )

    # --- 5. Rozmiar planszy: WR + survival + decyzje ---
    by_size = aggregate_realtime(df, ["board_size", "bot"]).sort_values(["board_size", "bot"])
    tables["by_board_size"] = _records(by_size)
    md += _md_table(
        "5. Wpływ rozmiaru planszy (7×7 – 15×15): wyniki, przeżycie, koszt decyzji",
        by_size,
        ["board_size", "bot", "games", "win_rate", "draw_rate", "survival_s", "duration_s",
         "self_kill_rate", "decision_ms", "cpu_ms_sum", "ops_mean"],
    )
    size_vals = sorted(df["board_size"].unique())
    size_labels = [f"{s}x{s}" for s in size_vals]
    if size_vals:
        _save_grouped(
            f"{out_prefix}_by_board_size",
            "Odsetek zwycięstw wg rozmiaru planszy",
            "% wygranych",
            size_labels,
            _rt_bot_series(by_size, bots_order, size_vals, "board_size", "win_rate", with_ci=True),
        )
        _save_grouped(
            f"{out_prefix}_survival_by_board_size",
            "Średni czas przeżycia wg rozmiaru planszy",
            "sekundy",
            size_labels,
            _rt_bot_series(by_size, bots_order, size_vals, "board_size", "survival_s"),
            percent=False,
        )
        _save_grouped(
            f"{out_prefix}_decision_by_board_size",
            "Średni czas decyzji [ms] wg rozmiaru planszy",
            "ms / decyzja",
            size_labels,
            _rt_bot_series(by_size, bots_order, size_vals, "board_size", "decision_ms"),
            percent=False,
        )
        _save_grouped(
            f"{out_prefix}_ops_by_board_size",
            "Średnia liczba ops/ruch wg rozmiaru planszy",
            "ops / ruch",
            size_labels,
            _rt_bot_series(by_size, bots_order, size_vals, "board_size", "ops_mean"),
            percent=False,
        )

    # Survival × opponent × board size (2p / 3p / 4p — rozbite po obecności rywala)
    if not exp_all.empty:
        by_surv_opp = aggregate_realtime(
            exp_all, ["n_players", "board_size", "bot", "opponent"]
        ).sort_values(["n_players", "board_size", "bot", "opponent"])
        tables["survival_by_size_vs_opponent"] = _records(by_surv_opp)
        md += _md_table(
            "5b. Średni czas przeżycia i wygrane na danym rozmiarze względem obecnego w meczu przeciwnika (2p/3p/4p)",
            by_surv_opp,
            ["n_players", "board_size", "bot", "opponent", "games", "win_rate",
             "placement_mean", "survival_s", "duration_s", "decision_ms"],
        )
        # Wykresy po botach (uśrednione po wszystkich dostępnych trybach lub w ramach jedynego trybu)
        by_surv_opp_all = aggregate_realtime(
            exp_all, ["board_size", "bot", "opponent"]
        ).sort_values(["board_size", "bot", "opponent"])
        for bot in bots_order:
            sub = by_surv_opp_all[by_surv_opp_all["bot"] == bot]
            opps = _ordered(sub["opponent"].unique())
            if not opps:
                continue
            series = []
            for opp in opps:
                row = sub[sub["opponent"] == opp].set_index("board_size").reindex(size_vals)
                series.append(_series(f"vs {opp}", row["survival_s"].fillna(0)))
            _save_grouped(
                f"{out_prefix}_survival_{bot}_vs_opp_by_size",
                f"Czas przeżycia {bot} gdy w meczu jest dany przeciwnik (wg rozmiaru planszy)",
                "sekundy",
                size_labels,
                series,
                percent=False,
            )

    # --- 6. Bomby ---
    by_bomb = aggregate_realtime(df, ["bomb_timer", "bomb_radius", "bot"]).sort_values(
        ["bomb_timer", "bomb_radius", "bot"]
    )
    tables["by_bomb_params"] = _records(by_bomb)
    md += _md_table(
        "6. Wpływ zapalnika (3/4/5) i promienia startowego (1/2)",
        by_bomb,
        ["bomb_timer", "bomb_radius", "bot", "games", "win_rate", "draw_rate",
         "self_kill_rate", "survival_s", "decision_ms"],
    )
    bomb_labels = sorted(
        {(int(t), int(r)) for t, r in zip(df["bomb_timer"], df["bomb_radius"])},
        key=lambda x: (x[0], x[1]),
    )
    if bomb_labels:
        bomb_keys = [f"t{t}r{r}" for t, r in bomb_labels]
        bomb_view = by_bomb.copy()
        bomb_view["bomb_label"] = bomb_view.apply(
            lambda r: f"t{int(r['bomb_timer'])}r{int(r['bomb_radius'])}", axis=1
        )
        _save_grouped(
            f"{out_prefix}_by_bomb_params",
            "Odsetek zwycięstw wg parametrów bomby (timer × radius)",
            "% wygranych",
            bomb_keys,
            _rt_bot_series(bomb_view, bots_order, bomb_keys, "bomb_label", "win_rate", with_ci=True),
        )
        _save_grouped(
            f"{out_prefix}_selfkill_by_bomb",
            "Odsetek samobójstw (self-kill) wg parametrów bomby",
            "% self-kill",
            bomb_keys,
            _rt_bot_series(bomb_view, bots_order, bomb_keys, "bomb_label", "self_kill_rate"),
        )

    # --- 7. Power-upy: rate + typy ---
    by_pu = aggregate_realtime(df, ["powerup_rate", "bot"]).sort_values(["powerup_rate", "bot"])
    tables["by_powerup_rate"] = _records(by_pu)
    md += _md_table(
        "7. Wpływ szansy wypadnięcia ulepszeń (0% – 100%)",
        by_pu,
        ["powerup_rate", "bot", "games", "win_rate", "draw_rate", "powerups_per_game",
         "pu_bomb_up", "pu_fire_up", "pu_speed_up", "pu_kick", "pu_throw",
         "kicks_per_game", "throws_per_game", "survival_s"],
    )
    pu_vals = sorted(df["powerup_rate"].unique())
    if pu_vals:
        pu_labels = [f"{int(round(100 * v))}%" for v in pu_vals]
        _save_grouped(
            f"{out_prefix}_by_powerup_rate",
            "Odsetek zwycięstw wg szansy power-upów",
            "% wygranych",
            pu_labels,
            _rt_bot_series(by_pu, bots_order, pu_vals, "powerup_rate", "win_rate", with_ci=True),
        )
        _save_grouped(
            f"{out_prefix}_pickups_by_powerup_rate",
            "Średnia liczba zebranych nagród wg szansy power-upów",
            "nagrody / grę",
            pu_labels,
            _rt_bot_series(by_pu, bots_order, pu_vals, "powerup_rate", "powerups_per_game"),
            percent=False,
        )

    # Typy power-upów (średnio / grę, tylko gdy powerupy włączone)
    pu_on = df[df["powerup_rate"] > 0] if "powerup_rate" in df.columns else df
    if len(pu_on) > 0:
        by_pu_types = aggregate_realtime(pu_on, ["bot"])
        by_pu_types = by_pu_types.set_index("bot").reindex(bots_order).reset_index()
        tables["powerup_types"] = _records(by_pu_types)
        md += _md_table(
            "7b. Rozbicie zebranych ulepszeń na typy (mecze z powerup_rate > 0)",
            by_pu_types,
            ["bot", "games", "powerups_per_game", "pu_bomb_up", "pu_fire_up",
             "pu_speed_up", "pu_kick", "pu_throw", "kicks_per_game", "throws_per_game"],
        )
        type_labels = [label for _src, _dst, label in POWERUP_TYPE_COLS]
        type_series = []
        for bot in bots_order:
            row = by_pu_types[by_pu_types["bot"] == bot]
            if row.empty:
                vals = [0.0] * len(POWERUP_TYPE_COLS)
            else:
                vals = [float(row.iloc[0][dst]) for _src, dst, _label in POWERUP_TYPE_COLS]
            type_series.append(_series(bot, vals))
        _save_grouped(
            f"{out_prefix}_powerup_types",
            "Średnia liczba zebranych ulepszeń wg typu",
            "szt. / grę",
            type_labels,
            type_series,
            percent=False,
        )

    # --- 8. Gęstość skrzyń ---
    by_dens = aggregate_realtime(df, ["box_density", "bot"]).sort_values(["box_density", "bot"])
    tables["by_box_density"] = _records(by_dens)
    md += _md_table(
        "8. Wpływ zagęszczenia skrzyń (10% – 70%)",
        by_dens,
        ["box_density", "bot", "games", "win_rate", "draw_rate", "survival_s", "duration_s",
         "boxes_per_game", "powerups_per_game", "decision_ms"],
    )
    dens_vals = sorted(df["box_density"].unique())
    if dens_vals:
        dens_labels = [f"{int(round(100 * v))}%" for v in dens_vals]
        _save_grouped(
            f"{out_prefix}_by_box_density",
            "Odsetek zwycięstw wg zagęszczenia skrzyń",
            "% wygranych",
            dens_labels,
            _rt_bot_series(by_dens, bots_order, dens_vals, "box_density", "win_rate", with_ci=True),
        )
        _save_grouped(
            f"{out_prefix}_survival_by_box_density",
            "Średni czas przeżycia wg zagęszczenia skrzyń",
            "sekundy",
            dens_labels,
            _rt_bot_series(by_dens, bots_order, dens_vals, "box_density", "survival_s"),
            percent=False,
        )

    # --- 9. Ulepszenia / „fizyka” włączona vs wyłączona ---
    # W realtime kick/throw (fizyka) są dostępne dopiero gdy wypadają ulepszenia ze skrzyń.
    pu_cmp, agg_pu_off, agg_pu_on = _rt_powerups_on_off_compare(df, bots_order)
    if not pu_cmp.empty:
        tables["compare_powerups_on_off"] = _records(pu_cmp)
        md += _md_table(
            "9. Porównanie: ulepszenia wyłączone (rate=0%) vs włączone (rate>0%) "
            "— w tym kick/throw (= fizyka interaktywna)",
            pu_cmp,
            ["bot", "wr_pu_off", "wr_pu_on", "wr_pu_diff_pp",
             "selfkill_pu_off", "selfkill_pu_on",
             "kicks_pu_off", "kicks_pu_on", "throws_pu_off", "throws_pu_on",
             "ms_pu_off", "ms_pu_on", "cpu_game_pu_off", "cpu_game_pu_on",
             "ops_pu_off", "ops_pu_on", "energy_pu_off", "energy_pu_on"],
        )
        _save_grouped(
            f"{out_prefix}_powerups_on_off_winrate",
            "Odsetek zwycięstw: bez ulepszeń vs z ulepszeniami",
            "% wygranych",
            bots_order,
            [
                _series("bez ulepszeń (0%)", pu_cmp.set_index("bot").reindex(bots_order)["wr_pu_off"]),
                _series("z ulepszeniami (>0%)", pu_cmp.set_index("bot").reindex(bots_order)["wr_pu_on"]),
            ],
        )
        _save_grouped(
            f"{out_prefix}_powerups_on_off_cost",
            "Koszt CPU/grę: bez ulepszeń vs z ulepszeniami",
            "ms CPU / grę",
            bots_order,
            [
                _series("bez ulepszeń", pu_cmp.set_index("bot").reindex(bots_order)["cpu_game_pu_off"]),
                _series("z ulepszeniami", pu_cmp.set_index("bot").reindex(bots_order)["cpu_game_pu_on"]),
            ],
            percent=False,
        )
        _save_grouped(
            f"{out_prefix}_powerups_on_off_physics_actions",
            "Akcje fizyczne (kopnięcia / rzuty) bez vs z ulepszeniami",
            "akcje / grę",
            bots_order,
            [
                _series("kopnięcia (bez)", pu_cmp.set_index("bot").reindex(bots_order)["kicks_pu_off"]),
                _series("kopnięcia (z)", pu_cmp.set_index("bot").reindex(bots_order)["kicks_pu_on"]),
                _series("rzuty (bez)", pu_cmp.set_index("bot").reindex(bots_order)["throws_pu_off"]),
                _series("rzuty (z)", pu_cmp.set_index("bot").reindex(bots_order)["throws_pu_on"]),
            ],
            percent=False,
        )

    # --- 10. Zużycie zasobów + energia ---
    resources = overall.copy()
    tables["resources"] = _records(resources)
    md += _md_table(
        "10. Zużycie zasobów obliczeniowych, pamięci i energii "
        f"(założenie {ASSUMED_CPU_WATTS:.0f} W procesora)",
        resources,
        ["bot", "games", "decision_ms", "decision_ms_max", "cpu_ms_mean", "cpu_ms_sum",
         "ops_mean", "ops_sum", "rss_kb_mean", "rss_kb_max", "energy_mwh_game"],
    )
    _save_grouped(
        f"{out_prefix}_decision_ms_overall",
        "Średni czas podejmowania decyzji [ms]",
        "ms / decyzja",
        bots_order,
        [_series("decision_ms", overall.set_index("bot").reindex(bots_order)["decision_ms"])],
        percent=False,
    )
    _save_grouped(
        f"{out_prefix}_cpu_ms_overall",
        "Średni koszt CPU na grę [ms]",
        "ms CPU / grę",
        bots_order,
        [_series("cpu_ms_sum", overall.set_index("bot").reindex(bots_order)["cpu_ms_sum"])],
        percent=False,
    )
    _save_grouped(
        f"{out_prefix}_energy_mwh_overall",
        f"Szacunkowa energia na grę [mWh] (CPU ≈ {ASSUMED_CPU_WATTS:.0f} W)",
        "mWh / grę",
        bots_order,
        [_series("energy_mwh_game", overall.set_index("bot").reindex(bots_order)["energy_mwh_game"])],
        percent=False,
    )

    # --- 11. bot_efficiency_cost + ekonomia rozrywki ---
    eff = _rt_efficiency_rows(overall)
    tables["bot_efficiency"] = _records(eff)
    md += _md_table(
        "11. Efektywność botów (skuteczność vs koszt CPU / energii) — analog `bot_efficiency_cost`",
        eff,
        ["bot", "games", "win_rate", "decision_ms", "cpu_ms_sum", "ops_mean",
         "energy_mwh_game", "wins_per_wh", "wr_per_cpu_s", "cpu_per_wr"],
    )
    charts.append(_plot_rt_efficiency_cost(overall, plots / f"{out_prefix}_bot_efficiency_cost.png"))

    be_vs_mc = _rt_breakeven_vs_reference(overall, ref_bot="MonteCarlo")
    if not be_vs_mc.empty:
        tables["economy_vs_montecarlo"] = _records(be_vs_mc)
        md += _md_table(
            "11b. Ekonomia względem MonteCarlo (tańszy bot jako przeciwnik w rozrywce)",
            be_vs_mc,
            ["bot", "ref_bot", "win_rate", "ref_cpu_ms", "bot_cpu_ms", "saved_cpu_ms",
             "saved_mwh", "breakeven_vs_mc_games"],
        )
        md += [
            f"_Założenie mocy CPU: **{ASSUMED_CPU_WATTS:.0f} W**. "
            "`breakeven_vs_mc_games` = ile gier tańszego bota zużywa łącznie tyle energii, "
            "co **jedna** gra MonteCarlo._",
            "",
        ]

    # --- 12. Trudność przeciwnika vs zużycie zasobów (2p / 3p / 4p) ---
    if not exp_all.empty:
        by_opp = aggregate_realtime(exp_all, ["n_players", "bot", "opponent"])
        # trudność przeciwnika = jego ogólny win_rate (im wyższy, tym trudniejszy)
        opp_strength = overall.set_index("bot")["win_rate"].to_dict()
        by_opp["difficulty"] = by_opp["opponent"].map(opp_strength).fillna(0.5)
        by_opp["challenge_cost_ms"] = by_opp["cpu_ms_sum"] * by_opp["difficulty"]
        by_opp = by_opp.sort_values(["n_players", "bot", "difficulty"], ascending=[True, True, False])
        tables["difficulty_vs_resources"] = _records(by_opp)
        md += _md_table(
            "12. Trudność przeciwnika a zużycie zasobów (2p / 3p / 4p): "
            "difficulty = ogólny WR przeciwnika; challenge_cost = CPU×difficulty",
            by_opp,
            ["n_players", "bot", "opponent", "difficulty", "games", "win_rate",
             "placement_mean", "survival_s", "decision_ms", "cpu_ms_sum",
             "energy_mwh_game", "challenge_cost_ms"],
        )
        # Uśrednione po trybach (lub jedyny tryb w pliku) do wykresów per bot
        by_opp_all = aggregate_realtime(exp_all, ["bot", "opponent"])
        by_opp_all["difficulty"] = by_opp_all["opponent"].map(opp_strength).fillna(0.5)
        by_opp_all["challenge_cost_ms"] = by_opp_all["cpu_ms_sum"] * by_opp_all["difficulty"]
        for bot in bots_order:
            sub = by_opp_all[by_opp_all["bot"] == bot].sort_values("difficulty")
            if sub.empty:
                continue
            opp_labels = list(sub["opponent"])
            _save_grouped(
                f"{out_prefix}_resources_vs_opp_{bot}",
                f"{bot}: koszt CPU i WR gdy w meczu jest dany przeciwnik (posort. trudnością)",
                "ms CPU / WR",
                opp_labels,
                [
                    _series("CPU/grę [ms]", sub["cpu_ms_sum"]),
                    _series("WR × 1000", sub["win_rate"] * 1000.0),
                ],
                percent=False,
            )
        # W 3p/4p także trudność całego składu rywali (średni WR wszystkich przeciwników w meczu)
        if "opponents" in df.columns and (df["n_players"] > 2).any():
            def _group_difficulty(opps_str: Any) -> float:
                parts = [p.strip() for p in str(opps_str).split("+") if p.strip()]
                if not parts:
                    return 0.5
                return sum(opp_strength.get(p, 0.5) for p in parts) / len(parts)

            multi = df[df["n_players"] > 2].copy()
            multi["opponents_group"] = multi["opponents"].map(
                lambda s: "+".join(sorted(p.strip() for p in str(s).split("+") if p.strip()))
            )
            by_group = aggregate_realtime(multi, ["n_players", "bot", "opponents_group"])
            by_group["difficulty"] = by_group["opponents_group"].map(_group_difficulty)
            by_group["challenge_cost_ms"] = by_group["cpu_ms_sum"] * by_group["difficulty"]
            by_group = by_group.sort_values(["n_players", "bot", "difficulty"], ascending=[True, True, False])
            tables["difficulty_by_opponents_group"] = _records(by_group)
            md += _md_table(
                "12b. Trudność pełnego składu rywali w grach 3p/4p vs zasoby "
                "(difficulty = średni WR rywali w meczu)",
                by_group,
                ["n_players", "bot", "opponents_group", "difficulty", "games", "win_rate",
                 "placement_mean", "survival_s", "decision_ms", "cpu_ms_sum",
                 "energy_mwh_game", "challenge_cost_ms"],
            )

        # Scatter: difficulty przeciwnika vs energia/grę
        fig, ax = plt.subplots(figsize=(7.2, 4.8))
        for bot in bots_order:
            sub = by_opp_all[by_opp_all["bot"] == bot]
            ax.scatter(sub["difficulty"] * 100, sub["energy_mwh_game"], s=80, label=bot, zorder=3)
            for _, r in sub.iterrows():
                ax.annotate(r["opponent"], (r["difficulty"] * 100, r["energy_mwh_game"]),
                            textcoords="offset points", xytext=(5, 4), fontsize=7.5)
        ax.set_xlabel("Trudność przeciwnika (jego ogólny WR) [%]")
        ax.set_ylabel("Energia tej rozgrywki [mWh / grę]")
        ax.set_title("Trudność przeciwnika vs koszt energetyczny")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(plots / f"{out_prefix}_difficulty_vs_energy.png", dpi=130)
        plt.close(fig)
        charts.append(_chart(
            f"{out_prefix}_difficulty_vs_energy",
            "Trudność przeciwnika vs energia/grę",
            "mWh",
            bots_order,
            [_series(b, by_opp_all[by_opp_all["bot"] == b]["energy_mwh_game"]) for b in bots_order],
            percent=False,
        ))

    # Plot index in markdown
    plot_files = sorted(plots.glob("*.png"))
    if plot_files:
        md += ["## Indeks wykresów", ""]
        for pf in plot_files:
            md.append(f"- `{pf.name}`")
        md.append("")

    summary_path = out_dir / "summary.json"
    tables_path = out_dir / "tables.md"
    summary_obj = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "realtime",
        "out_dir": str(out_dir),
        "source_files": [p.name for p in csv_files],
        "unique_games": int(unique_games),
        "rows": int(len(df)),
        "charts": charts,
        "tables": tables,
    }
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary_obj, f, ensure_ascii=False, indent=2)
    with open(tables_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print(
        f"Analiza realtime: {unique_games} gier → {tables_path} + {summary_path} "
        f"({len(plot_files)} wykresów w {plots})."
    )
    return summary_obj


def _md_table(title: str, df: pd.DataFrame, columns: list[str]) -> list[str]:
    avail = [c for c in columns if c in df.columns]
    lines = [f"## {title}", "", "| " + " | ".join(HEADERS.get(c, c) for c in avail) + " |",
             "|" + "---|" * len(avail)]
    for rec in df.to_dict("records"):
        cells = []
        for c in avail:
            v = rec[c]
            if c in PERCENT_COLUMNS:
                cells.append(f"{100 * v:.1f}%")
            elif c == "wr_diff_pp":
                cells.append(f"{v:+.1f} p.p.")
            elif isinstance(v, float):
                cells.append(f"{v:.4f}" if abs(v) < 0.1 and v != 0 else f"{v:.2f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return lines + [""]
