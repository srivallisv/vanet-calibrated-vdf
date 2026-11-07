//
// VANET C1+C2 Project: VDF Answer Event Message (RSU -> FogNode over 2 ms wired link)
// Specification: Guide Steps 4 & 5
//

namespace vanet_c1c2;

packet VdfAnswerEventMessage {
    int puzzleId;
    int rsuId;
    long rsuMacAddress = -1;
    string identityId;
    string physId;
    simtime_t sendTime;
    int difficultyT;
    double computeTimeC;
    int kConc;
    double kappa;
    double loadFactorU;
    string deviceClass;
    double trueSpeedFactor;
    double claimedX;
    double claimedY;
    double posTime;
    double distToRsu;
    double rssiDbm;
    simtime_t rsuReceptionTime;
    bool isCalibration = false;
    int calibSeq = 0;
}
