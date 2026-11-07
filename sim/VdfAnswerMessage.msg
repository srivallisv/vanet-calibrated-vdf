//
// VANET C1+C2 Project: VDF Answer Message (Vehicle -> RSU via 802.11p unicast with ACKs)
// Specification: Guide Steps 4 & 5
//

namespace vanet_c1c2;

packet VdfAnswerMessage {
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
    bool isCalibration = false;
    int calibSeq = 0;
}
