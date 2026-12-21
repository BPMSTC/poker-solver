#pragma once

#include <array>
#include <string>
#include <vector>

struct SubgamePlayerConfig {
    std::vector<std::array<int, 2>> hands;
    std::vector<double> weights;
};

struct SubgameConfig {
    std::vector<int> board_cards;
    int pot = 1000;
    int stack = 9500;
    std::vector<double> bet_sizes{0.5, 1.0};
    std::vector<double> oop_first_bets;
    std::vector<double> ip_first_bets;
    std::vector<double> oop_first_raises;
    std::vector<double> ip_first_raises;
    std::vector<double> oop_next_raises;
    std::vector<double> ip_next_raises;
    bool include_all_in = true;
    int max_raises = 1000;
    std::array<SubgamePlayerConfig, 2> players;
};

SubgameConfig parse_subgame_config_json(const std::string &content);
SubgameConfig load_subgame_config(const std::string &path);
