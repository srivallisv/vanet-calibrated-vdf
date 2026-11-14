#pragma once

#include <string>
#include <cstdint>
#include <cmath>

namespace vanet_c1c2 {

/**
 * Deterministically compute dither offset d_i in [-ditherRange, +ditherRange]
 * derived from hash(puzzle_id, rsu_id, identity_id).
 * Uses 64-bit FNV-1a hash.
 */
inline double computeDitherOffset(int puzzleId, int rsuId, const std::string& identityId, double ditherRange = 0.20) {
    std::string key = std::to_string(puzzleId) + ":" + std::to_string(rsuId) + ":" + identityId;
    uint64_t hash = 14695981039346656037ULL; // FNV offset basis
    for (char c : key) {
        hash ^= static_cast<uint8_t>(c);
        hash *= 1099511628211ULL; // FNV prime
    }
    uint32_t rem = static_cast<uint32_t>(hash % 1000000ULL);
    double u = static_cast<double>(rem) / 1000000.0;
    return -ditherRange + (2.0 * ditherRange * u);
}

inline int computeDitheredDifficulty(int baseT, int puzzleId, int rsuId, const std::string& identityId, double ditherRange = 0.20) {
    double d_i = computeDitherOffset(puzzleId, rsuId, identityId, ditherRange);
    return static_cast<int>(std::round(static_cast<double>(baseT) * (1.0 + d_i)));
}

} // namespace vanet_c1c2

