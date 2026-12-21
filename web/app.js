"use strict";

var RANKS = "23456789TJQKA";
var RANK_GRID = ["A", "K", "Q", "J", "T", "9", "8", "7", "6", "5", "4", "3", "2"];
var RANK_INDEX = {};
for (var ri = 0; ri < RANK_GRID.length; ri++) {
    RANK_INDEX[RANK_GRID[ri]] = ri;
}
var SUITS = ["s", "h", "d", "c"];
var SUIT_LABELS = { s: "Spades", h: "Hearts", d: "Diamonds", c: "Clubs" };
var HAND_ORDER = [];
for (var rIdx = 0; rIdx < RANKS.length; rIdx++) {
    for (var sIdx = 0; sIdx < SUITS.length; sIdx++) {
        HAND_ORDER.push(RANKS[rIdx] + SUITS[sIdx]);
    }
}
var HAND_INDEX = {};
for (var hi = 0; hi < HAND_ORDER.length; hi++) {
    HAND_INDEX[HAND_ORDER[hi]] = hi;
}
var ALL_COMBOS = [];
for (var i = 0; i < HAND_ORDER.length; i++) {
    for (var j = i + 1; j < HAND_ORDER.length; j++) {
        ALL_COMBOS.push(HAND_ORDER[i] + HAND_ORDER[j]);
    }
}

var ALGORITHMS = [
    {
        label: "CFR+",
        value: "cfr+",
        badge: "Recommended",
        text: "Fast, stable convergence with non-negative regrets. CFR+ floors negative regrets at zero after each iteration and weights later iterations linearly. Best default choice for most river spots.",
    },
    {
        label: "Discounted CFR",
        value: "dcfr",
        badge: "Fastest on big trees",
        text: "Decays old regrets and emphasizes recent strategies. DCFR (alpha=1.5, beta=0, gamma=2) discounts earlier iterations aggressively so large, deep betting trees often reach low exploitability faster.",
    },
    {
        label: "Linear CFR",
        value: "lcfr",
        badge: "Balanced",
        text: "Weights both regrets and strategies linearly by iteration. Very reliable and smooth on medium-sized river subgames.",
    },
    {
        label: "CFR",
        value: "cfr",
        badge: "Baseline",
        text: "Classic Counterfactual Regret Minimization (uniform average). Useful as a textbook reference or for comparing convergence against CFR+ and DCFR.",
    },
    {
        label: "Monte Carlo CFR",
        value: "mccfr",
        badge: "Sampling",
        text: "Randomly samples hands & opponent actions per iteration. Updates much faster per pass with low memory, but converges noisily and requires far more iterations.",
    },
];

var RANGE_PRESETS = {
    "Top 15%": ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "AKs", "AQs", "AJs", "ATs", "KQs", "KJs", "KTs", "QJs", "QTs", "JTs", "AKo", "AQo", "AJo", "KQo"],
    "Top 30%": ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "AKs", "AQs", "AJs", "ATs", "A9s", "A8s", "A7s", "A6s", "A5s", "A4s", "A3s", "A2s", "KQs", "KJs", "KTs", "K9s", "K8s", "QJs", "QTs", "Q9s", "JTs", "J9s", "T9s", "98s", "87s", "AKo", "AQo", "AJo", "ATo", "KQo", "KJo", "KTo", "QJo", "QTo", "JTo"],
    "Top 50%": ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "44", "33", "22", "AKs", "AQs", "AJs", "ATs", "A9s", "A8s", "A7s", "A6s", "A5s", "A4s", "A3s", "A2s", "KQs", "KJs", "KTs", "K9s", "K8s", "K7s", "K6s", "K5s", "K4s", "K3s", "K2s", "QJs", "QTs", "Q9s", "Q8s", "Q7s", "Q6s", "Q5s", "JTs", "J9s", "J8s", "J7s", "T9s", "T8s", "T7s", "98s", "97s", "87s", "86s", "76s", "75s", "65s", "54s", "AKo", "AQo", "AJo", "ATo", "A9o", "A8o", "A7o", "A6o", "A5o", "A4o", "A3o", "A2o", "KQo", "KJo", "KTo", "K9o", "K8o", "K7o", "QJo", "QTo", "Q9o", "Q8o", "JTo", "J9o", "J8o", "T9o", "T8o", "98o"],
    "Pocket Pairs": ["AA", "KK", "QQ", "JJ", "TT", "99", "88", "77", "66", "55", "44", "33", "22"],
    "Broadways": ["AA", "KK", "QQ", "JJ", "TT", "AKs", "AQs", "AJs", "ATs", "KQs", "KJs", "KTs", "QJs", "QTs", "JTs", "AKo", "AQo", "AJo", "ATo", "KQo", "KJo", "KTo", "QJo", "QTo", "JTo"],
};

var SAMPLE_SCENARIOS = [
    {
        name: "Default Full-Range River",
        description: "Uniform 100% vs 100% on Ks Th 7s 4d 2s (pot 1,000, stack 9,500).",
        board: "Ks Th 7s 4d 2s",
        pot: 1000,
        stack: 9500,
        bet_sizes: "0.5,1.0",
        oop_first_bets: "",
        ip_first_bets: "",
        oop_first_raises: "",
        ip_first_raises: "",
        oop_next_raises: "",
        ip_next_raises: "",
        include_all_in: true,
        algo: "cfr+",
        iterations: "500",
        target_expl: "",
        p0_preset: null,
        p1_preset: null,
    },
    {
        name: "Polarized vs Bluff-Catchers (Fast Demo)",
        description: "Solves in <1s. OOP strong/broadway range vs IP pocket pairs on a dry river.",
        board: "Ks Th 7d 4c 2h",
        pot: 1000,
        stack: 2000,
        bet_sizes: "1.0",
        oop_first_bets: "",
        ip_first_bets: "",
        oop_first_raises: "",
        ip_first_raises: "",
        oop_next_raises: "",
        ip_next_raises: "",
        include_all_in: true,
        algo: "cfr+",
        iterations: "400",
        target_expl: "0.25",
        p0_preset: "Top 15%",
        p1_preset: "Pocket Pairs",
    },
    {
        name: "Flush-Completing River & Blocker Study",
        description: "3-spade river showing how spade blockers (e.g., As) drive bluffing frequencies.",
        board: "Ks Ts 7s 4d 2c",
        pot: 1200,
        stack: 4800,
        bet_sizes: "0.33,0.75,1.25",
        oop_first_bets: "0.33,0.75",
        ip_first_bets: "0.33,0.75,1.25",
        oop_first_raises: "1.0",
        ip_first_raises: "1.0",
        oop_next_raises: "",
        ip_next_raises: "",
        include_all_in: true,
        algo: "dcfr",
        iterations: "600",
        target_expl: "0.5",
        p0_preset: "Top 30%",
        p1_preset: "Broadways",
    },
    {
        name: "Low-SPR Short-Stack Decision (SPR 1.2x)",
        description: "Pot 2,500 with 3,000 behind -- shows how shallow stacks simplify bet trees.",
        board: "Qh Jd 8c 5s 2d",
        pot: 2500,
        stack: 3000,
        bet_sizes: "0.5,1.0",
        oop_first_bets: "",
        ip_first_bets: "",
        oop_first_raises: "",
        ip_first_raises: "",
        oop_next_raises: "",
        ip_next_raises: "",
        include_all_in: true,
        algo: "cfr+",
        iterations: "400",
        target_expl: "0.25",
        p0_preset: "Top 30%",
        p1_preset: "Top 30%",
    },
];

var WORKFLOW_GUIDE = [
    ["1. How a River Subgame Works", "All 5 community cards (flop, turn, and river) are already on the felt. This solver finds a near-optimal (Nash equilibrium) betting strategy for the final street:\n- Player 0 (OOP): Out of Position -- acts first.\n- Player 1 (IP): In Position -- acts second (or closes action after a bet).\nBecause no random cards remain to be dealt, the river solves directly from the board, pot/stacks, and player ranges."],
    ["2. Reading the 13x13 Hand Range Matrix", "Every cell groups hands of the same rank pattern:\n- Diagonal (AA to 22): Pocket pairs (6 suit combinations each).\n- Upper-Right (AKs, QJs, ...): Suited hands (4 combinations each).\n- Lower-Left (AKo, QJo, ...): Offsuit hands (12 combinations each).\n- Empty range = 100% Uniform (all 1,081 unblocked combos).\n- Star marker (*): Custom suit-specific combo weights inside that cell."],
    ["3. Betting Tree & Advanced Bet Sizing", "Bet sizes are fractions of the current pot (0.33 = 33%, 0.5 = 50%, 1.0 = pot-sized).\nRaises are computed as a fraction of the pot AFTER calling, added on top of the call.\nUnder Advanced bet sizing:\n- OOP first bet = lead/donk bet\n- IP first bet (vs chk) = bet after check\n- OOP first raise = check-raise\n- IP first raise = raise vs OOP lead\n- OOP / IP next raise = 3-bet+ re-raises."],
    ["4. Understanding Exploitability & Run Controls", "Exploitability (% of pot) measures how much a perfect opponent who sees your exact strategy could gain above equilibrium:\n- 1.0% - 2.0%: Rough directional picture (very fast).\n- 0.25% - 0.5%: Solid study accuracy (recommended target).\n- Under 0.1%: Near-exact Nash equilibrium.\nLeave Max Iterations blank to stop on Target %, or set both to cap runtime."],
    ["5. Exploring the Solved Strategy", "After solving, switch to 2. Solution Explorer:\n- Cell colors: Blue = Fold, Green = Check/Call, Red = Bet/Raise.\n- Colored fill height: Shows how frequently that hand class reaches the selected node.\n- Click next-action buttons (Check, Bet 500, ...) to step down the tree.\n- Hover any cell to preview suit combos; click to pin it."],
];

var THEORY_PRIMER = [
    ["What Is a River Subgame?", "No-Limit Texas Hold'em has four betting rounds: Preflop (2 hole cards), Flop (3 board cards), Turn (4th card), and River (5th card). A river subgame freezes play at the start of the river with all 5 cards revealed so hand strengths never change."],
    ["Position Advantage: OOP (Player 0) vs. IP (Player 1)", "Player 0 (OOP) acts first without seeing IP's action. Player 1 (IP) acts second and can check back medium hands for a free showdown. Because acting first is a disadvantage, OOP checks many strong hands to protect their checking range."],
    ["GTO, Nash Equilibrium & Mixing", "A Nash Equilibrium (GTO) is a pair of strategies where neither player can gain by changing strategy alone. At equilibrium, bettors polarize value bets and bluffs so callers' bluff-catchers are indifferent between calling and folding -- which is why solvers output mixed frequencies like 'Bet 38% / Check 62%'."],
    ["Bluff-to-Value Ratio & MDF", "When betting size B into pot P:\n- Caller's Pot Odds & Optimal Bluff % = B / (P + 2B).\n  Example: Bet 1,000 into 1,000 -> 33.3% bluffs, 66.7% value.\n- MDF (Minimum Defense Frequency) = P / (P + B).\n  Example: vs a pot-sized bet, MDF = 50%. vs a half-pot bet, MDF = 66.7%."],
    ["Ranges, Weights & Combinatorics (6 / 4 / 12 & 1,081)", "Total Hold'em starting combos = C(52, 2) = 1,326. After dealing 5 board cards, 47 cards remain: C(47, 2) = 1,081 valid river combos. Pocket pairs have up to 6 combos, suited hands 4, and offsuit hands 12. Weight 0.5 means a hand arrives half as often as weight 1.0."],
    ["Blockers (Card Removal)", "Holding a card removes it from your opponent's possible holdings. On Ks Ts 7s 4d 2c (3 spades), holding As5d prevents your opponent from holding the nut flush (As Xs), turning As5d into a prime bluff candidate compared to Ah5c."],
    ["SPR & Worked Pot-Fraction Raise Math", "SPR = Effective Stack / Starting Pot. Low SPR (<2x) plays top pair for stacks; high SPR (>5x) favors nutted hands and check-raises.\nWorked Raise Example (Pot = 1,000, Bet = 500, Raise = 1.0):\n1. Opponent bets 500 -> pot 1,500.\n2. Calling adds 500 -> pot-after-call 2,000.\n3. A 1.0x raise adds +2,000 on top = 2,500 total committed."],
    ["How CFR Works & Comparing Algorithms", "Counterfactual Regret Minimization (CFR) runs self-play iterations across all hand combos simultaneously, tracking regret for unchosen actions and averaging strategies toward Nash Equilibrium.\n- CFR+: Floors negative regrets to 0 + linear weighting (best default).\n- DCFR: Discounts old regrets (fastest on big trees).\n- Linear CFR: Linear weights without flooring.\n- CFR: Equal weights baseline.\n- MCCFR: Low-memory sampling (noisy, needs more iterations)."],
];

var WALKTHROUGH_STEPS = [
    {
        title: "Step 1 of 8 -- Welcome & WebAssembly Engine",
        target: "card-board",
        what: "This browser app runs the exact same C++17 river solver directly inside your browser using WebAssembly (WASM) in a background Web Worker. Zero backend servers, zero database, and instant privacy.",
        theory: "Because all 5 community cards are dealt on the river, hand strengths are fixed -- letting us compute mathematically optimal value-betting, bluffing, and bluff-catching frequencies.",
        tip: "Click 'Load & Solve Demo' below at any time to watch a full river solve finish in under a second!",
    },
    {
        title: "Step 2 of 8 -- 5-Card River Board & Blockers",
        target: "card-board",
        what: "The green felt shows the 5 community cards. Click any card (or Pick Cards...) for the visual 52-card deck picker, click Random Board, or type shorthand like 'Ks Th 7s 4d 2s'.",
        theory: "The 5 board cards eliminate impossible opponent holdings (1,326 combos shrink to 1,081 valid river combos). Watch the range combo counter update immediately.",
        tip: "Toggle '4-Color Deck' in the dark header to make flush textures jump out visually.",
    },
    {
        title: "Step 3 of 8 -- Starting Pot, Effective Stack & SPR",
        target: "card-pot-stack",
        what: "Set the chips already in the pot before river action begins and the remaining effective stack behind. The strip below live-calculates SPR and maximum final pot.",
        theory: "SPR = Effective Stack / Starting Pot. Low SPR (1x-2x) plays one-pair hands for stacks; high SPR (5x+) creates room for check-raises and re-raises.",
        tip: "Try changing Effective Stack from 9500 to 2000 and watch the opening bet preview update.",
    },
    {
        title: "Step 4 of 8 -- Betting Tree & Pot Fractions",
        target: "card-bet-tree",
        what: "Define allowed bet sizes as fractions of the pot (0.5 = 50%, 1.0 = 100%). Use quick presets and toggle 'Include all-in shove option'.",
        theory: "Larger bets give worse pot odds, allowing more bluffs while forcing more folds. Fewer bet sizes solve dramatically faster.",
        tip: "Start with '50 / 100%' or 'Pot Only' for quick exploration before adding a third size.",
    },
    {
        title: "Step 5 of 8 -- Advanced Bet Sizing (6 Overrides)",
        target: "adv-bets-panel",
        what: "Customize sizes separately for OOP first bet, IP first bet (vs check), OOP/IP first raise, and OOP/IP next raise (3-bet+). Blank fields inherit main Bet sizes.",
        theory: "Raises are sized off POT-AFTER-CALL plus the call! Facing 500 into 1,000, calling makes 2,000, so a 1.0 raise adds +2,000 (2,500 total committed).",
        tip: "Load 'Flush-Completing River & Blocker Study' from Scenarios to see all 4 first-bet/raise fields in action.",
    },
    {
        title: "Step 6 of 8 -- 13x13 Player Ranges, Weights & Suits",
        target: "tab-ranges",
        tab: "ranges",
        what: "Paint OOP (acts first) and IP (acts last) ranges using presets, click/drag brush weights, right-click clear, or double-click any cell for suit-specific overrides.",
        theory: "Diagonal = Pocket Pairs (6 combos), Upper-Right = Suited (4), Lower-Left = Offsuit (12). Empty range = 100% Uniform. Star (*) = custom suit weights.",
        tip: "Click any hand cell to preview its visual suit combos and dimmed board blockers on the right.",
    },
    {
        title: "Step 7 of 8 -- Solver Algorithms & Run Controls",
        target: "card-solver",
        what: "Pick a CFR algorithm (CFR+ recommended), set Max Iterations and/or Target Exploitability (% pot), and click Solve Subgame. Progress streams live without freezing the UI.",
        theory: "Exploitability measures distance from Nash equilibrium. Under 0.5% is solid for study; under 0.1% is near-exact.",
        tip: "Leave Max Iterations blank to run until Target Exploitability is met, or set both to cap runtime.",
    },
    {
        title: "Step 8 of 8 -- Solution Explorer & Solver Log",
        target: "tab-solution",
        tab: "solution",
        what: "Explore every decision node with readable breadcrumbs, <- Back, clickable next-action pills, and the visual Combo Strategy Inspector.",
        theory: "Bar colors: Blue = Fold, Green = Check/Call, Red = Bet/Raise. Vertical fill height = Reach %. Notice how exact suits play differently due to blockers!",
        tip: "Hover any cell to preview combos; click a cell to PIN it (yellow border) so you can scroll freely.",
    },
];

// ------------------------------------------------------------------
// Application State
// ------------------------------------------------------------------
var state = {
    worker: null,
    engineReady: false,
    solving: false,
    fourColor: false,
    algo: "cfr+",
    activePlayer: 0,
    ranges: [
        { cells: {}, combos: {} },
        { cells: {}, combos: {} },
    ],
    selectedCell: [null, null],
    dragging: false,
    dragPlayer: 0,
    lastDragKey: "",
    pickerSelected: [],
    overridePlayer: 0,
    overrideLabel: "",
    solution: null,
    solNodeMap: {},
    solCurrentKey: "root",
    solPinned: null,
    solHovered: null,
    wtIndex: 0,
    wtOpen: false,
    wtHighlighted: null,
};

function el(id) {
    return document.getElementById(id);
}

function suitColorClass(suit) {
    if (suit === "h") return "suit-red";
    if (suit === "d") return state.fourColor ? "suit-blue" : "suit-red";
    if (suit === "c") return state.fourColor ? "suit-green" : "suit-black";
    return "suit-black";
}

function suitImgPath(suit) {
    if (suit === "s") return "./assets/suits/spade.png";
    if (suit === "h") return "./assets/suits/heart.png";
    if (suit === "d") return state.fourColor ? "./assets/suits/diamond_4c.png" : "./assets/suits/diamond.png";
    if (suit === "c") return state.fourColor ? "./assets/suits/club_4c.png" : "./assets/suits/club.png";
    return "./assets/suits/spade.png";
}

function makeCardEl(cardCode, opts) {
    opts = opts || {};
    var div = document.createElement("div");
    div.className = "pcard";
    if (opts.mini) div.classList.add("pcard-mini");
    if (opts.selected) div.classList.add("selected");
    if (opts.muted) div.classList.add("muted");

    var rank = cardCode[0].toUpperCase();
    var suit = cardCode[1].toLowerCase();
    var displayRank = rank === "T" ? "10" : rank;
    var colorCls = suitColorClass(suit);
    var imgSrc = suitImgPath(suit);

    var top = document.createElement("div");
    top.className = "pcard-top";
    var rSpan = document.createElement("span");
    rSpan.className = "pcard-rank " + colorCls;
    rSpan.textContent = displayRank;
    top.appendChild(rSpan);

    var pipSm = document.createElement("img");
    pipSm.className = "pcard-pip-sm";
    pipSm.src = imgSrc;
    pipSm.alt = suit;
    top.appendChild(pipSm);

    var pipLg = document.createElement("img");
    pipLg.className = "pcard-pip-lg";
    pipLg.src = imgSrc;
    pipLg.alt = suit;

    div.appendChild(top);
    div.appendChild(pipLg);
    return div;
}

function makeEmptySlotEl(label, mini) {
    var div = document.createElement("div");
    div.className = "pcard slot-empty" + (mini ? " pcard-mini" : "");
    div.textContent = label;
    return div;
}

function normalizeCard(card) {
    if (!card || card.length !== 2) throw new Error("Invalid card: " + card);
    var r = card[0].toUpperCase();
    var s = card[1].toLowerCase();
    if (RANKS.indexOf(r) < 0 || SUITS.indexOf(s) < 0) throw new Error("Invalid card: " + card);
    return r + s;
}

function parseBoard(text) {
    var cleaned = String(text || "").replace(/,/g, " ").trim();
    if (!cleaned) throw new Error("Board is required");
    var parts = cleaned.split(/\s+/);
    if (parts.length === 1 && parts[0].length % 2 === 0) {
        var raw = parts[0];
        parts = [];
        for (var i = 0; i < raw.length; i += 2) parts.push(raw.slice(i, i + 2));
    }
    if (parts.length !== 5) throw new Error("Board must contain 5 cards");
    var cards = [];
    var seen = {};
    for (var k = 0; k < parts.length; k++) {
        var c = normalizeCard(parts[k]);
        if (seen[c]) throw new Error("Board has duplicate card: " + c);
        seen[c] = true;
        cards.push(c);
    }
    return cards;
}

function safeBoard() {
    try {
        return parseBoard(el("board-input").value);
    } catch (_e) {
        return [];
    }
}

function parseBetSizes(text) {
    var cleaned = String(text || "").replace(/\s+/g, "");
    if (!cleaned) return [];
    var out = [];
    var parts = cleaned.split(",");
    for (var i = 0; i < parts.length; i++) {
        if (!parts[i]) continue;
        var v = parseFloat(parts[i]);
        if (isNaN(v) || v <= 0) throw new Error("Bet sizes must be > 0");
        out.push(v);
    }
    return out;
}

function canonicalHand(c1, c2) {
    return HAND_INDEX[c1] <= HAND_INDEX[c2] ? c1 + c2 : c2 + c1;
}

function handClass(hand) {
    var r1 = hand[0].toUpperCase();
    var s1 = hand[1].toLowerCase();
    var r2 = hand[2].toUpperCase();
    var s2 = hand[3].toLowerCase();
    if (r1 === r2) return r1 + r2;
    var high = RANK_INDEX[r1] <= RANK_INDEX[r2] ? r1 : r2;
    var low = RANK_INDEX[r1] <= RANK_INDEX[r2] ? r2 : r1;
    return high + low + (s1 === s2 ? "s" : "o");
}

function cellLabel(row, col) {
    if (row === col) return RANK_GRID[row] + RANK_GRID[row];
    if (row < col) return RANK_GRID[row] + RANK_GRID[col] + "s";
    return RANK_GRID[col] + RANK_GRID[row] + "o";
}

function combosForClass(label) {
    var out = [];
    if (label.length === 2) {
        var r = label[0];
        for (var i = 0; i < SUITS.length; i++) {
            for (var j = i + 1; j < SUITS.length; j++) {
                out.push(canonicalHand(r + SUITS[i], r + SUITS[j]));
            }
        }
        return out;
    }
    var r1 = label[0];
    var r2 = label[1];
    if (label[2] === "s") {
        for (var k = 0; k < SUITS.length; k++) {
            out.push(canonicalHand(r1 + SUITS[k], r2 + SUITS[k]));
        }
    } else {
        for (var a = 0; a < SUITS.length; a++) {
            for (var b = 0; b < SUITS.length; b++) {
                if (a === b) continue;
                out.push(canonicalHand(r1 + SUITS[a], r2 + SUITS[b]));
            }
        }
    }
    return out;
}

function describeHandClass(label) {
    if (label.length === 2) return label + " -- Pocket Pair (up to 6 combos)";
    if (label[2] === "s") return label + " -- Suited (up to 4 combos)";
    return label + " -- Offsuit (up to 12 combos)";
}

function hasAnyRangeWeight(model) {
    return Object.keys(model.cells).length > 0 || Object.keys(model.combos).length > 0;
}

function cellEffectiveWeight(model, label) {
    if (Object.prototype.hasOwnProperty.call(model.cells, label)) {
        return Number(model.cells[label]);
    }
    var combos = combosForClass(label);
    var sum = 0;
    var count = 0;
    for (var i = 0; i < combos.length; i++) {
        if (Object.prototype.hasOwnProperty.call(model.combos, combos[i])) {
            sum += Number(model.combos[combos[i]]);
            count++;
        }
    }
    return count > 0 ? sum / count : 0;
}

function hasOverrideForCell(model, label) {
    var combos = combosForClass(label);
    for (var i = 0; i < combos.length; i++) {
        if (Object.prototype.hasOwnProperty.call(model.combos, combos[i])) return true;
    }
    return false;
}

function clearOverridesForCell(model, label) {
    var combos = combosForClass(label);
    for (var i = 0; i < combos.length; i++) {
        delete model.combos[combos[i]];
    }
}

function blendHex(base, accent, t) {
    var br = parseInt(base.slice(1, 3), 16);
    var bg = parseInt(base.slice(3, 5), 16);
    var bb = parseInt(base.slice(5, 7), 16);
    var ar = parseInt(accent.slice(1, 3), 16);
    var ag = parseInt(accent.slice(3, 5), 16);
    var ab = parseInt(accent.slice(5, 7), 16);
    var rr = Math.round(br + (ar - br) * t);
    var rg = Math.round(bg + (ag - bg) * t);
    var rb = Math.round(bb + (ab - bb) * t);
    return "rgb(" + rr + "," + rg + "," + rb + ")";
}

function formatActionLabel(tok, toCall) {
    if (tok === "f") return "Fold";
    if (tok === "c") return toCall === 0 ? "Check" : "Call " + toCall.toLocaleString("en-US");
    if (tok[0] === "b") return "Bet " + parseInt(tok.slice(1), 10).toLocaleString("en-US");
    if (tok[0] === "r") return "Raise +" + parseInt(tok.slice(1), 10).toLocaleString("en-US");
    return tok;
}

function describeNodeBreadcrumbs(node) {
    var key = node.key;
    var actorShort = node.player === 0 ? "OOP" : "IP";
    var actorLabel = node.player === 0 ? "Player 0 (OOP -- Acts First)" : "Player 1 (IP -- Acts Last)";
    if (key === "root") {
        return {
            actorShort: actorShort,
            actorLabel: actorLabel,
            display: "[Start] OOP to act  (Pot: " + node.pot.toLocaleString("en-US") + ")",
        };
    }
    var parts = key.split("/");
    var contrib = [0, 0];
    var p = 0;
    var crumbs = [];
    for (var i = 0; i < parts.length; i++) {
        var tok = parts[i];
        var nm = p === 0 ? "OOP" : "IP";
        var tc = Math.max(contrib[0], contrib[1]) - contrib[p];
        if (tok === "c") {
            if (tc === 0) crumbs.push(nm + " Check");
            else {
                contrib[p] += tc;
                crumbs.push(nm + " Call " + tc.toLocaleString("en-US"));
            }
        } else if (tok === "f") {
            crumbs.push(nm + " Fold");
        } else if (tok[0] === "b") {
            var ba = parseInt(tok.slice(1), 10);
            contrib[p] += ba;
            crumbs.push(nm + " Bet " + ba.toLocaleString("en-US"));
        } else if (tok[0] === "r") {
            var ra = parseInt(tok.slice(1), 10);
            contrib[p] += tc + ra;
            crumbs.push(nm + " Raise +" + ra.toLocaleString("en-US"));
        }
        p = 1 - p;
    }
    var tail = node.to_call > 0
        ? actorShort + " faces " + node.to_call.toLocaleString("en-US")
        : actorShort + " to act";
    return {
        actorShort: actorShort,
        actorLabel: actorLabel,
        display: crumbs.join(" -> ") + "  |  " + tail + " (Pot: " + node.pot.toLocaleString("en-US") + ")",
    };
}

function setStatus(msg) {
    el("status-bar").textContent = msg;
}

function appendLog(line) {
    var box = el("solver-log");
    box.textContent += line + "\n";
    box.scrollTop = box.scrollHeight;
}

// ------------------------------------------------------------------
// Board, Pot & Bet Tree UI
// ------------------------------------------------------------------
function refreshBoardUI() {
    var felt = el("board-felt");
    felt.innerHTML = "";
    var cards = safeBoard();
    var status = el("board-status");
    if (cards.length === 5) {
        for (var i = 0; i < 5; i++) {
            var ce = makeCardEl(cards[i]);
            ce.addEventListener("click", openCardPicker);
            felt.appendChild(ce);
        }
        status.textContent = "Valid river board (" + cards.join(" ") + ")";
        status.classList.remove("invalid");
    } else {
        for (var j = 0; j < 5; j++) {
            var slot = makeEmptySlotEl(String(j + 1));
            slot.addEventListener("click", openCardPicker);
            felt.appendChild(slot);
        }
        status.textContent = "Need exactly 5 unique cards (e.g., Ks Th 7s 4d 2s)";
        status.classList.add("invalid");
    }
    refreshSolBoardMini();
    refreshRangeSummary();
    refreshRangeMatrix();
    refreshRangeComboPreview();
}

function refreshPotAndBetPreviews() {
    var pot = parseInt(el("pot-input").value, 10);
    var stack = parseInt(el("stack-input").value, 10);
    var potCtx = el("pot-context");
    if (!(pot > 0 && stack > 0)) {
        potCtx.textContent = "Enter positive integer pot & stack sizes.";
        el("bet-preview").textContent = "Enter positive pot and stack values.";
        return;
    }
    var spr = stack / pot;
    potCtx.textContent = "SPR: " + spr.toFixed(1) + "x  \u2022  Max Pot: " + (pot + 2 * stack).toLocaleString("en-US") + " chips";
    try {
        var sizes = parseBetSizes(el("bet-sizes-input").value);
        var includeAllIn = el("allin-toggle").checked;
        var seen = {};
        var items = [];
        for (var i = 0; i < sizes.length; i++) {
            var amt = Math.min(Math.round(pot * sizes[i]), stack);
            if (amt > 0 && !seen[amt]) {
                seen[amt] = true;
                var pct = Math.round((amt / pot) * 100);
                items.push(amt.toLocaleString("en-US") + " (" + pct + "%)");
            }
        }
        if (includeAllIn && !seen[stack]) {
            items.push("All-in " + stack.toLocaleString("en-US"));
        }
        el("bet-preview").textContent = "Opening bets: " + (items.length ? items.join(", ") : "Check only") + "  |  SPR: " + spr.toFixed(1) + "x";
    } catch (_e) {
        el("bet-preview").textContent = "Enter valid positive numbers (e.g., 0.5, 1.0).";
    }
}

function buildAlgoPills() {
    var grid = el("algo-grid");
    grid.innerHTML = "";
    for (var i = 0; i < ALGORITHMS.length; i++) {
        (function (alg) {
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "algo-pill" + (state.algo === alg.value ? " active" : "");
            btn.textContent = alg.label;
            btn.addEventListener("click", function () {
                setAlgo(alg.value);
            });
            grid.appendChild(btn);
        })(ALGORITHMS[i]);
    }
    refreshAlgoDesc();
}

function setAlgo(val) {
    state.algo = val;
    var pills = el("algo-grid").querySelectorAll(".algo-pill");
    for (var i = 0; i < ALGORITHMS.length; i++) {
        pills[i].classList.toggle("active", ALGORITHMS[i].value === val);
    }
    refreshAlgoDesc();
}

function refreshAlgoDesc() {
    for (var i = 0; i < ALGORITHMS.length; i++) {
        if (ALGORITHMS[i].value === state.algo) {
            el("algo-desc-title").textContent = ALGORITHMS[i].label;
            el("algo-desc-badge").textContent = ALGORITHMS[i].badge;
            el("algo-desc-body").textContent = ALGORITHMS[i].text;
            return;
        }
    }
}

// ------------------------------------------------------------------
// Card Picker Modal
// ------------------------------------------------------------------
function openCardPicker() {
    state.pickerSelected = safeBoard().slice();
    renderPickerModal();
    el("modal-picker").classList.add("open");
}

function renderPickerModal() {
    el("picker-count").textContent = "Selected " + state.pickerSelected.length + " / 5 cards. Click cards below to toggle.";
    var felt = el("picker-felt");
    felt.innerHTML = "";
    for (var i = 0; i < 5; i++) {
        if (i < state.pickerSelected.length) {
            felt.appendChild(makeCardEl(state.pickerSelected[i]));
        } else {
            felt.appendChild(makeEmptySlotEl(String(i + 1)));
        }
    }

    var deck = el("picker-deck");
    deck.innerHTML = "";
    var selSet = {};
    for (var s = 0; s < state.pickerSelected.length; s++) selSet[state.pickerSelected[s]] = true;

    for (var si = 0; si < SUITS.length; si++) {
        var suit = SUITS[si];
        var row = document.createElement("div");
        row.className = "deck-row";
        var hdr = document.createElement("div");
        hdr.className = "deck-suit-hdr " + suitColorClass(suit);
        var icon = document.createElement("img");
        icon.src = suitImgPath(suit);
        icon.alt = suit;
        hdr.appendChild(icon);
        var lbl = document.createElement("span");
        lbl.textContent = SUIT_LABELS[suit];
        hdr.appendChild(lbl);
        row.appendChild(hdr);

        for (var ci = 0; ci < RANK_GRID.length; ci++) {
            (function (code) {
                var cardEl = makeCardEl(code, { selected: Boolean(selSet[code]) });
                cardEl.addEventListener("click", function () {
                    var idx = state.pickerSelected.indexOf(code);
                    if (idx >= 0) {
                        state.pickerSelected.splice(idx, 1);
                    } else if (state.pickerSelected.length < 5) {
                        state.pickerSelected.push(code);
                    }
                    renderPickerModal();
                });
                row.appendChild(cardEl);
            })(RANK_GRID[ci] + suit);
        }
        deck.appendChild(row);
    }
}

function randomBoardCards() {
    var copy = HAND_ORDER.slice();
    for (var i = copy.length - 1; i > 0; i--) {
        var k = Math.floor(Math.random() * (i + 1));
        var tmp = copy[i];
        copy[i] = copy[k];
        copy[k] = tmp;
    }
    return copy.slice(0, 5);
}

// ------------------------------------------------------------------
// Range Matrix & Suit Combo Overrides
// ------------------------------------------------------------------
function buildRangePresetButtons() {
    var strip = el("range-preset-strip");
    strip.innerHTML = "";
    var lbl = document.createElement("strong");
    lbl.style.fontSize = "11.5px";
    lbl.style.color = "var(--muted)";
    lbl.textContent = "Presets:";
    strip.appendChild(lbl);

    function addBtn(text, onClick) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "btn btn-sm";
        b.textContent = text;
        b.addEventListener("click", onClick);
        strip.appendChild(b);
    }

    addBtn("All Hands (Uniform)", function () {
        resetPlayerRange(state.activePlayer);
    });
    var names = ["Top 15%", "Top 30%", "Top 50%", "Pocket Pairs", "Broadways"];
    for (var i = 0; i < names.length; i++) {
        (function (pn) {
            addBtn(pn, function () {
                applyRangePreset(state.activePlayer, pn);
            });
        })(names[i]);
    }
    addBtn("Clear", function () {
        resetPlayerRange(state.activePlayer);
    });
}

function applyRangePreset(player, presetName) {
    var list = RANGE_PRESETS[presetName] || [];
    state.ranges[player] = { cells: {}, combos: {} };
    for (var i = 0; i < list.length; i++) {
        state.ranges[player].cells[list[i]] = 1.0;
    }
    if (player === state.activePlayer) {
        refreshRangeSummary();
        refreshRangeMatrix();
        refreshRangeSelectionDetail();
    }
}

function resetPlayerRange(player) {
    state.ranges[player] = { cells: {}, combos: {} };
    state.selectedCell[player] = null;
    if (player === state.activePlayer) {
        refreshRangeSummary();
        refreshRangeMatrix();
        refreshRangeSelectionDetail();
    }
}

function refreshRangeSummary() {
    var board = safeBoard();
    var bSet = {};
    for (var i = 0; i < board.length; i++) bSet[board[i]] = true;
    var model = state.ranges[state.activePlayer];
    var uniform = !hasAnyRangeWeight(model);
    var totalUnblocked = 0;
    var active = 0;
    for (var k = 0; k < ALL_COMBOS.length; k++) {
        var combo = ALL_COMBOS[k];
        var c1 = combo.slice(0, 2);
        var c2 = combo.slice(2, 4);
        if (bSet[c1] || bSet[c2]) continue;
        totalUnblocked++;
        if (uniform) {
            active++;
        } else {
            var w = Object.prototype.hasOwnProperty.call(model.combos, combo)
                ? Number(model.combos[combo])
                : Number(model.cells[handClass(combo)] || 0);
            if (w > 0) active++;
        }
    }
    var pct = totalUnblocked > 0 ? (active / totalUnblocked) * 100 : 0;
    el("range-summary-text").textContent = uniform
        ? "Full Range: 100% Uniform (all " + totalUnblocked.toLocaleString("en-US") + " unblocked combos)"
        : "Custom Range: " + pct.toFixed(1) + "% of hands (" + active.toLocaleString("en-US") + " / " + totalUnblocked.toLocaleString("en-US") + " unblocked combos)";
}

function getBrushWeight() {
    var v = parseFloat(el("range-brush-input").value);
    return !isNaN(v) && v > 0 ? v : 1.0;
}

function maxRangeWeight(model) {
    var m = 0;
    var ck = Object.keys(model.cells);
    for (var i = 0; i < ck.length; i++) m = Math.max(m, Number(model.cells[ck[i]]));
    var ok = Object.keys(model.combos);
    for (var j = 0; j < ok.length; j++) m = Math.max(m, Number(model.combos[ok[j]]));
    return m > 0 ? m : 1.0;
}

function refreshRangeMatrix() {
    var grid = el("range-matrix");
    grid.innerHTML = "";
    var corner = document.createElement("div");
    corner.className = "m-hdr";
    grid.appendChild(corner);
    for (var h = 0; h < 13; h++) {
        var hdr = document.createElement("div");
        hdr.className = "m-hdr";
        hdr.textContent = RANK_GRID[h];
        grid.appendChild(hdr);
    }

    var p = state.activePlayer;
    var model = state.ranges[p];
    var maxW = maxRangeWeight(model);
    var sel = state.selectedCell[p];
    var board = safeBoard();
    var bSet = {};
    for (var b = 0; b < board.length; b++) bSet[board[b]] = true;

    for (var r = 0; r < 13; r++) {
        var rhdr = document.createElement("div");
        rhdr.className = "m-hdr";
        rhdr.textContent = RANK_GRID[r];
        grid.appendChild(rhdr);

        for (var c = 0; c < 13; c++) {
            (function (row, col) {
                var lbl = cellLabel(row, col);
                var combos = combosForClass(lbl);
                var allBlocked = board.length > 0 && combos.every(function (cb) {
                    return bSet[cb.slice(0, 2)] || bSet[cb.slice(2, 4)];
                });
                var w = cellEffectiveWeight(model, lbl);
                var base = row === col ? "#e2e8f0" : (row < col ? "#f1f5f9" : "#f8fafc");

                var cell = document.createElement("div");
                cell.className = "m-cell";
                if (allBlocked) {
                    cell.classList.add("blocked");
                } else if (w > 0) {
                    var t = Math.min(w / maxW, 1.0);
                    t = 0.28 + 0.62 * Math.pow(t, 0.65);
                    cell.style.background = blendHex(base, "#10b981", t);
                    cell.style.color = t > 0.72 ? "#ffffff" : "#0f172a";
                    cell.style.borderColor = "#047857";
                } else {
                    cell.style.background = base;
                    cell.style.color = "#334155";
                }
                if (sel && sel[0] === row && sel[1] === col) {
                    cell.classList.add("selected");
                }
                cell.textContent = hasOverrideForCell(model, lbl) ? lbl + "*" : lbl;

                cell.addEventListener("mousedown", function (ev) {
                    if (ev.button === 2) return;
                    ev.preventDefault();
                    state.dragging = true;
                    state.dragPlayer = p;
                    state.lastDragKey = row + "," + col;
                    paintRangeCell(p, row, col, false);
                });
                cell.addEventListener("mouseenter", function () {
                    if (!state.dragging || state.dragPlayer !== p) return;
                    var key = row + "," + col;
                    if (state.lastDragKey === key) return;
                    state.lastDragKey = key;
                    paintRangeCell(p, row, col, true);
                });
                cell.addEventListener("dblclick", function () {
                    openComboOverridesModal(p, row, col);
                });
                cell.addEventListener("contextmenu", function (ev) {
                    ev.preventDefault();
                    delete model.cells[lbl];
                    clearOverridesForCell(model, lbl);
                    state.selectedCell[p] = [row, col];
                    refreshRangeSummary();
                    refreshRangeMatrix();
                    refreshRangeSelectionDetail();
                });

                grid.appendChild(cell);
            })(r, c);
        }
    }
}

function paintRangeCell(p, row, col, isDrag) {
    state.selectedCell[p] = [row, col];
    var lbl = cellLabel(row, col);
    var model = state.ranges[p];
    var bw = getBrushWeight();
    var eff = cellEffectiveWeight(model, lbl);
    if (!isDrag && eff > 0) {
        delete model.cells[lbl];
        clearOverridesForCell(model, lbl);
        el("range-weight-input").value = "";
    } else {
        model.cells[lbl] = bw;
        el("range-weight-input").value = String(bw);
    }
    refreshRangeSummary();
    refreshRangeMatrix();
    refreshRangeSelectionDetail();
}

function refreshRangeSelectionDetail() {
    var p = state.activePlayer;
    var sel = state.selectedCell[p];
    var model = state.ranges[p];
    if (!sel) {
        el("range-sel-label").textContent = "Select any cell to inspect";
        el("range-weight-input").value = "";
        el("range-overrides-count").textContent = "Overrides: 0 combos";
        refreshRangeComboPreview();
        return;
    }
    var lbl = cellLabel(sel[0], sel[1]);
    el("range-sel-label").textContent = describeHandClass(lbl);
    el("range-weight-input").value = Object.prototype.hasOwnProperty.call(model.cells, lbl)
        ? String(model.cells[lbl])
        : "";
    var combos = combosForClass(lbl);
    var ov = 0;
    for (var i = 0; i < combos.length; i++) {
        if (Object.prototype.hasOwnProperty.call(model.combos, combos[i])) ov++;
    }
    el("range-overrides-count").textContent = "Overrides: " + ov + " combos";
    refreshRangeComboPreview();
}

function refreshRangeComboPreview() {
    var container = el("range-combo-preview");
    container.innerHTML = "";
    var p = state.activePlayer;
    var sel = state.selectedCell[p];
    if (!sel) {
        var hint = document.createElement("span");
        hint.style.fontSize = "12px";
        hint.style.color = "var(--muted)";
        hint.textContent = "Select a hand class in the 13x13 grid to view its visual suit combinations and board blockers.";
        container.appendChild(hint);
        return;
    }
    var lbl = cellLabel(sel[0], sel[1]);
    var model = state.ranges[p];
    var board = safeBoard();
    var bSet = {};
    for (var i = 0; i < board.length; i++) bSet[board[i]] = true;

    var grid = document.createElement("div");
    grid.className = "combo-grid-2";
    var combos = combosForClass(lbl);
    for (var k = 0; k < combos.length; k++) {
        var combo = combos[k];
        var c1 = combo.slice(0, 2);
        var c2 = combo.slice(2, 4);
        var blocked = Boolean(bSet[c1] || bSet[c2]);
        var item = document.createElement("div");
        item.className = "combo-item";

        var pair = document.createElement("div");
        pair.className = "combo-cards";
        pair.appendChild(makeCardEl(c1, { mini: true, muted: blocked }));
        pair.appendChild(makeCardEl(c2, { mini: true, muted: blocked }));
        item.appendChild(pair);

        var valSpan = document.createElement("strong");
        valSpan.style.fontSize = "11.5px";
        if (blocked) {
            valSpan.textContent = "Blocked";
            valSpan.style.color = "var(--muted)";
        } else if (Object.prototype.hasOwnProperty.call(model.combos, combo)) {
            valSpan.textContent = model.combos[combo] + "*";
            valSpan.style.color = "var(--accent-dark)";
        } else if (Object.prototype.hasOwnProperty.call(model.cells, lbl)) {
            valSpan.textContent = String(model.cells[lbl]);
            valSpan.style.color = "var(--ink)";
        } else {
            valSpan.textContent = "0";
            valSpan.style.color = "var(--muted)";
        }
        item.appendChild(valSpan);
        grid.appendChild(item);
    }
    container.appendChild(grid);
}

function openComboOverridesModal(p, row, col) {
    state.selectedCell[p] = [row, col];
    state.overridePlayer = p;
    state.overrideLabel = cellLabel(row, col);
    el("combos-modal-title").textContent = "Player " + p + " \u2022 " + describeHandClass(state.overrideLabel);
    var grid = el("combos-override-grid");
    grid.innerHTML = "";
    var model = state.ranges[p];
    var board = safeBoard();
    var bSet = {};
    for (var i = 0; i < board.length; i++) bSet[board[i]] = true;

    var combos = combosForClass(state.overrideLabel);
    for (var k = 0; k < combos.length; k++) {
        var combo = combos[k];
        var c1 = combo.slice(0, 2);
        var c2 = combo.slice(2, 4);
        var blocked = Boolean(bSet[c1] || bSet[c2]);
        var item = document.createElement("div");
        item.className = "combo-item";

        var pair = document.createElement("div");
        pair.className = "combo-cards";
        pair.appendChild(makeCardEl(c1, { mini: true, muted: blocked }));
        pair.appendChild(makeCardEl(c2, { mini: true, muted: blocked }));
        item.appendChild(pair);

        if (blocked) {
            var sp = document.createElement("span");
            sp.textContent = "Blocked";
            sp.style.fontSize = "11.5px";
            sp.style.color = "var(--muted)";
            item.appendChild(sp);
        } else {
            var inp = document.createElement("input");
            inp.type = "number";
            inp.step = "0.05";
            inp.min = "0";
            inp.placeholder = "inherit";
            inp.style.width = "76px";
            inp.dataset.combo = combo;
            if (Object.prototype.hasOwnProperty.call(model.combos, combo)) {
                inp.value = String(model.combos[combo]);
            }
            item.appendChild(inp);
        }
        grid.appendChild(item);
    }
    el("modal-combos").classList.add("open");
}

// ------------------------------------------------------------------
// Serialization (100% compatible with Desktop JSON Schema)
// ------------------------------------------------------------------
function buildWeightedHands(board, model) {
    var bSet = {};
    for (var i = 0; i < board.length; i++) bSet[board[i]] = true;
    var uniform = !hasAnyRangeWeight(model);
    var hands = [];
    var weights = [];
    for (var k = 0; k < ALL_COMBOS.length; k++) {
        var combo = ALL_COMBOS[k];
        if (bSet[combo.slice(0, 2)] || bSet[combo.slice(2, 4)]) continue;
        var w = uniform
            ? 1.0
            : (Object.prototype.hasOwnProperty.call(model.combos, combo)
                ? Number(model.combos[combo])
                : Number(model.cells[handClass(combo)] || 0));
        if (w <= 0) continue;
        hands.push(combo);
        weights.push(w);
    }
    if (hands.length === 0) throw new Error("Range has no valid hands after removing board blockers");
    return { hands: hands, weights: weights };
}

function collectConfigPayload() {
    var board = parseBoard(el("board-input").value);
    var pot = parseInt(el("pot-input").value, 10);
    var stack = parseInt(el("stack-input").value, 10);
    if (!(pot > 0)) throw new Error("Pot must be > 0");
    if (!(stack > 0)) throw new Error("Stack must be > 0");
    var betSizes = parseBetSizes(el("bet-sizes-input").value);
    if (betSizes.length === 0) throw new Error("Bet sizes are required");

    var p0 = buildWeightedHands(board, state.ranges[0]);
    var p1 = buildWeightedHands(board, state.ranges[1]);

    return {
        board: board,
        pot: pot,
        stack: stack,
        bet_sizes: betSizes,
        oop_first_bets: parseBetSizes(el("oop-first-bets").value),
        ip_first_bets: parseBetSizes(el("ip-first-bets").value),
        oop_first_raises: parseBetSizes(el("oop-first-raises").value),
        ip_first_raises: parseBetSizes(el("ip-first-raises").value),
        oop_next_raises: parseBetSizes(el("oop-next-raises").value),
        ip_next_raises: parseBetSizes(el("ip-next-raises").value),
        include_all_in: el("allin-toggle").checked,
        max_raises: 1000,
        algorithm: state.algo,
        p0_range: { cells: state.ranges[0].cells, combos: state.ranges[0].combos },
        p1_range: { cells: state.ranges[1].cells, combos: state.ranges[1].combos },
        players: [p0, p1],
    };
}

function applyLoadedConfig(data) {
    if (Array.isArray(data.board)) el("board-input").value = data.board.join(" ");
    if (data.pot !== undefined) el("pot-input").value = String(data.pot);
    if (data.stack !== undefined) el("stack-input").value = String(data.stack);
    if (Array.isArray(data.bet_sizes)) el("bet-sizes-input").value = data.bet_sizes.join(",");
    el("oop-first-bets").value = Array.isArray(data.oop_first_bets) ? data.oop_first_bets.join(",") : "";
    el("ip-first-bets").value = Array.isArray(data.ip_first_bets) ? data.ip_first_bets.join(",") : "";
    el("oop-first-raises").value = Array.isArray(data.oop_first_raises) ? data.oop_first_raises.join(",") : "";
    el("ip-first-raises").value = Array.isArray(data.ip_first_raises) ? data.ip_first_raises.join(",") : "";
    el("oop-next-raises").value = Array.isArray(data.oop_next_raises) ? data.oop_next_raises.join(",") : "";
    el("ip-next-raises").value = Array.isArray(data.ip_next_raises) ? data.ip_next_raises.join(",") : "";
    if (data.include_all_in !== undefined) el("allin-toggle").checked = Boolean(data.include_all_in);
    if (typeof data.algorithm === "string") setAlgo(data.algorithm);
    state.ranges[0] = {
        cells: (data.p0_range && data.p0_range.cells) ? Object.assign({}, data.p0_range.cells) : {},
        combos: (data.p0_range && data.p0_range.combos) ? Object.assign({}, data.p0_range.combos) : {},
    };
    state.ranges[1] = {
        cells: (data.p1_range && data.p1_range.cells) ? Object.assign({}, data.p1_range.cells) : {},
        combos: (data.p1_range && data.p1_range.combos) ? Object.assign({}, data.p1_range.combos) : {},
    };
    state.selectedCell = [null, null];
    refreshBoardUI();
    refreshPotAndBetPreviews();
    refreshRangeSelectionDetail();
}

// ------------------------------------------------------------------
// Solution Explorer
// ------------------------------------------------------------------
function refreshSolBoardMini() {
    var box = el("sol-board-mini");
    box.innerHTML = "";
    var cards = state.solution && state.solution.board ? state.solution.board : safeBoard();
    if (cards.length === 5) {
        for (var i = 0; i < 5; i++) box.appendChild(makeCardEl(cards[i], { mini: true }));
    } else {
        for (var j = 0; j < 5; j++) box.appendChild(makeEmptySlotEl("?", true));
    }
}

function buildEmptySolMatrix() {
    var grid = el("sol-matrix");
    grid.innerHTML = "";
    var corner = document.createElement("div");
    corner.className = "m-hdr";
    grid.appendChild(corner);
    for (var h = 0; h < 13; h++) {
        var hdr = document.createElement("div");
        hdr.className = "m-hdr";
        hdr.textContent = RANK_GRID[h];
        grid.appendChild(hdr);
    }
    for (var r = 0; r < 13; r++) {
        var rhdr = document.createElement("div");
        rhdr.className = "m-hdr";
        rhdr.textContent = RANK_GRID[r];
        grid.appendChild(rhdr);
        for (var c = 0; c < 13; c++) {
            var cell = document.createElement("div");
            cell.className = "m-cell sol-cell no-sol";
            var sp = document.createElement("span");
            sp.className = "sol-label";
            sp.textContent = cellLabel(r, c);
            cell.appendChild(sp);
            grid.appendChild(cell);
        }
    }
}

function applySolution(exported, summaryText) {
    state.solution = exported;
    state.solNodeMap = {};
    state.solPinned = null;
    state.solHovered = null;

    // Precompute hand class -> indices per player
    state.solution.classMap = [{}, {}];
    for (var p = 0; p < 2; p++) {
        var hands = exported.players[p].hands;
        for (var i = 0; i < hands.length; i++) {
            var cls = handClass(hands[i]);
            if (!state.solution.classMap[p][cls]) state.solution.classMap[p][cls] = [];
            state.solution.classMap[p][cls].push(i);
        }
    }

    var sel = el("sol-node-select");
    sel.innerHTML = "";
    for (var n = 0; n < exported.nodes.length; n++) {
        var node = exported.nodes[n];
        state.solNodeMap[node.key] = node;
        var desc = describeNodeBreadcrumbs(node);
        var opt = document.createElement("option");
        opt.value = node.key;
        opt.textContent = desc.display;
        sel.appendChild(opt);
    }

    el("sol-metrics").textContent = summaryText;
    refreshSolBoardMini();
    if (exported.nodes.length > 0) {
        selectSolutionNode(exported.nodes[0].key);
    }
    switchTab("solution");
}

function selectSolutionNode(key) {
    if (!state.solution || !state.solNodeMap[key]) return;
    state.solCurrentKey = key;
    state.solPinned = null;
    el("sol-node-select").value = key;
    renderSolutionNode();
}

function renderSolutionNode() {
    var sol = state.solution;
    if (!sol) return;
    var node = state.solNodeMap[state.solCurrentKey];
    if (!node) return;
    var p = node.player;
    var desc = describeNodeBreadcrumbs(node);
    el("sol-actor-badge").textContent = desc.actorLabel;
    el("btn-sol-back").disabled = node.key === "root";

    if (node.to_call > 0) {
        var potOdds = (node.to_call / (node.pot + node.to_call)) * 100;
        el("sol-situation").textContent = "Pot: " + node.pot.toLocaleString("en-US") + "  \u2022  To Call: " + node.to_call.toLocaleString("en-US") + "  \u2022  Pot Odds: " + potOdds.toFixed(1) + "%";
    } else {
        el("sol-situation").textContent = "Pot: " + node.pot.toLocaleString("en-US") + "  \u2022  Checked to " + desc.actorShort;
    }

    // Next-action pills
    var pills = el("sol-nav-pills");
    pills.innerHTML = "";
    for (var ci = 0; ci < node.children.length; ci++) {
        var ch = node.children[ci];
        if (ch.terminal || !state.solNodeMap[ch.next_key]) continue;
        (function (child) {
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "nav-pill " + (child.token === "f" ? "nav-pill-f" : (child.token === "c" ? "nav-pill-c" : "nav-pill-b"));
            btn.textContent = formatActionLabel(child.token, node.to_call) + " \u2192";
            btn.addEventListener("click", function () {
                selectSolutionNode(child.next_key);
            });
            pills.appendChild(btn);
        })(ch);
    }

    var profEntry = sol.players[p].profile[node.key];
    var actions = profEntry ? profEntry.actions : node.actions;
    var stratMatrix = profEntry ? profEntry.strategy : [];
    var reachVec = node.reach;
    var baseWeights = sol.players[p].weights;
    var maxBaseW = 0;
    for (var bw = 0; bw < baseWeights.length; bw++) maxBaseW = Math.max(maxBaseW, baseWeights[bw]);

    // Aggregate mix
    var totR = 0;
    var aggF = 0;
    var aggC = 0;
    var aggR = 0;
    var handCats = [];
    for (var h = 0; h < stratMatrix.length; h++) {
        var row = stratMatrix[h];
        var cf = 0;
        var cc = 0;
        var cr = 0;
        for (var a = 0; a < actions.length; a++) {
            var tok = actions[a];
            if (tok === "f") cf += row[a];
            else if (tok === "c") cc += row[a];
            else cr += row[a];
        }
        handCats.push([cf, cc, cr]);
        var hr = reachVec[h] || 0;
        totR += hr;
        aggF += hr * cf;
        aggC += hr * cc;
        aggR += hr * cr;
    }

    el("sol-mix-summary").textContent = totR > 0
        ? "Overall Range Mix: Fold " + ((aggF / totR) * 100).toFixed(1) + "%  \u2022  Check/Call " + ((aggC / totR) * 100).toFixed(1) + "%  \u2022  Bet/Raise " + ((aggR / totR) * 100).toFixed(1) + "%"
        : "Overall Range Mix: No reaching combos at this node.";

    var grid = el("sol-matrix");
    grid.innerHTML = "";
    var corner = document.createElement("div");
    corner.className = "m-hdr";
    grid.appendChild(corner);
    for (var x = 0; x < 13; x++) {
        var hdr = document.createElement("div");
        hdr.className = "m-hdr";
        hdr.textContent = RANK_GRID[x];
        grid.appendChild(hdr);
    }

    for (var r = 0; r < 13; r++) {
        var rhdr = document.createElement("div");
        rhdr.className = "m-hdr";
        rhdr.textContent = RANK_GRID[r];
        grid.appendChild(rhdr);
        for (var c = 0; c < 13; c++) {
            (function (rowIdx, colIdx) {
                var lbl = cellLabel(rowIdx, colIdx);
                var idxs = sol.classMap[p][lbl] || [];
                var cell = document.createElement("div");
                cell.className = "m-cell sol-cell";
                if (state.solPinned && state.solPinned[0] === rowIdx && state.solPinned[1] === colIdx) {
                    cell.classList.add("pinned");
                }
                if (idxs.length > 0) {
                    var cReach = 0;
                    var fSum = 0;
                    var cSum = 0;
                    var rSum = 0;
                    for (var m = 0; m < idxs.length; m++) {
                        var hi = idxs[m];
                        var rw = reachVec[hi] || 0;
                        cReach += rw;
                        fSum += rw * handCats[hi][0];
                        cSum += rw * handCats[hi][1];
                        rSum += rw * handCats[hi][2];
                    }
                    if (cReach > 0 && maxBaseW > 0) {
                        var reachRatio = Math.max(0, Math.min(1, (cReach / idxs.length) / maxBaseW));
                        var fill = document.createElement("div");
                        fill.className = "sol-fill";
                        fill.style.height = (reachRatio * 100).toFixed(1) + "%";
                        var fp = (fSum / cReach) * 100;
                        var cp = (cSum / cReach) * 100;
                        var rp = (rSum / cReach) * 100;
                        if (fp > 0) {
                            var sf = document.createElement("div");
                            sf.className = "sol-seg-f";
                            sf.style.width = fp.toFixed(2) + "%";
                            fill.appendChild(sf);
                        }
                        if (cp > 0) {
                            var sc = document.createElement("div");
                            sc.className = "sol-seg-c";
                            sc.style.width = cp.toFixed(2) + "%";
                            fill.appendChild(sc);
                        }
                        if (rp > 0) {
                            var sr = document.createElement("div");
                            sr.className = "sol-seg-r";
                            sr.style.width = rp.toFixed(2) + "%";
                            fill.appendChild(sr);
                        }
                        cell.appendChild(fill);
                    }
                }
                var sp = document.createElement("span");
                sp.className = "sol-label";
                sp.textContent = lbl;
                cell.appendChild(sp);

                cell.addEventListener("mouseenter", function () {
                    state.solHovered = [rowIdx, colIdx];
                    if (!state.solPinned) renderSolComboInspector(rowIdx, colIdx);
                });
                cell.addEventListener("click", function () {
                    if (state.solPinned && state.solPinned[0] === rowIdx && state.solPinned[1] === colIdx) {
                        state.solPinned = null;
                    } else {
                        state.solPinned = [rowIdx, colIdx];
                    }
                    renderSolutionNode();
                    if (state.solPinned) renderSolComboInspector(rowIdx, colIdx);
                });
                grid.appendChild(cell);
            })(r, c);
        }
    }

    if (state.solPinned) {
        renderSolComboInspector(state.solPinned[0], state.solPinned[1]);
    } else {
        el("sol-detail-title").textContent = "Combo Strategy Inspector";
        el("sol-detail-sub").textContent = "Hover any cell to preview its visual card combinations; click to pin.";
        el("sol-detail-mix-bar").innerHTML = "";
        el("sol-detail-rows").innerHTML = "";
    }
}

function fillMixBar(container, fp, cp, rp) {
    container.innerHTML = "";
    var tot = fp + cp + rp;
    if (tot <= 0) return;
    if (fp > 0) {
        var f = document.createElement("div");
        f.className = "sol-seg-f";
        f.style.width = ((fp / tot) * 100).toFixed(2) + "%";
        container.appendChild(f);
    }
    if (cp > 0) {
        var c = document.createElement("div");
        c.className = "sol-seg-c";
        c.style.width = ((cp / tot) * 100).toFixed(2) + "%";
        container.appendChild(c);
    }
    if (rp > 0) {
        var r = document.createElement("div");
        r.className = "sol-seg-r";
        r.style.width = ((rp / tot) * 100).toFixed(2) + "%";
        container.appendChild(r);
    }
}

function renderSolComboInspector(rowIdx, colIdx) {
    var sol = state.solution;
    if (!sol) return;
    var node = state.solNodeMap[state.solCurrentKey];
    if (!node) return;
    var p = node.player;
    var lbl = cellLabel(rowIdx, colIdx);
    var idxs = sol.classMap[p][lbl] || [];
    var isPinned = state.solPinned && state.solPinned[0] === rowIdx && state.solPinned[1] === colIdx;
    el("sol-detail-title").textContent = describeHandClass(lbl) + (isPinned ? "  [Pinned]" : "");

    var rowsBox = el("sol-detail-rows");
    rowsBox.innerHTML = "";
    if (idxs.length === 0) {
        el("sol-detail-sub").textContent = "No hands of this class exist in this player's range.";
        el("sol-detail-mix-bar").innerHTML = "";
        return;
    }

    var profEntry = sol.players[p].profile[node.key];
    var actions = profEntry ? profEntry.actions : node.actions;
    var stratMatrix = profEntry ? profEntry.strategy : [];
    var reachVec = node.reach;
    var baseWeights = sol.players[p].weights;
    var maxBaseW = 0;
    for (var bw = 0; bw < baseWeights.length; bw++) maxBaseW = Math.max(maxBaseW, baseWeights[bw]);

    var cReach = 0;
    var fSum = 0;
    var cSum = 0;
    var rSum = 0;
    for (var i = 0; i < idxs.length; i++) {
        var hi = idxs[i];
        var rw = reachVec[hi] || 0;
        var sRow = stratMatrix[hi] || [];
        cReach += rw;
        for (var a = 0; a < actions.length; a++) {
            var tok = actions[a];
            if (tok === "f") fSum += rw * (sRow[a] || 0);
            else if (tok === "c") cSum += rw * (sRow[a] || 0);
            else rSum += rw * (sRow[a] || 0);
        }
    }

    var denom = cReach > 0 ? cReach : 1;
    var reachPct = maxBaseW > 0 ? ((cReach / idxs.length) / maxBaseW) * 100 : 0;
    el("sol-detail-sub").textContent =
        "Reach: " + reachPct.toFixed(1) + "%  \u2022  " +
        "Fold " + ((fSum / denom) * 100).toFixed(1) + "%  \u2022  " +
        "Check/Call " + ((cSum / denom) * 100).toFixed(1) + "%  \u2022  " +
        "Bet/Raise " + ((rSum / denom) * 100).toFixed(1) + "%";
    fillMixBar(el("sol-detail-mix-bar"), fSum, cSum, rSum);

    for (var m = 0; m < idxs.length; m++) {
        var idx = idxs[m];
        var hand = sol.players[p].hands[idx];
        var rowProbs = stratMatrix[idx] || [];
        var cf = 0;
        var cc = 0;
        var cr = 0;
        var parts = [];
        for (var k = 0; k < actions.length; k++) {
            var pr = rowProbs[k] || 0;
            if (actions[k] === "f") cf += pr;
            else if (actions[k] === "c") cc += pr;
            else cr += pr;
            if (pr * 100 >= 0.5) {
                parts.push(formatActionLabel(actions[k], node.to_call) + " " + Math.round(pr * 100) + "%");
            }
        }
        var rCond = maxBaseW > 0 ? ((reachVec[idx] || 0) / maxBaseW) * 100 : 0;

        var rowDiv = document.createElement("div");
        rowDiv.className = "sol-combo-row";

        var pair = document.createElement("div");
        pair.className = "combo-cards";
        pair.appendChild(makeCardEl(hand.slice(0, 2), { mini: true }));
        pair.appendChild(makeCardEl(hand.slice(2, 4), { mini: true }));
        rowDiv.appendChild(pair);

        var rLbl = document.createElement("div");
        rLbl.style.fontSize = "11px";
        rLbl.style.fontWeight = "700";
        rLbl.style.color = "var(--muted)";
        rLbl.style.textAlign = "right";
        rLbl.textContent = Math.round(rCond) + "%";
        rowDiv.appendChild(rLbl);

        var right = document.createElement("div");
        var bar = document.createElement("div");
        bar.className = "sol-mix-bar";
        bar.style.height = "8px";
        fillMixBar(bar, cf, cc, cr);
        right.appendChild(bar);
        var txt = document.createElement("div");
        txt.className = "sol-action-text";
        txt.textContent = parts.length ? parts.join("  \u2022  ") : "0%";
        right.appendChild(txt);
        rowDiv.appendChild(right);

        rowsBox.appendChild(rowDiv);
    }
}

// ------------------------------------------------------------------
// Tabs, Modals, Scenarios & Walkthrough
// ------------------------------------------------------------------
function switchTab(tabName) {
    var btns = document.querySelectorAll(".tab-btn");
    for (var i = 0; i < btns.length; i++) {
        btns[i].classList.toggle("active", btns[i].dataset.tab === tabName);
    }
    el("tab-ranges").classList.toggle("active", tabName === "ranges");
    el("tab-solution").classList.toggle("active", tabName === "solution");
    el("tab-log").classList.toggle("active", tabName === "log");
}

function buildGuideContent() {
    var wf = el("guide-workflow-content");
    wf.innerHTML = "";
    var suitSec = document.createElement("div");
    suitSec.className = "guide-section";
    suitSec.innerHTML = "<h4>Card Suits (Toggle 4-Color Deck in Header)</h4>";
    var sr = document.createElement("div");
    sr.style.display = "flex";
    sr.style.flexWrap = "wrap";
    sr.style.gap = "12px";
    sr.style.marginTop = "6px";
    for (var si = 0; si < SUITS.length; si++) {
        var sc = SUITS[si];
        var pill = document.createElement("span");
        pill.style.display = "inline-flex";
        pill.style.alignItems = "center";
        pill.style.gap = "5px";
        pill.style.fontWeight = "700";
        pill.className = suitColorClass(sc);
        var im = document.createElement("img");
        im.src = suitImgPath(sc);
        im.style.width = "18px";
        im.style.height = "18px";
        pill.appendChild(im);
        pill.appendChild(document.createTextNode(SUIT_LABELS[sc] + " (" + sc + ")"));
        sr.appendChild(pill);
    }
    suitSec.appendChild(sr);
    wf.appendChild(suitSec);

    function appendSections(target, list) {
        for (var i = 0; i < list.length; i++) {
            var box = document.createElement("div");
            box.className = "guide-section";
            var h = document.createElement("h4");
            h.textContent = list[i][0];
            var p = document.createElement("p");
            p.textContent = list[i][1];
            box.appendChild(h);
            box.appendChild(p);
            target.appendChild(box);
        }
    }
    appendSections(wf, WORKFLOW_GUIDE);
    el("guide-theory-content").innerHTML = "";
    appendSections(el("guide-theory-content"), THEORY_PRIMER);
}

function applyScenario(sc, autoSolve) {
    el("board-input").value = sc.board;
    el("pot-input").value = String(sc.pot);
    el("stack-input").value = String(sc.stack);
    el("bet-sizes-input").value = sc.bet_sizes;
    el("oop-first-bets").value = sc.oop_first_bets || "";
    el("ip-first-bets").value = sc.ip_first_bets || "";
    el("oop-first-raises").value = sc.oop_first_raises || "";
    el("ip-first-raises").value = sc.ip_first_raises || "";
    el("oop-next-raises").value = sc.oop_next_raises || "";
    el("ip-next-raises").value = sc.ip_next_raises || "";
    el("allin-toggle").checked = Boolean(sc.include_all_in);
    setAlgo(sc.algo || "cfr+");
    el("iters-input").value = sc.iterations || "500";
    el("target-input").value = sc.target_expl || "";

    var hasAdv = sc.oop_first_bets || sc.ip_first_bets || sc.oop_first_raises || sc.ip_first_raises || sc.oop_next_raises || sc.ip_next_raises;
    if (hasAdv) {
        el("adv-bets-panel").classList.remove("hidden");
        el("btn-adv-toggle").innerHTML = "&#9662; Advanced bet sizing (by position &amp; action)";
    }

    if (sc.p0_preset) applyRangePreset(0, sc.p0_preset);
    else resetPlayerRange(0);
    if (sc.p1_preset) applyRangePreset(1, sc.p1_preset);
    else resetPlayerRange(1);

    refreshBoardUI();
    refreshPotAndBetPreviews();
    refreshRangeSummary();
    refreshRangeMatrix();
    refreshRangeSelectionDetail();
    appendLog("Loaded scenario: " + sc.name + " -- " + sc.description);
    setStatus("Loaded scenario: " + sc.name);
    if (autoSolve && state.engineReady && !state.solving) {
        startSolve();
    }
}

function clearWtHighlight() {
    if (state.wtHighlighted) {
        state.wtHighlighted.classList.remove("wt-highlight");
        state.wtHighlighted = null;
    }
}

function renderWalkthroughStep() {
    var step = WALKTHROUGH_STEPS[state.wtIndex];
    el("wt-title").textContent = step.title;
    el("wt-progress").textContent = "Progress: " + (state.wtIndex + 1) + " / " + WALKTHROUGH_STEPS.length + " steps";
    el("wt-what").textContent = step.what;
    el("wt-theory").textContent = step.theory;
    el("wt-tip").textContent = step.tip;
    el("btn-wt-prev").disabled = state.wtIndex === 0;
    el("btn-wt-next").textContent = state.wtIndex === WALKTHROUGH_STEPS.length - 1 ? "Finish Tour" : "Next \u2192";

    clearWtHighlight();
    if (step.target === "adv-bets-panel") {
        el("adv-bets-panel").classList.remove("hidden");
        el("btn-adv-toggle").innerHTML = "&#9662; Advanced bet sizing (by position &amp; action)";
    }
    if (step.tab) switchTab(step.tab);
    var targetEl = el(step.target);
    if (targetEl) {
        targetEl.classList.add("wt-highlight");
        state.wtHighlighted = targetEl;
        targetEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
}

function openWalkthrough(startIdx) {
    state.wtIndex = startIdx || 0;
    state.wtOpen = true;
    el("wt-coach").classList.add("open");
    renderWalkthroughStep();
}

function closeWalkthrough() {
    state.wtOpen = false;
    el("wt-coach").classList.remove("open");
    clearWtHighlight();
}

// ------------------------------------------------------------------
// Web Worker Integration
// ------------------------------------------------------------------
function initWorker() {
    state.worker = new Worker("./solver.worker.js");
    state.worker.addEventListener("message", function (ev) {
        var msg = ev.data || {};
        if (msg.type === "ready") {
            state.engineReady = true;
            var pill = el("engine-pill");
            pill.textContent = "WASM Engine Ready";
            pill.classList.add("ready");
            var btn = el("btn-solve");
            btn.disabled = false;
            btn.textContent = "Solve Subgame";
            setStatus("Ready -- configure board/ranges and click Solve Subgame.");
            return;
        }
        if (msg.type === "tree") {
            var d = msg.data;
            appendLog("tree_nodes: internal=" + d.internal_nodes + " terminal=" + d.terminal_nodes + " total=" + d.total_nodes + " (P0 hands=" + d.p0_hands + ", P1 hands=" + d.p1_hands + ")");
            return;
        }
        if (msg.type === "progress") {
            var pctBar = msg.maxIters > 0 ? Math.min(100, (msg.iters / msg.maxIters) * 100) : 0;
            el("progress-fill").style.width = pctBar.toFixed(1) + "%";
            if (msg.evaluated && msg.expPct !== null) {
                var line = msg.algoLabel + ": iter=" + msg.iters + " | exp=" + msg.expPct.toFixed(4) + "% pot (" + msg.expChips.toFixed(3) + " chips) | " + msg.elapsedSec.toFixed(2) + "s";
                appendLog(line);
                setStatus("Solving (" + msg.iters + "/" + msg.maxIters + ") -- " + msg.expPct.toFixed(3) + "% pot");
            } else {
                setStatus("Solving (" + msg.iters + "/" + msg.maxIters + ")...");
            }
            return;
        }
        if (msg.type === "stopped") {
            finishSolveUI();
            appendLog("Solve stopped at iter=" + msg.iters + " (" + msg.elapsedSec.toFixed(2) + "s)");
            setStatus("Solve stopped.");
            return;
        }
        if (msg.type === "done") {
            finishSolveUI();
            el("progress-fill").style.width = "100%";
            if (msg.targetPct !== null && msg.targetPct > 0) {
                appendLog(msg.targetMet ? "Target met at iter=" + msg.iters + " (" + msg.expPct.toFixed(4) + "% pot <= " + msg.targetPct + "%)" : "Target not met (final=" + msg.expPct.toFixed(4) + "% pot)");
            }
            setStatus(msg.summary);
            applySolution(msg.strategy, msg.summary);
            return;
        }
        if (msg.type === "error") {
            finishSolveUI();
            var pillErr = el("engine-pill");
            if (!state.engineReady) {
                pillErr.textContent = "WASM Load Error";
                pillErr.classList.add("error");
            }
            appendLog("ERROR: " + msg.message);
            setStatus("Error: " + msg.message);
        }
    });
}

function finishSolveUI() {
    state.solving = false;
    var btn = el("btn-solve");
    btn.className = "btn btn-primary";
    btn.textContent = "Solve Subgame";
    btn.disabled = !state.engineReady;
    el("progress-wrap").classList.remove("active");
}

function startSolve() {
    if (!state.engineReady) return;
    if (state.solving) {
        state.worker.postMessage({ type: "stop" });
        setStatus("Stopping solver...");
        return;
    }
    var payload;
    try {
        payload = collectConfigPayload();
    } catch (err) {
        setStatus("Invalid config: " + err.message);
        appendLog("Config error: " + err.message);
        return;
    }
    var rawIters = el("iters-input").value.trim();
    var rawTarget = el("target-input").value.trim();
    var iterations = rawIters ? parseInt(rawIters, 10) : null;
    var targetPct = rawTarget ? parseFloat(rawTarget) : null;
    if (!iterations && !targetPct) {
        setStatus("Enter Max Iterations and/or Target Exploitability (% pot).");
        return;
    }

    state.solving = true;
    var btn = el("btn-solve");
    btn.className = "btn btn-danger";
    btn.textContent = "Stop Solve";
    el("progress-fill").style.width = "0%";
    el("progress-wrap").classList.add("active");
    appendLog("--- Running " + state.algo.toUpperCase() + " on " + payload.board.join(" ") + " (pot=" + payload.pot + ", stack=" + payload.stack + ") ---");
    setStatus("Starting solver...");

    state.worker.postMessage({
        type: "solve",
        configJson: JSON.stringify(payload),
        algo: state.algo,
        iterations: iterations,
        targetPct: targetPct,
        pot: payload.pot,
        seed: 7,
    });
}

// ------------------------------------------------------------------
// Event Wiring & Bootstrap
// ------------------------------------------------------------------
function wireEvents() {
    document.addEventListener("mouseup", function () {
        state.dragging = false;
    });

    // Scenario dropdown
    var scenSel = el("scenario-select");
    for (var i = 0; i < SAMPLE_SCENARIOS.length; i++) {
        var opt = document.createElement("option");
        opt.value = String(i);
        opt.textContent = SAMPLE_SCENARIOS[i].name;
        scenSel.appendChild(opt);
    }
    var demoOpt = document.createElement("option");
    demoOpt.value = "demo_solve";
    demoOpt.textContent = ">> Load & Solve Guided Demo Spot";
    scenSel.appendChild(demoOpt);
    scenSel.addEventListener("change", function () {
        var v = scenSel.value;
        scenSel.value = "";
        if (!v) return;
        if (v === "demo_solve") {
            applyScenario(SAMPLE_SCENARIOS[1], true);
        } else {
            applyScenario(SAMPLE_SCENARIOS[parseInt(v, 10)], false);
        }
    });

    el("four-color-toggle").addEventListener("change", function () {
        state.fourColor = el("four-color-toggle").checked;
        refreshBoardUI();
        buildGuideContent();
        if (el("modal-picker").classList.contains("open")) renderPickerModal();
        if (state.solPinned) renderSolComboInspector(state.solPinned[0], state.solPinned[1]);
        else if (state.solHovered) renderSolComboInspector(state.solHovered[0], state.solHovered[1]);
    });

    el("btn-dismiss-qs").addEventListener("click", function () {
        el("quickstart-strip").classList.add("hidden");
    });

    el("btn-pick-cards").addEventListener("click", openCardPicker);
    el("btn-random-board").addEventListener("click", function () {
        el("board-input").value = randomBoardCards().join(" ");
        refreshBoardUI();
    });

    el("board-input").addEventListener("input", refreshBoardUI);
    el("pot-input").addEventListener("input", refreshPotAndBetPreviews);
    el("stack-input").addEventListener("input", refreshPotAndBetPreviews);
    el("bet-sizes-input").addEventListener("input", refreshPotAndBetPreviews);
    el("allin-toggle").addEventListener("change", refreshPotAndBetPreviews);

    var betPresetBtns = document.querySelectorAll("[data-bets]");
    for (var bp = 0; bp < betPresetBtns.length; bp++) {
        betPresetBtns[bp].addEventListener("click", function (ev) {
            el("bet-sizes-input").value = ev.currentTarget.dataset.bets;
            refreshPotAndBetPreviews();
        });
    }

    el("btn-adv-toggle").addEventListener("click", function () {
        var panel = el("adv-bets-panel");
        var hidden = panel.classList.toggle("hidden");
        el("btn-adv-toggle").innerHTML = (hidden ? "&#9656;" : "&#9662;") + " Advanced bet sizing (by position &amp; action)";
    });

    el("btn-solve").addEventListener("click", startSolve);

    el("btn-save-json").addEventListener("click", function () {
        try {
            var payload = collectConfigPayload();
            var blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
            var url = URL.createObjectURL(blob);
            var a = document.createElement("a");
            a.href = url;
            a.download = "river_subgame_config.json";
            a.click();
            URL.revokeObjectURL(url);
            setStatus("Saved river_subgame_config.json");
        } catch (err) {
            setStatus("Invalid config: " + err.message);
        }
    });

    el("btn-load-json").addEventListener("click", function () {
        el("file-load-json").click();
    });

    el("file-load-json").addEventListener("change", function (ev) {
        var file = ev.target.files && ev.target.files[0];
        if (!file) return;
        var reader = new FileReader();
        reader.onload = function () {
            try {
                var data = JSON.parse(String(reader.result));
                applyLoadedConfig(data);
                setStatus("Loaded " + file.name);
                appendLog("Loaded config from " + file.name);
            } catch (err) {
                setStatus("Failed to load JSON: " + err.message);
            }
        };
        reader.readAsText(file);
        ev.target.value = "";
    });

    // Main workspace tabs
    var tabBtns = document.querySelectorAll(".tab-btn");
    for (var tb = 0; tb < tabBtns.length; tb++) {
        tabBtns[tb].addEventListener("click", function (ev) {
            switchTab(ev.currentTarget.dataset.tab);
        });
    }

    // Range player subtabs
    var pTabs = document.querySelectorAll("[data-player]");
    for (var pt = 0; pt < pTabs.length; pt++) {
        pTabs[pt].addEventListener("click", function (ev) {
            var p = parseInt(ev.currentTarget.dataset.player, 10);
            state.activePlayer = p;
            for (var k = 0; k < pTabs.length; k++) pTabs[k].classList.toggle("active", k === p);
            refreshRangeSummary();
            refreshRangeMatrix();
            refreshRangeSelectionDetail();
        });
    }

    // Range side controls
    el("btn-range-apply").addEventListener("click", function () {
        var p = state.activePlayer;
        var sel = state.selectedCell[p];
        if (!sel) return;
        var lbl = cellLabel(sel[0], sel[1]);
        var raw = el("range-weight-input").value.trim();
        var model = state.ranges[p];
        if (!raw || parseFloat(raw) <= 0) {
            delete model.cells[lbl];
            clearOverridesForCell(model, lbl);
        } else {
            model.cells[lbl] = parseFloat(raw);
        }
        refreshRangeSummary();
        refreshRangeMatrix();
        refreshRangeSelectionDetail();
    });

    el("btn-range-clear-cell").addEventListener("click", function () {
        var p = state.activePlayer;
        var sel = state.selectedCell[p];
        if (!sel) return;
        var lbl = cellLabel(sel[0], sel[1]);
        delete state.ranges[p].cells[lbl];
        clearOverridesForCell(state.ranges[p], lbl);
        refreshRangeSummary();
        refreshRangeMatrix();
        refreshRangeSelectionDetail();
    });

    el("btn-range-edit-combos").addEventListener("click", function () {
        var p = state.activePlayer;
        var sel = state.selectedCell[p];
        if (!sel) return;
        openComboOverridesModal(p, sel[0], sel[1]);
    });

    var swatches = document.querySelectorAll("[data-brush]");
    for (var sw = 0; sw < swatches.length; sw++) {
        swatches[sw].addEventListener("click", function (ev) {
            el("range-brush-input").value = ev.currentTarget.dataset.brush;
        });
    }

    // Picker modal
    el("btn-picker-random").addEventListener("click", function () {
        state.pickerSelected = randomBoardCards();
        renderPickerModal();
    });
    el("btn-picker-clear").addEventListener("click", function () {
        state.pickerSelected = [];
        renderPickerModal();
    });
    el("btn-picker-apply").addEventListener("click", function () {
        if (state.pickerSelected.length !== 5) {
            el("picker-count").textContent = "Please select exactly 5 river cards!";
            return;
        }
        el("board-input").value = state.pickerSelected.join(" ");
        el("modal-picker").classList.remove("open");
        refreshBoardUI();
    });

    // Combo overrides modal
    el("btn-combos-apply").addEventListener("click", function () {
        var model = state.ranges[state.overridePlayer];
        var inputs = el("combos-override-grid").querySelectorAll("input[data-combo]");
        for (var i = 0; i < inputs.length; i++) {
            var cb = inputs[i].dataset.combo;
            var raw = inputs[i].value.trim();
            if (!raw || parseFloat(raw) <= 0) delete model.combos[cb];
            else model.combos[cb] = parseFloat(raw);
        }
        refreshRangeSummary();
        refreshRangeMatrix();
        refreshRangeSelectionDetail();
    });
    el("btn-combos-clear").addEventListener("click", function () {
        clearOverridesForCell(state.ranges[state.overridePlayer], state.overrideLabel);
        var inputs = el("combos-override-grid").querySelectorAll("input[data-combo]");
        for (var i = 0; i < inputs.length; i++) inputs[i].value = "";
        refreshRangeSummary();
        refreshRangeMatrix();
        refreshRangeSelectionDetail();
    });
    el("btn-combos-fill").addEventListener("click", function () {
        var model = state.ranges[state.overridePlayer];
        var val = Object.prototype.hasOwnProperty.call(model.cells, state.overrideLabel)
            ? String(model.cells[state.overrideLabel])
            : "1.0";
        var inputs = el("combos-override-grid").querySelectorAll("input[data-combo]");
        for (var i = 0; i < inputs.length; i++) inputs[i].value = val;
    });

    // Solution navigation
    el("sol-node-select").addEventListener("change", function () {
        selectSolutionNode(el("sol-node-select").value);
    });
    el("btn-sol-back").addEventListener("click", function () {
        var k = state.solCurrentKey;
        if (!k || k === "root") return;
        var parentKey = k.indexOf("/") >= 0 ? k.slice(0, k.lastIndexOf("/")) : "root";
        selectSolutionNode(parentKey);
    });

    // Log clear
    el("btn-clear-log").addEventListener("click", function () {
        el("solver-log").textContent = "";
    });

    // Guide modal
    el("btn-guide-modal").addEventListener("click", function () {
        buildGuideContent();
        el("modal-guide").classList.add("open");
    });
    var gTabs = document.querySelectorAll("[data-gtab]");
    for (var gt = 0; gt < gTabs.length; gt++) {
        gTabs[gt].addEventListener("click", function (ev) {
            var which = ev.currentTarget.dataset.gtab;
            for (var k = 0; k < gTabs.length; k++) gTabs[k].classList.toggle("active", gTabs[k].dataset.gtab === which);
            el("guide-workflow-content").classList.toggle("hidden", which !== "workflow");
            el("guide-theory-content").classList.toggle("hidden", which !== "theory");
        });
    }
    el("btn-guide-start-wt").addEventListener("click", function () {
        el("modal-guide").classList.remove("open");
        openWalkthrough(0);
    });

    // Walkthrough
    el("btn-walkthrough").addEventListener("click", function () {
        openWalkthrough(0);
    });
    el("btn-wt-close").addEventListener("click", closeWalkthrough);
    el("btn-wt-prev").addEventListener("click", function () {
        if (state.wtIndex > 0) {
            state.wtIndex--;
            renderWalkthroughStep();
        }
    });
    el("btn-wt-next").addEventListener("click", function () {
        if (state.wtIndex < WALKTHROUGH_STEPS.length - 1) {
            state.wtIndex++;
            renderWalkthroughStep();
        } else {
            closeWalkthrough();
        }
    });
    el("btn-wt-demo").addEventListener("click", function () {
        applyScenario(SAMPLE_SCENARIOS[1], true);
    });

    // Generic modal close
    var closeBtns = document.querySelectorAll("[data-close]");
    for (var cb = 0; cb < closeBtns.length; cb++) {
        closeBtns[cb].addEventListener("click", function (ev) {
            el(ev.currentTarget.dataset.close).classList.remove("open");
        });
    }
}

function bootstrap() {
    buildAlgoPills();
    buildRangePresetButtons();
    buildEmptySolMatrix();
    buildGuideContent();
    wireEvents();
    refreshBoardUI();
    refreshPotAndBetPreviews();
    refreshRangeSelectionDetail();
    initWorker();
}

bootstrap();
