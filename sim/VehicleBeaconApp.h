#pragma once

#include "veins/modules/application/ieee80211p/DemoBaseApplLayer.h"
#include "veins/modules/mobility/traci/TraCIMobility.h"
#include "BeaconMessage_m.h"
#include "VdfPuzzleMessage_m.h"
#include "VdfAnswerMessage_m.h"
#include "VdfDither.h"
#include <deque>
#include <map>
#include <set>
#include <vector>
#include <fstream>
#include <string>

namespace vanet_c1c2 {

struct NeighbourRecord {
    int lastSeqNum = -1;
    double lastRxPower = -100.0;
    double lastDist = 0.0;
    simtime_t lastSeenTime = 0.0;
    std::deque<bool> recentBeacons; // max 10 entries (true = received, false = missed)
};

struct VehicleAttackConfig {
    int k = 1;
    std::string scenario = "S0";
    double p = 0.0;
    std::vector<std::string> identities;
    std::string deviceClass = "H";
    double trueSpeedFactor = 1.0;
    int cores = 4;
};

class VehicleBeaconApp : public veins::DemoBaseApplLayer {
protected:
    cMessage* beaconTimer = nullptr;
    cMessage* snapshotTimer = nullptr;
    cMessage* calibSafetyTimer = nullptr;
    std::vector<cMessage*> pendingDelayedBeacons;
    std::vector<cMessage*> pendingDelayedAnswers;

    double beaconInterval;
    double v2vSnapshotPeriod;
    bool logFullV2V;
    int wsmSerial;
    std::map<std::string, int> identitySeqNum;
    std::string physId;
    std::string logDir;
    double tRef;
    double sigmaL;
    bool ditherEnabled;
    double ditherRange;

    bool hasPosition;
    simtime_t lastPosTime;
    veins::TraCICoord lastSumoPos;
    double lastSpeed;
    double lastHeading;

    struct SybilOffsetState {
        double dx = 0.0;
        double dy = 0.0;
        bool initialized = false;
    };
    std::map<int, SybilOffsetState> sybilOffsets;
    double sigmaStep;

    bool attackConfigLoaded;
    VehicleAttackConfig attackConfig;
    std::map<std::string, NeighbourRecord> neighbourTable;
    std::set<int> solvedPuzzles;
    std::map<int, int> activeRsuPuzzles;
    bool isCalibrating;
    bool isCalibrated;

    static std::map<std::string, VehicleAttackConfig> attackerConfigs;
    static bool attackerConfigsLoaded;
    static std::ofstream truePosLog;
    static bool logInitialized;
    static std::ofstream v2vLog;
    static bool v2vLogInitialized;
    static std::ofstream v2vSnapshotLog;
    static bool v2vSnapshotLogInitialized;
    static std::string activeLogDir;
    static unsigned long long totalBeaconsSent;
    static unsigned long long totalV2VReceptions;

    void initLogger();
    void ensureAttackConfig();
    void logTruePosition(double t, double posTime, const std::string& id, int seq, double x, double y, double speed, double heading);
    void logV2VReception(double t, const std::string& rxId, const std::string& txId, double dist, double rxPower);
    void logV2VSnapshot(double t, const std::string& vehId, const std::string& neighbourId, double lq, double rxPower, double dist);
    void writeV2VSnapshots();
    void sendBeacon();
    void transmitBeacon(const std::string& identityId, double x, double y, double speed, double heading, double posTime);
    void solveVdfPuzzle(VdfPuzzleMessage* pmsg);
    void solveVdfCalibPuzzle(VdfPuzzleMessage* pmsg);
    void transmitVdfAnswer(VdfAnswerMessage* ans);

public:
    VehicleBeaconApp();
    virtual ~VehicleBeaconApp();
    virtual void initialize(int stage) override;
    virtual void finish() override;

protected:
    virtual void handlePositionUpdate(cObject* obj) override;
    virtual void handleSelfMsg(cMessage* msg) override;
    virtual void onWSM(veins::BaseFrame1609_4* frame) override;
};

} // namespace vanet_c1c2
