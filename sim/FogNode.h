#pragma once

#include <omnetpp.h>
#include "BeaconEventMessage_m.h"
#include <fstream>
#include <string>
#include <map>
#include <vector>
#include <deque>

using namespace omnetpp;

namespace vanet_c1c2 {

struct IdentityState {
    double lastBeaconTime;
    double lastX;
    double lastY;
    double lastHeading;
    bool hasPrior;
};

struct AreaBeaconRecord {
    double t;
    std::string identityId;
    double x;
    double y;
    double speed;
};

class FogNode : public cSimpleModule {
protected:
    std::string logDir;
    std::ofstream beaconLog;
    std::ofstream lqLog;
    bool logInitialized;

    std::map<std::string, IdentityState> idStates;
    // Area records per RSU ID (0, 1, 2)
    std::map<int, std::deque<AreaBeaconRecord>> rsuHistory;

    void initLoggers();
    void purgeOldRecords(double currentTime);

public:
    FogNode();
    virtual ~FogNode();
    virtual void initialize() override;
    virtual void handleMessage(cMessage* msg) override;
    virtual void finish() override;
};

} // namespace vanet_c1c2
