//
// VANET C1+C2 Project: VDF Puzzle Broadcast & Calibration Message
// Specification: Guide Steps 4 & 5
//

namespace vanet_c1c2;

packet VdfPuzzleMessage {
    int puzzleId;
    int rsuId;
    long rsuMacAddress = -1;
    simtime_t sendTime;
    int difficultyT;
    string challengeX;
    double rsuDensity;
    double meanSpeed;
    double threatLevel;
    bool isCalibration = false;
    int calibSeq = 0;
    long vehicleMacAddress = -1;
    string targetPhysId = "";
}
