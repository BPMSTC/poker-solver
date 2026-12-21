from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import tkinter as tk

RANKS = "23456789TJQKA"
RANK_GRID = list("AKQJT98765432")
RANK_INDEX = {rank: idx for idx, rank in enumerate(RANK_GRID)}
SUITS = "shdc"
ALL_CARDS = [f"{r}{s}" for r in RANKS for s in SUITS]
ALL_COMBOS = [
    f"{ALL_CARDS[i]}{ALL_CARDS[j]}"
    for i in range(len(ALL_CARDS))
    for j in range(i + 1, len(ALL_CARDS))
]

ALGORITHM_INFO: Dict[str, Tuple[str, str, str]] = {
    "CFR+": (
        "Recommended",
        "Fast, stable convergence with non-negative regrets.",
        "CFR+ floors negative regrets at zero after each iteration and weights later "
        "iterations linearly. Best default choice for most river spots.",
    ),
    "Discounted CFR": (
        "Fastest on big trees",
        "Decays old regrets and emphasizes recent strategies.",
        "DCFR (alpha=1.5, beta=0, gamma=2) discounts earlier iterations aggressively "
        "so large, deep betting trees often reach low exploitability faster.",
    ),
    "Linear CFR": (
        "Balanced",
        "Weights both regrets and strategies linearly by iteration.",
        "Linear CFR gives iteration t weight t without flooring regrets. Very reliable "
        "and smooth on medium-sized river subgames.",
    ),
    "CFR": (
        "Baseline",
        "Classic Counterfactual Regret Minimization (uniform average).",
        "Vanilla CFR weights every iteration equally. Useful as a textbook reference "
        "or for comparing convergence against CFR+ and DCFR.",
    ),
    "Monte Carlo CFR": (
        "Sampling",
        "Randomly samples hands & opponent actions per iteration.",
        "External-sampling MCCFR updates much faster per iteration with low memory, "
        "but converges noisily and requires far more iterations than CFR+.",
    ),
}

BET_SIZE_PRESETS: List[Tuple[str, str]] = [
    ("33 / 75%", "0.33,0.75"),
    ("50 / 100%", "0.5,1.0"),
    ("33 / 67 / 125%", "0.33,0.67,1.25"),
    ("Pot Only", "1.0"),
]

RANGE_PRESETS: Dict[str, List[str]] = {
    "Top 15%": [
        "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77",
        "AKs", "AQs", "AJs", "ATs", "KQs", "KJs", "KTs", "QJs", "QTs", "JTs",
        "AKo", "AQo", "AJo", "KQo",
    ],
    "Top 30%": [
        "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55",
        "AKs", "AQs", "AJs", "ATs", "A9s", "A8s", "A7s", "A6s", "A5s", "A4s", "A3s", "A2s",
        "KQs", "KJs", "KTs", "K9s", "K8s",
        "QJs", "QTs", "Q9s",
        "JTs", "J9s",
        "T9s", "98s", "87s",
        "AKo", "AQo", "AJo", "ATo",
        "KQo", "KJo", "KTo",
        "QJo", "QTo",
        "JTo",
    ],
    "Top 50%": [
        "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "44", "33", "22",
        "AKs", "AQs", "AJs", "ATs", "A9s", "A8s", "A7s", "A6s", "A5s", "A4s", "A3s", "A2s",
        "KQs", "KJs", "KTs", "K9s", "K8s", "K7s", "K6s", "K5s", "K4s", "K3s", "K2s",
        "QJs", "QTs", "Q9s", "Q8s", "Q7s", "Q6s", "Q5s",
        "JTs", "J9s", "J8s", "J7s",
        "T9s", "T8s", "T7s",
        "98s", "97s",
        "87s", "86s",
        "76s", "75s",
        "65s", "54s",
        "AKo", "AQo", "AJo", "ATo", "A9o", "A8o", "A7o", "A6o", "A5o", "A4o", "A3o", "A2o",
        "KQo", "KJo", "KTo", "K9o", "K8o", "K7o",
        "QJo", "QTo", "Q9o", "Q8o",
        "JTo", "J9o", "J8o",
        "T9o", "T8o",
        "98o",
    ],
    "Pocket Pairs": [
        "AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "44", "33", "22",
    ],
    "Broadways": [
        "AA", "KK", "QQ", "JJ", "TT",
        "AKs", "AQs", "AJs", "ATs", "KQs", "KJs", "KTs", "QJs", "QTs", "JTs",
        "AKo", "AQo", "AJo", "ATo", "KQo", "KJo", "KTo", "QJo", "QTo", "JTo",
    ],
}

QUICK_GUIDE_SECTIONS: List[Tuple[str, str]] = [
    (
        "1. How a River Subgame Works",
        "All 5 community cards (flop, turn, and river) are already on the felt. This solver finds "
        "a near-optimal (Nash equilibrium) betting strategy for the final street:\n"
        "  \u2022 Player 0 (OOP): Out of Position \u2014 acts first.\n"
        "  \u2022 Player 1 (IP): In Position \u2014 acts second (or closes action after a bet).\n"
        "Because no random cards remain to be dealt, the river can be solved cleanly and quickly "
        "from three inputs: the 5-card board, pot/stack sizes, and each player's starting range.",
    ),
    (
        "2. Reading the 13x13 Hand Range Matrix",
        "Every cell groups hands of the same rank pattern:\n"
        "  \u2022 Diagonal (AA to 22): Pocket pairs (6 suit combinations each).\n"
        "  \u2022 Upper-Right (AKs, QJs, ...): Suited hands (4 combinations each).\n"
        "  \u2022 Lower-Left (AKo, QJo, ...): Offsuit hands (12 combinations each).\n"
        "  \u2022 Empty range = 100% Uniform: When no cells are painted, the player holds every "
        "valid hand not blocked by the 5 board cards (1,081 combos total out of 1,326).\n"
        "  \u2022 Star marker (*): Indicates custom suit-specific combo weights inside that cell.",
    ),
    (
        "3. Betting Tree & Advanced Bet Sizing",
        "Bet sizes are expressed as fractions of the current pot:\n"
        "  \u2022 0.33 = 33% pot bet    \u2022 0.5 = 50% pot bet    \u2022 1.0 = 100% pot-sized bet\n"
        "Raises are computed as a fraction of the pot AFTER calling, plus the call amount.\n"
        "Under Advanced bet sizing, you can override sizes by exact spot:\n"
        "  \u2022 OOP first bet = lead/donk bet    \u2022 IP first bet (vs chk) = bet after check\n"
        "  \u2022 OOP first raise = check-raise    \u2022 IP first raise = raise vs OOP lead\n"
        "  \u2022 OOP / IP next raise = 3-bet+ re-raises.",
    ),
    (
        "4. Understanding Exploitability & Run Controls",
        "Exploitability (% of pot) measures how much a perfect opponent who sees your exact "
        "strategy could gain above equilibrium:\n"
        "  \u2022 1.0% - 2.0%: Rough directional picture (very fast).\n"
        "  \u2022 0.25% - 0.5%: Solid study accuracy (recommended target).\n"
        "  \u2022 Under 0.1%: Near-exact Nash equilibrium.\n"
        "Run control modes:\n"
        "  \u2022 Max Iterations only: Runs that exact number of iterations.\n"
        "  \u2022 Target Exploitability only (blank Max Iterations): Doubles checkpoints until target met.\n"
        "  \u2022 Both set: Stops early as soon as Target Exploitability OR Max Iterations is reached.",
    ),
    (
        "5. Exploring the Solved Strategy",
        "After solving, switch to the Solution Explorer tab:\n"
        "  \u2022 Cell colors: Blue = Fold, Green = Check/Call, Red = Bet/Raise.\n"
        "  \u2022 Colored fill height: Shows how frequently that hand class reaches the selected node.\n"
        "  \u2022 Click next-action buttons (e.g., Check, Bet 500) to step down the betting tree.\n"
        "  \u2022 Hover any hand cell to preview exact suit combos; click the cell to pin it "
        "so you can scroll the combo list.",
    ),
]

THEORY_PRIMER_SECTIONS: List[Tuple[str, str]] = [
    (
        "What Is a River Subgame? (The 4 Streets of Hold'em)",
        "No-Limit Texas Hold'em has four betting rounds: Preflop (2 hole cards), Flop (3 board "
        "cards), Turn (4th card), and River (5th and final community card). A 'river subgame' "
        "freezes the action at the start of the river with all 5 board cards already revealed. "
        "No future cards can come, so hand strengths never change \u2014 making the river an "
        "ideal laboratory for understanding Game Theory Optimal (GTO) poker mathematically.",
    ),
    (
        "Position Advantage: OOP (Player 0) vs. IP (Player 1)",
        "In heads-up postflop poker, Player 0 is Out of Position (OOP) and must act first. "
        "Player 1 is In Position (IP) and acts second, seeing OOP's action first. Acting last "
        "lets IP control pot size and check back showdown hands for free. Because OOP faces "
        "this disadvantage, OOP often checks MANY strong hands (traps/check-raises) rather "
        "than betting every good hand \u2014 protecting the checking range from IP attacks.",
    ),
    (
        "GTO, Nash Equilibrium & Why Solvers Mix Actions",
        "A Nash Equilibrium (GTO strategy) is a pair of strategies where neither player can "
        "improve by changing strategy alone, even if the opponent sees their exact blueprint.\n"
        "Key intuition:\n"
        "  \u2022 Polarized bets: Strong value hands + bluffs (weak hands that cannot win at showdown).\n"
        "  \u2022 Bluff-catchers: Medium hands that beat bluffs and lose to value bets.\n"
        "  \u2022 Indifference: At equilibrium, the bettor bluffs just often enough that the caller "
        "breaks even (EV = 0 relative to folding) with bluff-catchers. That is why a single "
        "hand might say 'Bet 38% / Check 62%' \u2014 mixing keeps your range balanced.",
    ),
    (
        "Optimal Bluff-to-Value Ratio & Minimum Defense Frequency (MDF)",
        "When you bet size B into pot P, the opponent calls B to win P + B:\n"
        "  \u2022 Pot Odds for caller = B / (P + 2B) of the final pot.\n"
        "    Example: Bet 1,000 into 1,000 -> caller risks 1,000 to win 3,000 (needs 33.3% equity).\n"
        "  \u2022 Optimal bluff % of bettor's range = B / (P + 2B) (33.3% bluffs, 66.7% value).\n"
        "  \u2022 MDF (how often defender must continue vs pure bluffers) = P / (P + B).\n"
        "    Example: vs a pot-sized bet (B = P), MDF = 50%. vs a half-pot bet, MDF = 66.7%.",
    ),
    (
        "Ranges, Weights & Combinatorics (6 / 4 / 12 & 1,081)",
        "A 'range' is the weighted collection of hands a player could hold entering the river:\n"
        "  \u2022 Total Hold'em starting combos = C(52, 2) = 1,326.\n"
        "  \u2022 After dealing 5 river cards, 47 cards remain: C(47, 2) = 1,081 valid combos.\n"
        "  \u2022 Each Pocket Pair (e.g., AA) has up to C(4, 2) = 6 suit combinations.\n"
        "  \u2022 Each Suited hand (e.g., AKs) has up to 4 suit combinations.\n"
        "  \u2022 Each Offsuit hand (e.g., AKo) has up to 4 x 3 = 12 suit combinations.\n"
        "A fractional weight (like 0.5) means the player arrives with that hand half as often "
        "as a weight-1.0 hand (for instance, because they only called the turn 50% of the time).",
    ),
    (
        "Blockers (Card Removal) \u2014 Why Suits Matter on the River",
        "Because there is only one 52-card deck, the exact cards in your hand remove those "
        "cards from your opponent's possible holdings:\n"
        "  \u2022 Example on Ks Ts 7s 4d 2c (3 spades): Holding As5d (Ace of spades) makes it "
        "impossible for the opponent to hold the nut flush (As Xs). That makes As5d a prime "
        "bluff candidate while reducing how often they hold top-end hands.\n"
        "  \u2022 Conversely, holding a card that blocks your opponent's FOLDS (missed draws) "
        "makes a hand a WORSE bluff. That is why the Combo Strategy Inspector splits every "
        "hand class into exact visual suit pairs.",
    ),
    (
        "SPR (Stack-to-Pot Ratio) & Worked Pot-Fraction Raise Math",
        "SPR = Effective Stack / Starting Pot.\n"
        "  \u2022 Low SPR (< 2x): Top pair and two pair are often strong enough to play for stacks.\n"
        "  \u2022 High SPR (> 5x): Deep behind \u2014 multiple raises are possible, and nutted hands "
        "(straights, flushes, sets) gain huge leverage.\n"
        "Worked Raise Example (Pot = 1,000, Bet = 500, Raise Size = 1.0 = 100% pot):\n"
        "  1. Opponent bets 500 -> pot becomes 1,500.\n"
        "  2. Calling adds 500 -> pot-after-call becomes 2,000.\n"
        "  3. A 1.0x raise adds 100% of 2,000 = +2,000 on top of the call.\n"
        "  4. Total chips added by raiser = 500 (call) + 2,000 (raise) = 2,500 (final pot = 4,000).",
    ),
    (
        "How CFR Works & Comparing All 5 Solver Algorithms",
        "Counterfactual Regret Minimization (CFR) plays thousands of self-play iterations "
        "simultaneously across every hand combo. After each pass it measures 'regret' for not "
        "choosing each action, shifts future probabilities toward positive-regret actions, and "
        "averages strategies over time \u2014 mathematically guaranteed to approach Nash equilibrium:\n"
        "  \u2022 CFR+: Floors negative regrets to 0 + linear strategy weighting (Best default).\n"
        "  \u2022 Discounted CFR (DCFR): Decays old regrets (alpha=1.5, beta=0, gamma=2); often "
        "fastest on large, multi-raise trees.\n"
        "  \u2022 Linear CFR: Iteration t gets weight t (smooth, reliable).\n"
        "  \u2022 CFR (Vanilla): Uniform weights (textbook baseline, slower).\n"
        "  \u2022 Monte Carlo CFR (MCCFR): Samples 1 hand pair & opponent action per pass "
        "(low memory, noisy convergence, needs far more iterations).",
    ),
    (
        "All 6 Advanced Bet Sizing Controls Explained",
        "When left blank, each field inherits the main 'Bet sizes' list:\n"
        "  \u2022 OOP first bet: OOP leads out immediately at the start of the river (donk bet).\n"
        "  \u2022 IP first bet (vs chk): IP bets after OOP checks (probe / in-position stab).\n"
        "  \u2022 OOP first raise: OOP check-raises after checking and facing an IP bet.\n"
        "  \u2022 IP first raise: IP raises after OOP leads out with a first bet.\n"
        "  \u2022 OOP next raise: OOP 3-bet or later re-raise after a prior raise.\n"
        "  \u2022 IP next raise: IP 3-bet or later re-raise after a prior raise.\n"
        "Tip: Keeping raise trees simple (e.g., 1 raise size) cuts tree size and solve time sharply.",
    ),
]

WALKTHROUGH_STEPS: List[Dict[str, str]] = [
    {
        "id": "welcome",
        "title": "Step 1 of 8 \u2014 Welcome & River Subgame Concept",
        "target": "board",
        "what_it_does": (
            "The River Subgame Solver computes near-optimal (GTO) betting strategies for the "
            "final street of No-Limit Texas Hold'em. You configure the board, pot/stacks, bet "
            "sizes, and player ranges on the left/right panels, then run the fast C++ engine."
        ),
        "theory_note": (
            "Because all 5 community cards are already on the felt on the river, there is no "
            "more luck of the draw. Every hand has a fixed showdown rank, allowing exact "
            "game-theory math for value betting, bluffing, and bluff-catching."
        ),
        "try_tip": (
            "Want to see a finished solve immediately? Click 'Load Demo Spot' below or choose "
            "Walkthrough -> Load & Solve Guided Demo Spot from the top menu bar."
        ),
    },
    {
        "id": "board",
        "title": "Step 2 of 8 \u2014 5-Card River Board & Blockers",
        "target": "board",
        "what_it_does": (
            "The green felt displays the 5 community cards. Click any card (or 'Pick Cards...') "
            "to open the visual 52-card deck picker, click 'Random Board' for practice spots, "
            "or type shorthand like 'Ks Th 7s 4d 2s'."
        ),
        "theory_note": (
            "The 5 board cards automatically eliminate every impossible hole-card combo from "
            "both players' ranges (1,326 total combos shrink to 1,081 valid river combos). "
            "Watch how the Range Summary count updates immediately when cards change."
        ),
        "try_tip": (
            "Toggle '4-Color Deck' in the dark header bar to make flush textures jump out "
            "visually (Spades black, Hearts red, Diamonds blue, Clubs green)."
        ),
    },
    {
        "id": "pot_stack",
        "title": "Step 3 of 8 \u2014 Starting Pot, Effective Stack & SPR",
        "target": "pot_stack",
        "what_it_does": (
            "Enter the chips already in the pot before river action begins ('Starting Pot') "
            "and the remaining chips behind ('Effective Stack'). The readout below live-"
            "calculates SPR (Stack-to-Pot Ratio) and the maximum possible final pot."
        ),
        "theory_note": (
            "SPR = Effective Stack / Starting Pot. At low SPR (1x-2x), one-pair hands often "
            "play for stacks. At high SPR (5x+), players have room for check-raises and 3-bets, "
            "greatly increasing the leverage of nutted hands like flushes and full houses."
        ),
        "try_tip": (
            "Hover over 'Starting Pot' or 'Effective Stack' for quick inline tooltips. "
            "Also expand 'Solver binary settings' if you ever move the C++ executable."
        ),
    },
    {
        "id": "bet_tree",
        "title": "Step 4 of 8 \u2014 Betting Tree & Pot Fractions",
        "target": "bet_tree",
        "what_it_does": (
            "Define allowed bet sizes as fractions of the pot (0.5 = 50% pot, 1.0 = 100% pot). "
            "Quick preset buttons fill common abstractions, and the box below previews exact "
            "opening bet chip amounts. 'Include all-in' always allows shoving remaining chips."
        ),
        "theory_note": (
            "Larger bets give the opponent worse pot odds, so at equilibrium they allow you to "
            "bluff more often while forcing the opponent to fold more hands. More bet sizes "
            "build a more realistic tree, but exponentially increase solve time and memory."
        ),
        "try_tip": (
            "Start with 1-2 sizes (like '50 / 100%' or 'Pot Only') when exploring quickly, "
            "then add a third size (like '33 / 67 / 125%') for deeper study."
        ),
    },
    {
        "id": "adv_bets",
        "title": "Step 5 of 8 \u2014 Advanced Bet Sizing (By Position & Action)",
        "target": "adv_bets",
        "what_it_does": (
            "Expand this panel to customize bet and raise sizes separately for 6 distinct "
            "decision points: OOP first bet, IP first bet (vs check), OOP/IP first raise, "
            "and OOP/IP next raise (3-bet+). Blank fields fall back to your main Bet Sizes."
        ),
        "theory_note": (
            "Raises are sized as a fraction of the POT-AFTER-CALL, plus the call amount! "
            "Example: Pot 1,000, bet 500 -> calling makes 2,000. A 1.0 raise adds +2,000 on "
            "top (2,500 total committed). Both Python and the C++ solver honor all 6 fields."
        ),
        "try_tip": (
            "To model a standard river spot without huge raise trees, set 'OOP first raise' "
            "and 'IP first raise' to '1.0' (single pot-sized raise) while keeping multiple bet sizes."
        ),
    },
    {
        "id": "ranges",
        "title": "Step 6 of 8 \u2014 13x13 Player Ranges, Weights & Suits",
        "target": "ranges",
        "what_it_does": (
            "Paint which hands Player 0 (OOP, acts first) and Player 1 (IP, acts last) hold "
            "reaching the river. Use quick presets (Top 15%, Top 30%, Pairs, Broadways), drag "
            "to paint with a brush weight, or double-click any cell for suit-specific overrides."
        ),
        "theory_note": (
            "Diagonal = Pocket Pairs (6 combos). Upper-Right = Suited (4 combos). Lower-Left = "
            "Offsuit (12 combos). An EMPTY range means 100% Uniform (all unblocked combos). "
            "Star (*) marks custom suit weights. Exact suits matter because of card-removal blockers!"
        ),
        "try_tip": (
            "Click any cell in the 13x13 grid to inspect its visual suit combinations and see "
            "which combos are dimmed/blocked by the current river board."
        ),
    },
    {
        "id": "solver",
        "title": "Step 7 of 8 \u2014 Solver Algorithms & Run Controls",
        "target": "solver",
        "what_it_does": (
            "Choose a CFR algorithm (CFR+ is the best default), set 'Max Iterations' and/or "
            "'Target Exploit. (% pot)', and click 'Solve Subgame'. You can stop anytime with "
            "'Stop Solve' or save/load entire setups as JSON."
        ),
        "theory_note": (
            "Exploitability (% of pot) measures distance from Nash equilibrium. Under 0.5% is "
            "solid for study; under 0.1% is near-exact. Leave 'Max Iterations' blank to run "
            "until Target Exploitability is met, or fill both to stop whichever hits first."
        ),
        "try_tip": (
            "Try 'Discounted CFR' on larger 3-bet trees and compare convergence speed against "
            "'CFR+' inside the Solver Log tab."
        ),
    },
    {
        "id": "solution",
        "title": "Step 8 of 8 \u2014 Solution Explorer & Solver Log",
        "target": "solution",
        "what_it_does": (
            "When solving finishes, the Solution Explorer opens automatically. Pick decision "
            "nodes from the readable dropdown, step back with '<- Back', or click colored "
            "next-action buttons (Check ->, Bet 500 ->) to walk down the betting tree."
        ),
        "theory_note": (
            "Cell bar colors: Blue = Fold, Green = Check/Call, Red = Bet/Raise. The vertical "
            "fill height shows REACH % (how often that hand reached this branch). Notice how "
            "different suit combos of the same hand play differently because of blockers!"
        ),
        "try_tip": (
            "Hover any cell to preview its suit-combo strategy on the right. Click a cell to "
            "PIN it (yellow outline) so you can scroll through all its combos freely."
        ),
    },
]

SAMPLE_SCENARIOS: List[Dict[str, object]] = [
    {
        "name": "Default Full-Range River",
        "description": "Uniform 100% vs 100% on Ks Th 7s 4d 2s (pot 1,000, stack 9,500).",
        "board": "Ks Th 7s 4d 2s",
        "pot": 1000,
        "stack": 9500,
        "bet_sizes": "0.5,1.0",
        "oop_first_bets": "",
        "ip_first_bets": "",
        "oop_first_raises": "",
        "ip_first_raises": "",
        "oop_next_raises": "",
        "ip_next_raises": "",
        "include_all_in": True,
        "algo": "CFR+",
        "iterations": "500",
        "target_expl": "",
        "p0_preset": None,
        "p1_preset": None,
    },
    {
        "name": "Polarized vs Bluff-Catchers (Fast Demo)",
        "description": "Solves in <1s. OOP strong/broadway range vs IP pocket pairs on a dry river.",
        "board": "Ks Th 7d 4c 2h",
        "pot": 1000,
        "stack": 2000,
        "bet_sizes": "1.0",
        "oop_first_bets": "",
        "ip_first_bets": "",
        "oop_first_raises": "",
        "ip_first_raises": "",
        "oop_next_raises": "",
        "ip_next_raises": "",
        "include_all_in": True,
        "algo": "CFR+",
        "iterations": "400",
        "target_expl": "0.25",
        "p0_preset": "Top 15%",
        "p1_preset": "Pocket Pairs",
    },
    {
        "name": "Flush-Completing River & Blocker Study",
        "description": "3-spade river showing how spade blockers (e.g., As) drive bluffing frequencies.",
        "board": "Ks Ts 7s 4d 2c",
        "pot": 1200,
        "stack": 4800,
        "bet_sizes": "0.33,0.75,1.25",
        "oop_first_bets": "0.33,0.75",
        "ip_first_bets": "0.33,0.75,1.25",
        "oop_first_raises": "1.0",
        "ip_first_raises": "1.0",
        "oop_next_raises": "",
        "ip_next_raises": "",
        "include_all_in": True,
        "algo": "Discounted CFR",
        "iterations": "600",
        "target_expl": "0.5",
        "p0_preset": "Top 30%",
        "p1_preset": "Broadways",
    },
    {
        "name": "Low-SPR Short-Stack Decision (SPR 1.2x)",
        "description": "Pot 2,500 with 3,000 behind \u2014 shows how shallow stacks simplify bet trees.",
        "board": "Qh Jd 8c 5s 2d",
        "pot": 2500,
        "stack": 3000,
        "bet_sizes": "0.5,1.0",
        "oop_first_bets": "",
        "ip_first_bets": "",
        "oop_first_raises": "",
        "ip_first_raises": "",
        "oop_next_raises": "",
        "ip_next_raises": "",
        "include_all_in": True,
        "algo": "CFR+",
        "iterations": "400",
        "target_expl": "0.25",
        "p0_preset": "Top 30%",
        "p1_preset": "Top 30%",
    },
]


def _hand_class_for_combo(combo: str) -> str:
    r1, s1, r2, s2 = combo[0].upper(), combo[1].lower(), combo[2].upper(), combo[3].lower()
    if r1 == r2:
        return f"{r1}{r2}"
    high, low = (r1, r2) if RANK_INDEX[r1] <= RANK_INDEX[r2] else (r2, r1)
    suited = "s" if s1 == s2 else "o"
    return f"{high}{low}{suited}"


def describe_hand_class(label: str) -> str:
    if len(label) == 2:
        return f"{label} \u2014 Pocket Pair (up to 6 combos)"
    if label.endswith("s"):
        return f"{label} \u2014 Suited (up to 4 combos)"
    return f"{label} \u2014 Offsuit (up to 12 combos)"


def summarize_range(
    board: Sequence[str],
    cells: Dict[str, float],
    combos: Dict[str, float],
) -> dict:
    board_set = {f"{c[0].upper()}{c[1].lower()}" for c in board if len(c) == 2}
    is_uniform = not cells and not combos
    total_unblocked = 0
    active_combos = 0
    weighted_sum = 0.0

    for combo in ALL_COMBOS:
        c1 = combo[:2]
        c2 = combo[2:]
        if c1 in board_set or c2 in board_set:
            continue
        total_unblocked += 1
        if is_uniform:
            active_combos += 1
            weighted_sum += 1.0
        else:
            if combo in combos:
                w = float(combos[combo])
            else:
                w = float(cells.get(_hand_class_for_combo(combo), 0.0))
            if w > 0.0:
                active_combos += 1
                weighted_sum += w

    pct = (active_combos / total_unblocked * 100.0) if total_unblocked > 0 else 0.0
    if is_uniform:
        status_text = (
            f"Full Range: 100% Uniform (all {total_unblocked:,} unblocked combos)"
        )
    else:
        status_text = (
            f"Custom Range: {pct:.1f}% of hands "
            f"({active_combos:,} / {total_unblocked:,} unblocked combos)"
        )

    return {
        "is_uniform": is_uniform,
        "active_combos": active_combos,
        "total_unblocked": total_unblocked,
        "weighted_combos": weighted_sum,
        "pct_of_unblocked": pct,
        "status_text": status_text,
    }


def preview_bet_sizes(
    pot: int,
    stack: int,
    bet_sizes: Sequence[float],
    include_all_in: bool,
) -> str:
    if pot <= 0 or stack <= 0:
        return "Enter positive pot and stack values."
    spr = stack / float(pot)
    amounts = []
    seen = set()
    for size in bet_sizes:
        if size <= 0:
            continue
        amt = min(int(round(pot * size)), stack)
        if amt > 0 and amt not in seen:
            seen.add(amt)
            pct = int(round((amt / float(pot)) * 100.0))
            amounts.append(f"{amt:,} ({pct}%)")
    if include_all_in and stack not in seen:
        amounts.append(f"All-in {stack:,}")
    bets_text = ", ".join(amounts) if amounts else "Check only"
    return f"Opening bets: {bets_text}  |  SPR: {spr:.1f}x"


def describe_node_key(key: str, base_pot: int) -> dict:
    contrib = [0, 0]
    player = 0
    breadcrumbs: List[str] = []

    if key and key != "root":
        tokens = [tok for tok in key.split("/") if tok]
        for tok in tokens:
            actor_name = "OOP" if player == 0 else "IP"
            to_call = max(contrib) - contrib[player]
            if tok == "c":
                if to_call == 0:
                    breadcrumbs.append(f"{actor_name} Check")
                else:
                    contrib[player] += to_call
                    breadcrumbs.append(f"{actor_name} Call {to_call:,}")
            elif tok == "f":
                breadcrumbs.append(f"{actor_name} Fold")
            elif tok.startswith("b"):
                amt = int(tok[1:])
                contrib[player] += amt
                breadcrumbs.append(f"{actor_name} Bet {amt:,}")
            elif tok.startswith("r"):
                raise_amt = int(tok[1:])
                contrib[player] += to_call + raise_amt
                breadcrumbs.append(f"{actor_name} Raise +{raise_amt:,}")
            else:
                breadcrumbs.append(f"{actor_name} {tok}")
            player = 1 - player

    pot = base_pot + contrib[0] + contrib[1]
    to_call = max(contrib) - contrib[player]
    pot_odds_pct = (to_call / float(pot + to_call) * 100.0) if to_call > 0 and (pot + to_call) > 0 else 0.0
    actor_short = "OOP" if player == 0 else "IP"
    actor_label = (
        "Player 0 (OOP \u2014 Acts First)"
        if player == 0
        else "Player 1 (IP \u2014 Acts Last)"
    )

    if not breadcrumbs:
        display_label = f"[Start] OOP to act  (Pot: {pot:,})"
    else:
        path_text = " \u2192 ".join(breadcrumbs)
        if to_call > 0:
            display_label = f"{path_text}  |  {actor_short} faces {to_call:,} (Pot: {pot:,})"
        else:
            display_label = f"{path_text}  |  {actor_short} to act (Pot: {pot:,})"

    return {
        "key": key,
        "actor": player,
        "actor_short": actor_short,
        "actor_label": actor_label,
        "breadcrumbs": breadcrumbs,
        "display_label": display_label,
        "pot": pot,
        "to_call": to_call,
        "pot_odds_pct": pot_odds_pct,
    }


def format_action_label(token: str, to_call: int) -> str:
    if token == "f":
        return "Fold"
    if token == "c":
        return "Check" if to_call == 0 else f"Call {to_call:,}"
    if token.startswith("b"):
        return f"Bet {int(token[1:]):,}"
    if token.startswith("r"):
        return f"Raise +{int(token[1:]):,}"
    return token


class Tooltip:
    """Delayed hover tooltip for Tkinter widgets."""

    def __init__(
        self,
        widget: tk.Widget,
        text: str,
        delay_ms: int = 350,
        wraplength: int = 300,
    ) -> None:
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self.wraplength = wraplength
        self._after_id: str | None = None
        self._tip_window: tk.Toplevel | None = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._cancel, add="+")
        widget.bind("<ButtonPress>", self._cancel, add="+")

    def update_text(self, text: str) -> None:
        self.text = text

    def _schedule(self, _event: tk.Event | None = None) -> None:
        self._cancel()
        if not self.text:
            return
        self._after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel(self, _event: tk.Event | None = None) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._tip_window is not None:
            try:
                self._tip_window.destroy()
            except tk.TclError:
                pass
            self._tip_window = None

    def _show(self) -> None:
        self._after_id = None
        if self._tip_window is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 14
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        except tk.TclError:
            return
        tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tw.configure(bg="#0f172a")
        frame = tk.Frame(tw, bg="#0f172a", highlightbackground="#334155", highlightthickness=1)
        frame.pack()
        label = tk.Label(
            frame,
            text=self.text,
            bg="#0f172a",
            fg="#f8fafc",
            justify="left",
            wraplength=self.wraplength,
            padx=10,
            pady=6,
            font=("Segoe UI", 9),
        )
        label.pack()
        self._tip_window = tw
