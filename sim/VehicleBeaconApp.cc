#include "VehicleBeaconApp.h"
#include "veins/modules/messages/BaseFrame1609_4_m.h"
#include "veins/modules/mobility/traci/TraCIConnection.h"
#include "veins/modules/phy/DeciderResult80211.h"
#include "veins/modules/utility/Consts80211p.h"
#include <iomanip>
#include <cmath>

namespace vanet_c1c2 {

Define_Module(VehicleBeaconApp);

std::ofstream VehicleBeaconApp::truePosLog;
bool VehicleBeaconApp::logInitialized = false;
std::ofstream VehicleBeaconApp::v2vLog;
bool VehicleBeaconApp::v2vLogInitialized = false;
std::ofstream VehicleBeaconApp::v2vSnapshotLog;
bool VehicleBeaconApp::v2vSnapshotLogInitialized = false;
std::string VehicleBeaconApp::activeLogDir = "";
unsigned long long VehicleBeaconApp::totalBeaconsSent = 0;
unsigned long long VehicleBeaconApp::totalV2VReceptions = 0;

VehicleBeaconApp::VehicleBeaconApp()
    : beaconTimer(nullptr)
    , snapshotTimer(nullptr)
    , beaconInterval(1.0)
    , v2vSnapshotPeriod(5.0)
    , logFullV2V(false)
    , seqNum(0)
    , hasPosition(false)
    , lastPosTime(0.0)
    , lastSpeed(0.0)
    , lastHeading(0.0)
{
}

VehicleBeaconApp::~VehicleBeaconApp()
{
    cancelAndDelete(beaconTimer);
    cancelAndDelete(snapshotTimer);
}

void VehicleBeaconApp::initialize(int stage)
{
    veins::DemoBaseApplLayer::initialize(stage);
    if (stage == 0) {
        beaconInterval = par("beaconInterval").doubleValue();
        v2vSnapshotPeriod = par("v2vSnapshotPeriod").doubleValue();
        logFullV2V = par("logFullV2V").boolValue();
        logDir = par("logDir").stdstringValue();
        hasPosition = false;
        lastPosTime = 0.0;
    }
    else if (stage == 1) {
        initLogger();
        beaconTimer = new cMessage("beaconTimer");
        snapshotTimer = new cMessage("snapshotTimer");

        // Independent beacon timer: random offset drawn uniformly from [0, 1) s
        double initialOffset = uniform(0.0, 1.0);
        scheduleAt(simTime() + initialOffset, beaconTimer);

        // Snapshot timer: scheduled every v2vSnapshotPeriod
        scheduleAt(simTime() + v2vSnapshotPeriod, snapshotTimer);
    }
}

void VehicleBeaconApp::initLogger()
{
    if (logInitialized && v2vLogInitialized && v2vSnapshotLogInitialized && activeLogDir == logDir && truePosLog.is_open() && v2vSnapshotLog.is_open()) return;

    if (truePosLog.is_open()) {
        truePosLog.flush();
        truePosLog.close();
    }
    if (v2vLog.is_open()) {
        v2vLog.flush();
        v2vLog.close();
    }
    if (v2vSnapshotLog.is_open()) {
        v2vSnapshotLog.flush();
        v2vSnapshotLog.close();
    }

    std::string tpPath = logDir + "/true_positions.csv";
    std::ifstream check(tpPath);
    bool needHeader = (!check.good() || check.peek() == std::ifstream::traits_type::eof());
    check.close();

    truePosLog.open(tpPath, std::ios::out | std::ios::app);
    if (needHeader && truePosLog.is_open()) {
        truePosLog << "t,pos_time,phys_id,seq_num,true_x,true_y,true_speed,true_heading\n";
        truePosLog.flush();
    }
    logInitialized = true;

    std::string snapPath = logDir + "/v2v_snapshots.csv";
    std::ifstream checkSnap(snapPath);
    bool needSnapHeader = (!checkSnap.good() || checkSnap.peek() == std::ifstream::traits_type::eof());
    checkSnap.close();

    v2vSnapshotLog.open(snapPath, std::ios::out | std::ios::app);
    if (needSnapHeader && v2vSnapshotLog.is_open()) {
        v2vSnapshotLog << "t,vehicle,neighbour,lq,rx_power_dbm,distance\n";
        v2vSnapshotLog.flush();
    }
    v2vSnapshotLogInitialized = true;

    if (logFullV2V) {
        std::string v2vPath = logDir + "/v2v_receptions.csv";
        std::ifstream checkV(v2vPath);
        bool needVHeader = (!checkV.good() || checkV.peek() == std::ifstream::traits_type::eof());
        checkV.close();

        v2vLog.open(v2vPath, std::ios::out | std::ios::app);
        if (needVHeader && v2vLog.is_open()) {
            v2vLog << "t,receiver_id,sender_id,distance,rx_power_dbm\n";
            v2vLog.flush();
        }
    }
    v2vLogInitialized = true;

    activeLogDir = logDir;
}

void VehicleBeaconApp::logTruePosition(double t, double posTime, const std::string& id, int seq, double x, double y, double speed, double heading)
{
    if (!truePosLog.is_open() || !logInitialized || activeLogDir != logDir) {
        initLogger();
    }
    if (truePosLog.is_open()) {
        truePosLog << std::fixed << std::setprecision(4)
                   << t << ","
                   << posTime << ","
                   << id << ","
                   << seq << ","
                   << x << ","
                   << y << ","
                   << speed << ","
                   << heading << "\n";
    }
}

void VehicleBeaconApp::logV2VSnapshot(double t, const std::string& vehId, const std::string& neighbourId, double lq, double rxPower, double dist)
{
    if (!v2vSnapshotLog.is_open() || !v2vSnapshotLogInitialized || activeLogDir != logDir) {
        initLogger();
    }
    if (v2vSnapshotLog.is_open()) {
        v2vSnapshotLog << std::fixed << std::setprecision(4)
                       << t << ","
                       << vehId << ","
                       << neighbourId << ","
                       << lq << ","
                       << rxPower << ","
                       << dist << "\n";
    }
}

void VehicleBeaconApp::logV2VReception(double t, const std::string& rxId, const std::string& txId, double dist, double rxPower)
{
    if (!v2vLog.is_open() || !v2vLogInitialized || activeLogDir != logDir) {
        initLogger();
    }
    if (v2vLog.is_open()) {
        v2vLog << std::fixed << std::setprecision(4)
               << t << ","
               << rxId << ","
               << txId << ","
               << dist << ","
               << rxPower << "\n";
    }
}

void VehicleBeaconApp::handlePositionUpdate(cObject* obj)
{
    veins::DemoBaseApplLayer::handlePositionUpdate(obj);

    lastPosTime = simTime();
    veins::Coord omnetPos = curPosition;
    veins::TraCIScenarioManager* manager = mobility ? mobility->getManager() : nullptr;
    veins::TraCIConnection* conn = manager ? manager->getConnection() : nullptr;
    if (conn != nullptr) {
        lastSumoPos = conn->omnet2traci(omnetPos);
    } else {
        lastSumoPos.x = omnetPos.x;
        lastSumoPos.y = omnetPos.y;
    }
    lastSpeed = curSpeed.length();
    double heading = mobility ? (mobility->getHeading().getRad() * 180.0 / M_PI) : 0.0;
    if (heading < 0.0) heading += 360.0;
    lastHeading = heading;
    hasPosition = true;
}

void VehicleBeaconApp::handleSelfMsg(cMessage* msg)
{
    if (msg == beaconTimer) {
        if (hasPosition && mobility != nullptr) {
            sendBeacon();
        }
        // Independent beacon timer: 1s + small random jitter (uniform 0 to 5 ms)
        double jitter = uniform(0.0, 0.005);
        scheduleAt(simTime() + beaconInterval + jitter, beaconTimer);
        return;
    }
    else if (msg == snapshotTimer) {
        writeV2VSnapshots();
        scheduleAt(simTime() + v2vSnapshotPeriod, snapshotTimer);
        return;
    }

    veins::DemoBaseApplLayer::handleSelfMsg(msg);
}

void VehicleBeaconApp::sendBeacon()
{
    if (mobility != nullptr && hasPosition) {
        physId = mobility->getExternalId();

        BeaconMessage* bmsg = new BeaconMessage("VANET_BEACON");
        bmsg->setIdentityId(physId.c_str());
        bmsg->setPhysId(physId.c_str());
        bmsg->setClaimedX(lastSumoPos.x);
        bmsg->setClaimedY(lastSumoPos.y);
        bmsg->setClaimedSpeed(lastSpeed);
        bmsg->setClaimedHeading(lastHeading);
        bmsg->setPosTime(lastPosTime.dbl());
        bmsg->setBeaconTime(simTime());
        bmsg->setSequenceNumber(seqNum++);

        veins::BaseFrame1609_4* frame = new veins::BaseFrame1609_4("BEACON_FRAME");
        frame->encapsulate(bmsg);
        populateWSM(frame, -1, seqNum);
        frame->setChannelNumber(static_cast<int>(veins::Channel::cch));
        sendDown(frame);

        totalBeaconsSent++;
        logTruePosition(simTime().dbl(), lastPosTime.dbl(), physId, seqNum - 1, lastSumoPos.x, lastSumoPos.y, lastSpeed, lastHeading);
    }
}

void VehicleBeaconApp::onWSM(veins::BaseFrame1609_4* frame)
{
    cPacket* enc = frame->getEncapsulatedPacket();
    BeaconMessage* bmsg = dynamic_cast<BeaconMessage*>(enc);
    if (bmsg != nullptr && mobility != nullptr) {
        std::string senderId = bmsg->getIdentityId();
        physId = mobility->getExternalId();
        if (senderId == physId) return;

        totalV2VReceptions++;

        double t = simTime().dbl();
        double senderX = bmsg->getClaimedX();
        double senderY = bmsg->getClaimedY();
        int bSeq = bmsg->getSequenceNumber();

        double dx = senderX - lastSumoPos.x;
        double dy = senderY - lastSumoPos.y;
        double dist = std::sqrt(dx * dx + dy * dy);

        double rxPower = -85.0;
        veins::DeciderResult80211* res = dynamic_cast<veins::DeciderResult80211*>(frame->getControlInfo());
        if (res != nullptr) {
            rxPower = res->getRecvPower_dBm();
        }

        // Update in-memory neighbour record (last 10 beacons)
        NeighbourRecord& rec = neighbourTable[senderId];
        if (rec.lastSeqNum >= 0 && bSeq > rec.lastSeqNum) {
            int missed = bSeq - rec.lastSeqNum - 1;
            if (missed > 10) missed = 10;
            for (int i = 0; i < missed; ++i) {
                rec.recentBeacons.push_back(false);
                if (rec.recentBeacons.size() > 10) rec.recentBeacons.pop_front();
            }
        }
        rec.recentBeacons.push_back(true);
        if (rec.recentBeacons.size() > 10) rec.recentBeacons.pop_front();
        rec.lastSeqNum = bSeq;
        rec.lastRxPower = rxPower;
        rec.lastDist = dist;
        rec.lastSeenTime = simTime();

        if (logFullV2V) {
            logV2VReception(t, physId, senderId, dist, rxPower);
        }
    }
}

void VehicleBeaconApp::writeV2VSnapshots()
{
    if (mobility == nullptr) return;
    physId = mobility->getExternalId();
    double t = simTime().dbl();

    for (auto it = neighbourTable.begin(); it != neighbourTable.end(); ) {
        // Prune stale neighbours not heard from in 30 seconds
        if (simTime() - it->second.lastSeenTime > 30.0) {
            it = neighbourTable.erase(it);
            continue;
        }

        const auto& rec = it->second;
        int rxCount = 0;
        for (bool b : rec.recentBeacons) {
            if (b) rxCount++;
        }
        double lq = rec.recentBeacons.empty() ? 0.0 : (static_cast<double>(rxCount) / rec.recentBeacons.size());

        logV2VSnapshot(t, physId, it->first, lq, rec.lastRxPower, rec.lastDist);
        ++it;
    }
}

void VehicleBeaconApp::finish()
{
    veins::DemoBaseApplLayer::finish();
    if (truePosLog.is_open()) {
        truePosLog.flush();
    }
    if (v2vLog.is_open()) {
        v2vLog.flush();
    }
    if (v2vSnapshotLog.is_open()) {
        v2vSnapshotLog.flush();
    }

    recordScalar("totalBeaconsSent", totalBeaconsSent);
    recordScalar("totalV2VReceptions", totalV2VReceptions);
    double avgReceivers = totalBeaconsSent > 0 ? (static_cast<double>(totalV2VReceptions) / totalBeaconsSent) : 0.0;
    recordScalar("avgReceiversPerBeacon", avgReceivers);

    std::string sumPath = logDir + "/v2v_summary.txt";
    std::ofstream sumFile(sumPath);
    if (sumFile.is_open()) {
        sumFile << "total_beacons_sent=" << totalBeaconsSent << "\n"
                << "total_v2v_receptions=" << totalV2VReceptions << "\n"
                << "avg_receivers_per_beacon=" << std::fixed << std::setprecision(4) << avgReceivers << "\n";
        sumFile.close();
    }
}

} // namespace vanet_c1c2
