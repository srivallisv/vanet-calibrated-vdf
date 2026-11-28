#pragma once

#include <omnetpp.h>
#include "BeaconEventMessage_m.h"
#include "VdfPuzzleMessage_m.h"
#include "VdfAnswerEventMessage_m.h"
#include "VdfDither.h"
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

struct VehicleProfile {
    std::string physId;
    double tCalibrated;
    double a_v;
    double r_v;
    double sigma_v;
    double sigma_rel;
    double s_hat;
    int profile_ok;
    int profile_drift;
    double err_v;
    std::string deviceClass;
    double trueSpeedFactor;
    int attempt;
    bool hasProfile;
};

struct CalibInterval {
    simtime_t start;
    simtime_t end;
};

struct CalibSession {
    std::string physId;
    int attempt; // 1 or 2
    bool isRecalibration;
    int currentPuzzleIndex; // 0 to 5
    std::vector<int> T_cal_values;
    std::vector<int> T_received;
    std::vector<double> Ta_received;
    simtime_t currentPuzzleSendTime;
    int currentPuzzleId;
    cMessage* timeoutTimer;
    int servingRsu;
    long vehicleMacAddress;
    std::string deviceClass;
    double trueSpeedFactor;
    simtime_t sessionStartTime;
    int msgCount;
    long byteCount;
};

struct VehicleContactInfo {
    long macAddress = -1;
    int lastRsu = 0;
    simtime_t lastSeen = 0.0;
    bool hasEverCalibrated = false;
    bool isCalibrating = false;
    bool needsRetry = false;
    simtime_t firstSeenTime = 0.0;
    simtime_t firstProfileTime = 0.0;
};

class FogNode : public cSimpleModule {
protected:
    std::string logDir;
    std::string runId;
    std::ofstream beaconLog;
    std::ofstream lqLog;
    std::ofstream vdfLog;
    std::ofstream profilesLog;
    std::ofstream calibDetailsLog;
    std::ofstream calibAnswersLog;
    bool logInitialized;

    int difficultyScale;
    double timeoutDuration;
    double dMin;
    double tRef;
    double recalibrationPeriod;
    double gammaP;
    double driftLimit;
    bool ditherEnabled;
    double ditherRange;
    int mCal;
    double sigmaFleet;

    int nextPuzzleId;
    cMessage* rsuPuzzleTimers[3];
    simtime_t lastRsuPuzzleSendTime[3];
    std::map<int, cMessage*> timeoutTimers;
    std::map<int, ActivePuzzle> activePuzzles;

    std::map<std::string, IdentityState> idStates;
    std::map<int, std::deque<RsuBeaconEntry>> rsuBeacons;
    std::map<std::string, IdentityRosterInfo> roster;
    bool rosterLoaded;

    std::map<std::string, VehicleProfile> profiles;
    std::map<std::string, VehicleContactInfo> contacts;
    std::map<std::string, CalibSession> activeSessions;
    std::map<std::string, std::vector<CalibInterval>> calibHistory;
    std::map<int, std::string> calibPuzzleToVeh;
    std::map<std::string, cMessage*> recalibTimers;
    std::set<std::string> permanentlyFailedProfiles;

    void initLoggers();
    void loadRoster();
    void purgeOldRecords(double currentTime);
    void issuePuzzleForRsu(int rsu);
    void handlePuzzleTimeout(int puzzleId);

    void startCalibrationSession(const std::string& physId, int attempt, bool isRecalib);
    void sendNextCalibrationPuzzle(const std::string& physId);
    void finishCalibrationSession(const std::string& physId, bool allAnswersReceived);
    void logProfileRow(const VehicleProfile& p);
    void logCalibDetails(const std::string& physId, int attempt, bool isRecalib, simtime_t tStart, simtime_t tEnd, int nMsgs, long nBytes, bool ok);

public:
    FogNode();
    virtual ~FogNode();
    virtual void initialize() override;
    virtual void handleMessage(cMessage* msg) override;
    virtual void finish() override;
};

} // namespace vanet_c1c2
