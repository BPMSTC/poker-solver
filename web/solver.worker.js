/* global importScripts, createRiverSolverModule */
"use strict";

var solverModule = null;
var initPromise = null;
var stopRequested = false;
var running = false;

function ensureModule() {
    if (solverModule) {
        return Promise.resolve(solverModule);
    }
    if (initPromise) {
        return initPromise;
    }
    importScripts("./wasm/river_solver.js");
    initPromise = createRiverSolverModule({
        locateFile: function (path) {
            return "./wasm/" + path;
        },
    }).then(function (mod) {
        solverModule = mod;
        return mod;
    });
    return initPromise;
}

ensureModule()
    .then(function () {
        self.postMessage({ type: "ready" });
    })
    .catch(function (err) {
        self.postMessage({ type: "error", message: String(err && err.message ? err.message : err) });
    });

function callJson(mod, fnName, argTypes, args) {
    var ptr = mod.ccall(fnName, "number", argTypes, args);
    var text = mod.UTF8ToString(ptr);
    return JSON.parse(text);
}

function buildCheckpoints(iterations, targetPct) {
    var hasIters = iterations !== null && iterations !== undefined && iterations > 0;
    var hasTarget = targetPct !== null && targetPct !== undefined && targetPct > 0;
    var cps = [];

    if (!hasIters && !hasTarget) {
        return [500];
    }

    if (hasTarget && !hasIters) {
        // Unbounded doubling checkpoints (capped reasonably in browser).
        var t = 5;
        while (t <= 16384) {
            cps.push(t);
            t *= 2;
        }
        return cps;
    }

    if (hasTarget && hasIters) {
        if (iterations <= 5) {
            return [iterations];
        }
        var c = 5;
        while (c < iterations) {
            cps.push(c);
            c *= 2;
        }
        if (cps[cps.length - 1] !== iterations) {
            cps.push(iterations);
        }
        return cps;
    }

    // Fixed iterations: split into smooth progress chunks.
    var chunks = Math.min(10, iterations);
    var step = Math.max(1, Math.floor(iterations / chunks));
    var cur = step;
    while (cur < iterations) {
        cps.push(cur);
        cur += step;
    }
    cps.push(iterations);
    return cps;
}

function runSolve(payload) {
    ensureModule()
        .then(function (mod) {
            stopRequested = false;
            running = true;
            var initRes = callJson(
                mod,
                "wasm_init_session",
                ["string", "string", "number"],
                [payload.configJson, payload.algo || "cfr+", payload.seed || 7]
            );
            if (!initRes.ok) {
                self.postMessage({ type: "error", message: initRes.error || "Failed to initialize solver." });
                running = false;
                return;
            }
            self.postMessage({ type: "tree", data: initRes });

            var iterations = payload.iterations;
            var targetPct = payload.targetPct;
            var hasTarget = targetPct !== null && targetPct !== undefined && targetPct > 0;
            var checkpoints = buildCheckpoints(iterations, targetPct);
            var maxTarget = checkpoints[checkpoints.length - 1];
            var completed = 0;
            var lastExpChips = null;
            var lastExpPct = null;
            var lastElapsed = 0;
            var targetMet = false;

            for (var i = 0; i < checkpoints.length; i++) {
                if (stopRequested) {
                    break;
                }
                var target = checkpoints[i];
                var delta = target - completed;
                if (delta <= 0) {
                    continue;
                }
                var isLast = i === checkpoints.length - 1;
                var shouldEval = hasTarget || isLast;
                var stepRes = callJson(
                    mod,
                    "wasm_step_session",
                    ["number", "number"],
                    [delta, shouldEval ? 1 : 0]
                );
                if (!stepRes.ok) {
                    self.postMessage({ type: "error", message: stepRes.error || "Solver step failed." });
                    mod.ccall("wasm_free_session", null, [], []);
                    running = false;
                    return;
                }
                completed = stepRes.iters;
                lastElapsed = stepRes.elapsed_sec;
                if (stepRes.evaluated) {
                    lastExpChips = stepRes.exp_chips;
                    lastExpPct = stepRes.exp_pct;
                }
                self.postMessage({
                    type: "progress",
                    iters: completed,
                    maxIters: maxTarget,
                    evaluated: Boolean(stepRes.evaluated),
                    expChips: lastExpChips,
                    expPct: lastExpPct,
                    elapsedSec: lastElapsed,
                    algoLabel: initRes.algo_label,
                });

                if (hasTarget && stepRes.evaluated && stepRes.exp_pct <= targetPct) {
                    targetMet = true;
                    break;
                }
            }

            if (stopRequested) {
                mod.ccall("wasm_free_session", null, [], []);
                self.postMessage({
                    type: "stopped",
                    iters: completed,
                    elapsedSec: lastElapsed,
                });
                running = false;
                return;
            }

            // Guarantee final exploitability readout if stopped right before eval.
            if (lastExpChips === null) {
                var evalRes = callJson(mod, "wasm_step_session", ["number", "number"], [0, 1]);
                if (evalRes.ok && evalRes.evaluated) {
                    lastExpChips = evalRes.exp_chips;
                    lastExpPct = evalRes.exp_pct;
                    lastElapsed = evalRes.elapsed_sec;
                }
            }

            var exported = callJson(mod, "wasm_export_strategy", [], []);
            mod.ccall("wasm_free_session", null, [], []);
            running = false;

            if (!exported.ok) {
                self.postMessage({ type: "error", message: exported.error || "Failed to export strategy." });
                return;
            }

            var summary = "Solved (" + initRes.algo_label + ") in " + lastElapsed.toFixed(2) + "s";
            if (lastExpPct !== null && lastExpChips !== null) {
                summary += " \u2022 Exploitability: " + lastExpPct.toFixed(3) + "% pot (" + lastExpChips.toFixed(2) + " chips)";
            }

            self.postMessage({
                type: "done",
                strategy: exported,
                summary: summary,
                targetMet: targetMet,
                targetPct: targetPct,
                iters: completed,
                elapsedSec: lastElapsed,
                expChips: lastExpChips,
                expPct: lastExpPct,
            });
        })
        .catch(function (err) {
            running = false;
            self.postMessage({ type: "error", message: String(err && err.message ? err.message : err) });
        });
}

self.addEventListener("message", function (ev) {
    var msg = ev.data || {};
    if (msg.type === "stop") {
        stopRequested = true;
        return;
    }
    if (msg.type === "solve") {
        if (running) {
            self.postMessage({ type: "error", message: "A solve is already running." });
            return;
        }
        runSolve(msg);
    }
});
