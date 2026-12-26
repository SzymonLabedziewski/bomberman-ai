# Pure AI V2 (realtime): Recurrent Maskable PPO

W meczu bot wybiera akcję wyłącznie siecią (`argmax`), z maską reguł silnika. Nie ma BFS, `escape_path` ani innych
heurystyk. Planner i MonteCarlo występują tylko w treningu: jako nauczyciele (BC), sparingpartnerzy i w ewaluacji.

| Moduł | Rola |
|---|---|
| `obs_rt.py` | obserwacja 23×15×15 + 48 skalarów, wspólna dla treningu i meczu |
| `rewards_rt.py` | nagrody i shaping (tylko trening) |
| `nn_ppo.py`, `nn_model.py` | sieć ResNet + GRU w PyTorchu i jej inferencja w NumPy |
| `vec_env_rt.py` | równoległe gry, liga, demonstracje |
| `train_ppo.py` | BC, DAgger, PPO, walidacja; parametry w `configs/train_ppo_rt.json` |
| `weights_gate.py` | ewaluacja na osobnych ziarnach i awans wag do produkcji |

## Komendy

```bash
source .venv/bin/activate && mkdir -p logs

# 1. Próba całego procesu
python -u -m bomberman train --realtime --run-id proba --total-steps 300000 --bc-steps 100000 --workers 12

# 2. Pełny trening
python -u -m bomberman train --realtime --run-id v2 --workers 12 2>&1 | tee -i logs/ppo_v2.txt

# 3. Wznowienie (Ctrl+C zapisuje latest.pt); --total-steps może być większe
python -u -m bomberman train --realtime --resume models/rt_pure_ai/runs/v2/latest.pt 2>&1 | tee -i -a logs/ppo_v2.txt

# 4. Ewaluacja wag
python -m bomberman.realtime.weights_gate --weights models/rt_pure_ai/runs/v2/best.npz --games 50
```

Wagi trafiają do gry (`models/rt_pure_ai/pure_ai_rt.npz`) dopiero po przejściu bramki; poprzednie są kopiowane do
`models/rt_pure_ai/backup_promotions/`.

## Co obserwować w logu

- `aWR` (aktywne wygrane) i jego rozbicie na przeciwników powinno rosnąć, a `sk` (samobójstwa) spadać.
- `b` (bomby na grę) poniżej 1,5 oznacza powrót do biernej gry.
- `[DAgger k/4]` podaje samobójstwa ucznia przed każdą rundą, a `[DAgger koniec]` po ostatniej; liczba na bombę
  powinna maleć (Planner w tych samych warunkach: ok. 0,01, bieg v2 przy 3 mln kroków: ok. 0,14).
- `ret` nie jest miarą postępu: dłuższe gry zbierają więcej kary czasowej, więc może spadać, gdy bot żyje dłużej.
- `sk` oceniaj razem z `b`: bot, który kładzie więcej bomb, ma więcej okazji do samobójstwa.
- `kl` stale powyżej 0,08 lub `ent` poniżej 0,15 przed 40% treningu: obniż `lr_start` albo podnieś `ent_coef_start`.
- `ev` (jakość krytyka) powinno iść w stronę 1.
- `shaping_share` w `metrics.jsonl` powyżej 0,6 po 30% treningu: bot optymalizuje premie zamiast wygranych.

## Zmiany względem audytu

| Audyt | Tutaj | Powód |
|---|---|---|
| BC na pojedynczych klatkach z `h = 0` | BC na sekwencjach z ciągłym stanem GRU | inaczej GRU trafia do PPO bez nauki korzystania z pamięci |
| BC uczy tylko polityki | BC uczy też krytyka | losowy krytyk psuje sklonowaną politykę w pierwszych aktualizacjach |
| naśladowanie wszystkich akcji | bez 2,5 s przed samobójstwem nauczyciela | Planner i MonteCarlo w realtime też wysadzają same siebie |
| nauczyciel tylko w BC | podpowiedź Plannera w każdym kroku PPO, z malejącą wagą | sama nagroda nie nauczyła uciekać od bomb: v3 ryzykował, v4 przestał je kłaść |
| gamma 0,99 | 0,995 | przy 15 decyzjach/s 0,99 daje półokres 4,6 s, a 0,995 9,2 s |
| samo BC | po BC 4 rundy DAgger (Ross i in., 2011) | sieć po samym BC, losując akcje, wysadzała się w ok. 90% gier: nie znała stanów po własnych błędach |
| self-play tylko z ligą | dodatkowo gry lustrzane z danymi z obu stron | więcej próbek z tej samej symulacji |
| premia za entropię 0,025 → 0,005 | 0,01 → 0,002 | w biegu v2 po wygaśnięciu kickstartu losowość wzrosła dwukrotnie, a bot przestał się poprawiać |
| stała liczba epok PPO | przerwanie po przekroczeniu `target_kl` | ogranicza zbyt duże zmiany polityki |
| ruch w ścianę zawsze zamaskowany | dozwolony, gdy gracz ma rzut i obraca się | rzut leci w stronę `face`, także nad ścianą |
| cofnięcie po 3 walidacjach poniżej rekordu | dopiero 0,15 poniżej rekordu | rekord to maksimum z zaszumionych pomiarów |
| próg z dowolnego `.meta.json` | tylko z tego samego protokołu | wynik starego DQN nie jest porównywalny |

Sprawdzone i odrzucone: dojazd na środek pola przy STAY nie zmniejszył samobójstw (22,1% i 22,5%, po 240 gier).

## Zmiany po biegu v3

- **Nagrody:** krok −0,0025 → −0,001, dopłata za samobójstwo −0,35 → −0,60, skrzynia 0,08 → 0,05, nagroda 0,15 → 0,10,
  zagrożenie 0,12 → 0,06, pułapka 0,35 → 0,25. Przy starych wartościach bomba z 7% ryzykiem śmierci się opłacała.
- **Plansze:** wszystkie rozmiary i podłoża od początku. Bot uczony na 7×7 i 9×9 ginął na 13×13 pięć razy częściej.
- **Bieg v4 się załamał:** po samej zmianie nagród bot w ok. 3 mln kroków przestał kłaść bomby (3,9 → 0). Dlatego v5
  uczy się z podpowiedzi Plannera: 2 mln kroków tylko z nich, potem razem z nagrodą (waga 0,5 → 0,05 do 10 mln).
  Nagrody za skrzynię i ulepszenie wróciły do 0,08 i 0,15.
- **Bieg v5 stanął na 77% zgodności z Plannerem.** Dwóch Plannerów w zagrożeniu zgadza się w 100%, ale sieć po
  przesunięciu tego samego obrazu o 1–2 pola myliła się dwa razy częściej (trafność 83% → 67%). Od v6 sieć ma okno cech
  7×7 wokół gracza, a podpowiedzi w zagrożeniu ważą 3 razy więcej. `accZ` w logu to zgodność w zagrożeniu.
- **Sprawdzone i odrzucone:** losowanie akcji w meczu zamiast argmax (360 gier na temperaturę, brak różnicy).

## Wynik biegu v6 (model w grze)

1920 gier na planszach nieużywanych w treningu ani w walidacji: 60 s, wszystkie podłoża, rozmiary 7–13, po równo
przeciwko Plannerowi, MonteCarlo i RandomSafe.

| Bot | Wygrane | Porażki | Gry zakończone samobójstwem |
|---|---|---|---|
| v6, 25 mln kroków | 48% | 13% | 7% |
| v6, 16,6 mln (najwyższy `val_score`) | 47% | 18% | 12% |
| Planner | 39% | 18% | 10% |

Bezpośrednio przeciw Plannerowi: 27% wygranych, 8% porażek, 65% remisów.

W grze jest wersja z 25 mln, choć bramka jej nie wybrała: rekord z 150 gier bywa szczęśliwym trafem, więc po treningu
warto porównać `best.npz` z ostatnim zapisem na większej liczbie gier.
