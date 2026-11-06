#include "FogNode.h"
#include <iomanip>
#include <cmath>
#include <set>

namespace vanet_c1c2 {

Define_Module(FogNode);

FogNode::FogNode()
    : logInitialized(false)
{
}

FogNode::~FogNode()
{
    if (beaconLog.is_open()) beaconLog.close();
    if (lqLog.is_open()) lqLog.close();
}

void FogNode::initialize()
{
    logDir = par("logDir").stdstringValue();
    initLoggers();
}

void FogNode::initLoggers()
{
    if (logInitialized) return;

    std::string bPath = logDir + "/beacons.csv";
    std::ifstream checkB(bPath);
    bool needBHeader = (!checkB.good() || checkB.peek() == std::ifstream::traits_type::eof());
    checkB.close();

    beaconLog.open(bPath, std::ios::out | std::ios::app);
    if (needBHeader && beaconLog.is_open()) {
        beaconLog << "t,pos_time,identity_id,phys_id,seq_num,rsu_id,claimed_x,claimed_y,claimed_speed,claimed_heading,dist_to_rsu,rssi_dbm,beacon_interval,pos_jump,heading_change,neighbor_count,rsu_density,mean_area_speed\n";
    }

    std::string lPath = logDir + "/link_quality.csv";
    std::ifstream checkL(lPath);
    bool needLHeader = (!checkL.good() || checkL.peek() == std::ifstream::traits_type::eof());
    checkL.close();

    lqLog.open(lPath, std::ios::out | std::ios::app);
    if (needLHeader && lqLog.is_open()) {
        lqLog << "t,identity_id,rsu_id,rssi_dbm,lq_estimate\n";
    }

    logInitialized = true;
}

void FogNode::purgeOldRecords(double currentTime)
{
    double cutoff = currentTime - 1.0;
    for (auto& pair : rsuHistory) {
        while (!pair.second.empty() && pair.second.front().t < cutoff) {
            pair.second.pop_front();
        }
    }
}

void FogNode::handleMessage(cMessage* msg)
{
    BeaconEventMessage* evt = check_and_cast<BeaconEventMessage*>(msg);
    double t = evt->getReceptionTime().dbl();
    std::string id = evt->getIdentityId();
    std::string phys = evt->getPhysId();
    int rsu = evt->getRsuId();
    double x = evt->getClaimedX();
    double y = evt->getClaimedY();
    double speed = evt->getClaimedSpeed();
    double heading = evt->getClaimedHeading();
    double dist = evt->getDistToRsu();
    double rssi = evt->getRssiDbm();

    purgeOldRecords(t);

    // Compute rolling temporal features
    double bInterval = 1.0;
    double pJump = 0.0;
    double hChange = 0.0;

    auto it = idStates.find(id);
    if (it != idStates.end() && it->second.hasPrior) {
        bInterval = std::max(0.001, t - it->second.lastBeaconTime);
        double dx = x - it->second.lastX;
        double dy = y - it->second.lastY;
        pJump = std::sqrt(dx * dx + dy * dy);
        hChange = std::abs(heading - it->second.lastHeading);
        while (hChange > 180.0) hChange = std::abs(360.0 - hChange);
    }

    // Update identity state
    idStates[id] = {t, x, y, heading, true};

    // Calculate area density and speed
    auto& history = rsuHistory[rsu];
    std::set<std::string> distinctInRsu;
    int neighborCount = 0;
    double speedSum = 0.0;

    for (const auto& rec : history) {
        distinctInRsu.insert(rec.identityId);
        speedSum += rec.speed;
        double distSq = (rec.x - x) * (rec.x - x) + (rec.y - y) * (rec.y - y);
        if (distSq <= 300.0 * 300.0 && rec.identityId != id) {
            neighborCount++;
        }
    }

    // Add current beacon to history
    history.push_back({t, id, x, y, speed});
    distinctInRsu.insert(id);
    speedSum += speed;

    double rsuDensity = std::min(1.0, static_cast<double>(distinctInRsu.size()) / 300.0);
    double meanSpeed = distinctInRsu.empty() ? 0.0 : (speedSum / history.size());
    double meanAreaSpeed = std::min(1.0, meanSpeed / 13.9);

    // Compute empirical link quality [0, 1] from RSSI: -98 dBm (noise floor) to -65 dBm (strong)
    double lq = std::min(1.0, std::max(0.0, (rssi - (-98.0)) / ((-65.0) - (-98.0))));

    // Write to beacons.csv
    if (beaconLog.is_open()) {
        beaconLog << std::fixed << std::setprecision(4)
                  << t << ","
                  << evt->getPosTime() << ","
                  << id << ","
                  << phys << ","
                  << evt->getSequenceNumber() << ","
                  << rsu << ","
                  << x << ","
                  << y << ","
                  << speed << ","
                  << heading << ","
                  << dist << ","
                  << rssi << ","
                  << bInterval << ","
                  << pJump << ","
                  << hChange << ","
                  << neighborCount << ","
                  << rsuDensity << ","
                  << meanAreaSpeed << "\n";
    }

    // Write to link_quality.csv
    if (lqLog.is_open()) {
        lqLog << std::fixed << std::setprecision(4)
              << t << ","
              << id << ","
              << rsu << ","
              << rssi << ","
              << lq << "\n";
    }

    delete msg;
}

void FogNode::finish()
{
    if (beaconLog.is_open()) {
        beaconLog.flush();
        beaconLog.close();
    }
    if (lqLog.is_open()) {
        lqLog.flush();
        lqLog.close();
    }
}

} // namespace vanet_c1c2
