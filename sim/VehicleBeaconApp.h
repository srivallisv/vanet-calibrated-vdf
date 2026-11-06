#pragma once

#include "veins/modules/application/ieee80211p/DemoBaseApplLayer.h"
#include "veins/modules/mobility/traci/TraCIMobility.h"
#include "BeaconMessage_m.h"
#include <fstream>
#include <string>

namespace vanet_c1c2 {

class VehicleBeaconApp : public veins::DemoBaseApplLayer {
protected:
    simtime_t nextBeaconTime;
    double beaconInterval;
    int seqNum;
    std::string physId;
    std::string logDir;
    static std::ofstream truePosLog;
    static bool logInitialized;
    static std::ofstream v2vLog;
    static bool v2vLogInitialized;
    static std::string activeLogDir;

    void initLogger();
    void logTruePosition(double t, const std::string& id, double x, double y, double speed, double heading);
    void logV2VReception(double t, const std::string& rxId, const std::string& txId, double dist, double rxPower);
    void sendBeacon();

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
