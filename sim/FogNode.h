#pragma once

#include <omnetpp.h>
#include "BeaconEventMessage_m.h"
#include "VdfPuzzleMessage_m.h"
#include "VdfAnswerEventMessage_m.h"
#include <fstream>
#include <string>
#include <map>
#include <vector>
#include <deque>
#include <set>

using namespace omnetpp;

namespace vanet_c1c2 {

struct IdentityState {
    int lastSeqNum;
    double lastBeaconTime;
    double lastPosTime;
    double lastX;
    double lastY;
    double lastSpeed;
    double lastHeading;
    double lastSpatialScore;
    bool hasPrior;
    double firstBeaconTime;
};

struct RsuBeaconEntry {
    double t;
    std::string identityId;
    std::string physId;
    double x;
    double y;
    double speed;
    double spatialScore;
    double distToRsu;
};

struct IdentityRosterInfo {
    std::string physId;
    std::string deviceClass = "H";
    double trueSpeedFactor = 1.0;
    int k = 1;
};

struct ActivePuzzle {
    int puzzleId;
    int rsuId;
    simtime_t sendTime;
    int difficultyT;
    double Dn;
    double Sn;
    double Ln;
    std::set<std::string> answeredIdentities;
};

class FogNode : public cSimpleModule {
protected:
    std::string logDir;
    std::string runId;
    std::ofstream beaconLog;
    std::ofstream lqLog;
    std::ofstream vdfLog;
    bool logInitialized;

    int difficultyScale;
    double timeoutDuration;
    double dMin;

    int nextPuzzleId;
    cMessage* rsuPuzzleTimers[3];
    std::map<int, cMessage*> timeoutTimers;
    std::map<int, ActivePuzzle> activePuzzles;

    std::map<std::string, IdentityState> idStates;
    std::map<int, std::deque<RsuBeaconEntry>> rsuBeacons;
    std::map<std::string, IdentityRosterInfo> roster;
    bool rosterLoaded;

    void initLoggers();
    void loadRoster();
    void purgeOldRecords(double currentTime);
    void issuePuzzleForRsu(int rsu);
    void handlePuzzleTimeout(int puzzleId);

public:
    FogNode();
    virtual ~FogNode();
    virtual void initialize() override;
    virtual void handleMessage(cMessage* msg) override;
    virtual void finish() override;
};

} // namespace vanet_c1c2
