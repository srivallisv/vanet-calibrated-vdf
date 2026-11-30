#pragma once

#include "veins/modules/application/ieee80211p/DemoBaseApplLayer.h"
#include "veins/modules/mobility/traci/TraCIMobility.h"
#include "BeaconMessage_m.h"
#include "VdfPuzzleMessage_m.h"
#include "VdfAnswerMessage_m.h"
#include "DataPacket_m.h"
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
    simtime_t firstSeenTime = 0.0;
    simtime_t lastSeenTime = 0.0;
    double lastX = 0.0;   // last claimed position (SUMO frame), used by greedy forwarding (Step 8)
    double lastY = 0.0;
    std::deque<bool> recentBeacons; // max 10 entries (seqgap mode)
    std::deque<simtime_t> rxTimestamps; // timestamps of beacons received in last 10s (time_window mode)
};

struct VehicleAttackConfig {
    int k = 1;
    std::string scenario = "S0";
    double p = 0.0;
    std::vector<std::string> identities;
    std::string deviceClass = "H";
    double trueSpeedFactor = 1.0;
    int cores = 4;
    double sandbagFactor = 1.0;
};

// Step 8: global registry used only as an ideal location service (destination choice and
// destination position at packet creation) and as ground truth for packet outcomes.
struct VehRegistryEntry {
    double x = 0.0;
    double y = 0.0;
    std::string primaryIdentity;
};

struct PacketState {
    std::string srcIdentity, srcPhys, dstIdentity, dstPhys;
    double tCreate = 0.0;
    std::string outcome;        // delivered | dropped_intentional | no_route | hop_cap | (set at end) lost_channel | in_flight
    int hops = 0;
    double tEnd = -1.0;
    std::string dropperPhys, dropperIdentity, lastHolderIdentity;
    bool awaitingRx = false;    // last transmission not (yet) received by its designated next hop
    double lastTxTime = 0.0;
};

struct PendingObservation {
    long packetId = 0;
    std::string senderIdentity;
    std::string nextHop;
    double tSent = 0.0;
    double lq = 0.0;
    int hopIndex = 0;
    cMessage* timer = nullptr;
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
    int mCal;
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

    // ---- Step 8: data traffic, greedy forwarding, black-hole dropping, overhearing ----
    bool dataEnabled = true;
    double dataInterval = 2.0;
    int dataSizeBytes = 512;
    double destChangeInterval = 30.0;
    double destMinDistance = 300.0;
    double tauFw = 0.3;
    int hopCap = 15;
    double dataStartDelay = 10.0;
    double neighbourFreshness = 3.0;
    int dataUserPriority = 1;
    std::string lqMode = "time_window";
    cMessage* dataTimer = nullptr;
    std::string currentDstPhys;
    double dstChosenTime = -1e9;
    std::map<long, PendingObservation> pendingObs;

    static std::map<std::string, VehRegistryEntry> vehRegistry;
    static std::map<long, PacketState> packetStates;
    static long nextPacketId;
    static std::ofstream hopsLog;
    static std::ofstream rxActionsLog;
    static bool dataLogsInitialized;
    static bool packetsWritten;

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
    void initDataLogs();
    bool ownsIdentity(const std::string& id) const;
    double neighbourLq(const std::string& id) const;
    void generateDataPacket();
    void forwardPacket(DataPacket* pkt, const std::string& holderIdentity);
    void handleDataPacket(DataPacket* pkt);
    void logHop(const PendingObservation& o, int forwarded, int isDest, double tObserved);

public:
    static void writePacketOutcomes();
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
