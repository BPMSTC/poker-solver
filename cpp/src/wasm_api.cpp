#include "wasm_api.h"

#include <algorithm>
#include <array>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <exception>
#include <functional>
#include <iomanip>
#include <memory>
#include <sstream>
#include <string>
#include <tuple>
#include <vector>

#include "cards.h"
#include "mccfr.h"
#include "river_game.h"
#include "subgame_config.h"
#include "trainer.h"

namespace {

std::string g_response;

struct WasmSession {
    std::unique_ptr<RiverGame> game;
    std::unique_ptr<Tree> tree;
    std::unique_ptr<Trainer> trainer;
    std::unique_ptr<MCCFRTrainer> mccfr;
    bool is_mccfr = false;
    bool mccfr_linear = false;
    std::string algo_label;
    std::int64_t iterations = 0;
    std::chrono::steady_clock::time_point start_time;
};

std::unique_ptr<WasmSession> g_session;

std::string json_escape(const std::string &input) {
    std::string out;
    out.reserve(input.size() + 8);
    for (char ch : input) {
        switch (ch) {
            case '"':
                out += "\\\"";
                break;
            case '\\':
                out += "\\\\";
                break;
            case '\b':
                out += "\\b";
                break;
            case '\f':
                out += "\\f";
                break;
            case '\n':
                out += "\\n";
                break;
            case '\r':
                out += "\\r";
                break;
            case '\t':
                out += "\\t";
                break;
            default:
                out.push_back(ch);
                break;
        }
    }
    return out;
}

const char *error_json(const std::string &msg) {
    std::ostringstream oss;
    oss << "{\"ok\":false,\"error\":\"" << json_escape(msg) << "\"}";
    g_response = oss.str();
    return g_response.c_str();
}

std::string normalize_algo(std::string value) {
    for (char &ch : value) {
        ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    }
    return value;
}

bool is_mccfr_algo(const std::string &value) {
    return value == "mccfr" || value == "mc" || value == "montecarlo" || value == "monte_carlo";
}

bool is_mccfr_linear_algo(const std::string &value) {
    return value == "mccfr-linear" || value == "mccfr_lin" || value == "mccfrlinear" || value == "mccfr-lin" ||
           value == "mccfr_l";
}

Algorithm parse_algo(const std::string &value) {
    if (value == "cfr") {
        return Algorithm::CFR;
    }
    if (value == "cfr+" || value == "cfrp" || value == "cfrplus") {
        return Algorithm::CFR_PLUS;
    }
    if (value == "lcfr" || value == "linear" || value == "linear_cfr") {
        return Algorithm::LINEAR_CFR;
    }
    return Algorithm::DCFR;
}

std::string format_algo_label(const std::string &value, bool mccfr_lin) {
    if (value == "cfr") {
        return "CFR";
    }
    if (value == "cfr+" || value == "cfrp" || value == "cfrplus") {
        return "CFR+";
    }
    if (value == "lcfr" || value == "linear" || value == "linear_cfr") {
        return "Linear CFR";
    }
    if (is_mccfr_algo(value)) {
        return mccfr_lin ? "Monte Carlo CFR (linear)" : "Monte Carlo CFR";
    }
    return "Discounted CFR";
}

std::string hand_to_string(const Hand &hand) {
    return card_str(hand.cards[0]) + card_str(hand.cards[1]);
}

std::string action_token(const TreeNode &parent, const TreeNode &child, int player) {
    int contrib = (player == 0) ? parent.contrib0 : parent.contrib1;
    int to_call = std::max(parent.contrib0, parent.contrib1) - contrib;
    int child_contrib = (player == 0) ? child.contrib0 : child.contrib1;
    int delta = child_contrib - contrib;
    if (to_call == 0) {
        if (delta == 0) {
            return "c";
        }
        return "b" + std::to_string(delta);
    }
    if (delta == 0 && child.terminal_winner == 1 - player) {
        return "f";
    }
    if (delta == to_call) {
        return "c";
    }
    int raise_amount = delta - to_call;
    return "r" + std::to_string(raise_amount);
}

void build_tree_labels(const Tree &tree,
                       std::vector<std::string> &keys,
                       std::vector<int> &depths,
                       std::vector<std::vector<std::string>> &tokens) {
    keys.assign(tree.nodes.size(), "");
    depths.assign(tree.nodes.size(), 0);
    tokens.assign(tree.nodes.size(), {});
    std::function<void(int, const std::string &, int)> visit;
    visit = [&](int node_id, const std::string &path, int depth) {
        keys[node_id] = path.empty() ? "root" : path;
        depths[node_id] = depth;
        const TreeNode &node = tree.nodes[node_id];
        if (node.player < 0) {
            return;
        }
        tokens[node_id].reserve(node.action_count);
        for (int a = 0; a < node.action_count; ++a) {
            int child_id = node.next[a];
            const TreeNode &child = tree.nodes[child_id];
            std::string tok = action_token(node, child, node.player);
            tokens[node_id].push_back(tok);
            std::string next_path = path.empty() ? tok : path + "/" + tok;
            visit(child_id, next_path, depth + 1);
        }
    };
    visit(tree.root, "", 0);
}

void write_avg_strategy(const WasmSession &session, int player, int node_id, std::vector<double> &out) {
    if (session.is_mccfr) {
        session.mccfr->average_strategy(player, node_id, out);
    } else {
        session.trainer->average_strategy(node_id, out);
    }
}

void propagate_reach(const WasmSession &session,
                     const std::vector<std::vector<double>> &avg_strats,
                     int node_id,
                     const std::vector<double> &reach0,
                     const std::vector<double> &reach1,
                     std::vector<std::vector<double>> &node_reach) {
    const TreeNode &node = session.tree->nodes[node_id];
    if (node.player < 0) {
        return;
    }
    int player = node.player;
    node_reach[node_id] = (player == 0) ? reach0 : reach1;

    const std::vector<double> &strat = avg_strats[node_id];
    int hand_count = static_cast<int>(session.game->hands[player].size());
    int action_count = node.action_count;
    if (strat.empty() || action_count <= 0) {
        return;
    }

    for (int a = 0; a < action_count; ++a) {
        std::vector<double> next_r(static_cast<std::size_t>(hand_count), 0.0);
        const std::vector<double> &src = (player == 0) ? reach0 : reach1;
        for (int h = 0; h < hand_count; ++h) {
            next_r[static_cast<std::size_t>(h)] =
                src[static_cast<std::size_t>(h)] * strat[static_cast<std::size_t>(h * action_count + a)];
        }
        if (player == 0) {
            propagate_reach(session, avg_strats, node.next[a], next_r, reach1, node_reach);
        } else {
            propagate_reach(session, avg_strats, node.next[a], reach0, next_r, node_reach);
        }
    }
}

}  // namespace

extern "C" {

WASM_EXPORT const char *wasm_init_session(const char *config_json, const char *algo_str, int seed) {
    try {
        if (!config_json || config_json[0] == '\0') {
            return error_json("Empty config JSON");
        }
        std::string algo = normalize_algo(algo_str ? algo_str : "cfr+");
        bool mccfr_lin = is_mccfr_linear_algo(algo);
        if (mccfr_lin) {
            algo = "mccfr";
        }
        bool use_mccfr = is_mccfr_algo(algo);

        SubgameConfig subgame = parse_subgame_config_json(std::string(config_json));
        if (subgame.board_cards.empty()) {
            subgame.board_cards = {card_id("Ks"), card_id("Th"), card_id("7s"), card_id("4d"), card_id("2s")};
        }

        RiverConfig config;
        config.board_cards = subgame.board_cards;
        config.pot = subgame.pot;
        config.stack = subgame.stack;
        config.bet_sizes = subgame.bet_sizes;
        config.oop_first_bets = subgame.oop_first_bets;
        config.ip_first_bets = subgame.ip_first_bets;
        config.oop_first_raises = subgame.oop_first_raises;
        config.ip_first_raises = subgame.ip_first_raises;
        config.oop_next_raises = subgame.oop_next_raises;
        config.ip_next_raises = subgame.ip_next_raises;
        config.include_all_in = subgame.include_all_in;
        config.max_raises = subgame.max_raises;
        if (!subgame.players[0].hands.empty()) {
            config.ranges[0] = subgame.players[0].hands;
            config.range_weights[0] = subgame.players[0].weights;
        }
        if (!subgame.players[1].hands.empty()) {
            config.ranges[1] = subgame.players[1].hands;
            config.range_weights[1] = subgame.players[1].weights;
        }

        auto session = std::make_unique<WasmSession>();
        session->game = std::make_unique<RiverGame>(config);
        session->tree = std::make_unique<Tree>(session->game->build_tree());
        session->is_mccfr = use_mccfr;
        session->mccfr_linear = mccfr_lin;
        session->algo_label = format_algo_label(algo, mccfr_lin);
        session->iterations = 0;
        session->start_time = std::chrono::steady_clock::now();

        if (session->game->hands[0].empty() || session->game->hands[1].empty()) {
            return error_json("Both players must have at least one unblocked hand in range");
        }

        if (use_mccfr) {
            std::uint64_t rng_seed = seed > 0 ? static_cast<std::uint64_t>(seed) : 7ULL;
            session->mccfr = std::make_unique<MCCFRTrainer>(*session->game, *session->tree, rng_seed, mccfr_lin);
        } else {
            DcfrParams dcfr;
            session->trainer = std::make_unique<Trainer>(*session->game, *session->tree, parse_algo(algo), dcfr);
        }

        int internal_nodes = 0;
        int terminal_nodes = 0;
        for (const auto &node : session->tree->nodes) {
            if (node.player == -1) {
                terminal_nodes += 1;
            } else {
                internal_nodes += 1;
            }
        }

        std::ostringstream oss;
        oss << "{\"ok\":true"
            << ",\"internal_nodes\":" << internal_nodes
            << ",\"terminal_nodes\":" << terminal_nodes
            << ",\"total_nodes\":" << session->tree->nodes.size()
            << ",\"p0_hands\":" << session->game->hands[0].size()
            << ",\"p1_hands\":" << session->game->hands[1].size()
            << ",\"pot\":" << session->game->base_pot
            << ",\"stack\":" << session->game->stack
            << ",\"algo_label\":\"" << json_escape(session->algo_label) << "\""
            << "}";
        g_session = std::move(session);
        g_response = oss.str();
        return g_response.c_str();
    } catch (const std::exception &ex) {
        g_session.reset();
        return error_json(ex.what());
    }
}

WASM_EXPORT const char *wasm_step_session(int iterations, int compute_exploitability) {
    try {
        if (!g_session) {
            return error_json("No active solver session");
        }
        if (iterations > 0) {
            if (g_session->is_mccfr) {
                g_session->mccfr->run(static_cast<std::int64_t>(iterations));
            } else {
                g_session->trainer->run(iterations);
            }
            g_session->iterations += iterations;
        }

        auto now = std::chrono::steady_clock::now();
        double elapsed = std::chrono::duration<double>(now - g_session->start_time).count();

        std::ostringstream oss;
        oss << std::setprecision(8);
        oss << "{\"ok\":true"
            << ",\"iters\":" << g_session->iterations
            << ",\"elapsed_sec\":" << elapsed;
        if (compute_exploitability) {
            double exp_chips = g_session->is_mccfr ? g_session->mccfr->exploitability()
                                                   : g_session->trainer->exploitability();
            double pot_base = g_session->game->base_pot > 0 ? static_cast<double>(g_session->game->base_pot) : 1.0;
            double exp_pct = (exp_chips / pot_base) * 100.0;
            oss << ",\"evaluated\":true"
                << ",\"exp_chips\":" << exp_chips
                << ",\"exp_pct\":" << exp_pct;
        } else {
            oss << ",\"evaluated\":false";
        }
        oss << "}";
        g_response = oss.str();
        return g_response.c_str();
    } catch (const std::exception &ex) {
        return error_json(ex.what());
    }
}

WASM_EXPORT const char *wasm_export_strategy() {
    try {
        if (!g_session) {
            return error_json("No active solver session");
        }
        const WasmSession &session = *g_session;
        const RiverGame &game = *session.game;
        const Tree &tree = *session.tree;

        std::vector<std::string> keys;
        std::vector<int> depths;
        std::vector<std::vector<std::string>> tokens;
        build_tree_labels(tree, keys, depths, tokens);

        std::size_t n_nodes = tree.nodes.size();
        std::vector<std::vector<double>> avg_strats(n_nodes);
        for (std::size_t node_id = 0; node_id < n_nodes; ++node_id) {
            int player = tree.nodes[node_id].player;
            if (player < 0) {
                continue;
            }
            write_avg_strategy(session, player, static_cast<int>(node_id), avg_strats[node_id]);
        }

        std::vector<std::vector<double>> node_reach(n_nodes);
        propagate_reach(session, avg_strats, tree.root, game.hand_weights[0], game.hand_weights[1], node_reach);

        std::ostringstream oss;
        oss << std::setprecision(6);
        oss << "{\"ok\":true"
            << ",\"pot\":" << game.base_pot
            << ",\"stack\":" << game.stack
            << ",\"algo_label\":\"" << json_escape(session.algo_label) << "\""
            << ",\"iters\":" << session.iterations
            << ",\"board\":[";
        for (std::size_t i = 0; i < game.board_cards.size(); ++i) {
            if (i > 0) {
                oss << ",";
            }
            oss << "\"" << json_escape(card_str(game.board_cards[i])) << "\"";
        }
        oss << "],\"players\":[";
        for (int player = 0; player < 2; ++player) {
            if (player > 0) {
                oss << ",";
            }
            oss << "{\"hands\":[";
            for (std::size_t i = 0; i < game.hands[player].size(); ++i) {
                if (i > 0) {
                    oss << ",";
                }
                oss << "\"" << json_escape(hand_to_string(game.hands[player][i])) << "\"";
            }
            oss << "],\"weights\":[";
            for (std::size_t i = 0; i < game.hand_weights[player].size(); ++i) {
                if (i > 0) {
                    oss << ",";
                }
                oss << game.hand_weights[player][i];
            }
            oss << "],\"profile\":{";
            std::vector<std::size_t> p_nodes;
            for (std::size_t node_id = 0; node_id < n_nodes; ++node_id) {
                if (tree.nodes[node_id].player == player && !avg_strats[node_id].empty()) {
                    p_nodes.push_back(node_id);
                }
            }
            std::sort(p_nodes.begin(), p_nodes.end(), [&](std::size_t a, std::size_t b) {
                return keys[a] < keys[b];
            });
            for (std::size_t idx = 0; idx < p_nodes.size(); ++idx) {
                std::size_t node_id = p_nodes[idx];
                if (idx > 0) {
                    oss << ",";
                }
                int hand_count = static_cast<int>(game.hands[player].size());
                int action_count = tree.nodes[node_id].action_count;
                oss << "\"" << json_escape(keys[node_id]) << "\":{\"actions\":[";
                for (int a = 0; a < action_count; ++a) {
                    if (a > 0) {
                        oss << ",";
                    }
                    oss << "\"" << json_escape(tokens[node_id][a]) << "\"";
                }
                oss << "],\"strategy\":[";
                const std::vector<double> &flat = avg_strats[node_id];
                for (int h = 0; h < hand_count; ++h) {
                    if (h > 0) {
                        oss << ",";
                    }
                    oss << "[";
                    int offset = h * action_count;
                    for (int a = 0; a < action_count; ++a) {
                        if (a > 0) {
                            oss << ",";
                        }
                        oss << flat[static_cast<std::size_t>(offset + a)];
                    }
                    oss << "]";
                }
                oss << "]}";
            }
            oss << "}}";
        }
        oss << "],\"nodes\":[";
        std::vector<std::size_t> internal_ids;
        for (std::size_t node_id = 0; node_id < n_nodes; ++node_id) {
            if (tree.nodes[node_id].player >= 0) {
                internal_ids.push_back(node_id);
            }
        }
        std::sort(internal_ids.begin(), internal_ids.end(), [&](std::size_t a, std::size_t b) {
            if (depths[a] != depths[b]) {
                return depths[a] < depths[b];
            }
            return keys[a] < keys[b];
        });
        for (std::size_t i = 0; i < internal_ids.size(); ++i) {
            std::size_t node_id = internal_ids[i];
            const TreeNode &node = tree.nodes[node_id];
            if (i > 0) {
                oss << ",";
            }
            int pot = game.base_pot + node.contrib0 + node.contrib1;
            int player_contrib = (node.player == 0) ? node.contrib0 : node.contrib1;
            int to_call = std::max(node.contrib0, node.contrib1) - player_contrib;
            oss << "{\"key\":\"" << json_escape(keys[node_id]) << "\""
                << ",\"depth\":" << depths[node_id]
                << ",\"player\":" << node.player
                << ",\"pot\":" << pot
                << ",\"to_call\":" << to_call
                << ",\"actions\":[";
            for (int a = 0; a < node.action_count; ++a) {
                if (a > 0) {
                    oss << ",";
                }
                oss << "\"" << json_escape(tokens[node_id][a]) << "\"";
            }
            oss << "],\"children\":[";
            for (int a = 0; a < node.action_count; ++a) {
                if (a > 0) {
                    oss << ",";
                }
                int child_id = node.next[a];
                bool is_term = tree.nodes[child_id].player < 0;
                oss << "{\"token\":\"" << json_escape(tokens[node_id][a]) << "\""
                    << ",\"next_key\":\"" << json_escape(keys[child_id]) << "\""
                    << ",\"terminal\":" << (is_term ? "true" : "false") << "}";
            }
            oss << "],\"reach\":[";
            const std::vector<double> &rvec = node_reach[node_id];
            for (std::size_t h = 0; h < rvec.size(); ++h) {
                if (h > 0) {
                    oss << ",";
                }
                oss << rvec[h];
            }
            oss << "]}";
        }
        oss << "]}";
        g_response = oss.str();
        return g_response.c_str();
    } catch (const std::exception &ex) {
        return error_json(ex.what());
    }
}

WASM_EXPORT void wasm_free_session() {
    g_session.reset();
    g_response.clear();
}

}  // extern "C"
