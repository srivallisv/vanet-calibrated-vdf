//
// VANET C1+C2 Project: VDF Puzzle Broadcast Message
// Specification: Guide Step 4, Equation E1-E3
//

namespace vanet_c1c2;

packet VdfPuzzleMessage {
    int puzzleId;
    int rsuId;
    int rsuMacAddress;
    simtime_t sendTime;
    int difficultyT;
    string challengeX;
    double rsuDensity;
    double meanSpeed;
    double threatLevel;
}

