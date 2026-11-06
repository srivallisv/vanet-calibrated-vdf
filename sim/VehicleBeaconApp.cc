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
std::string VehicleBeaconApp::activeLogDir = "";

VehicleBeaconApp::VehicleBeaconApp()
    : nextBeaconTime(0.0)
    , beaconInterval(1.0)
    , seqNum(0)
{
}

VehicleBeaconApp::~VehicleBeaconApp()
{
}

void VehicleBeaconApp::initialize(int stage)
{
    veins::DemoBaseApplLayer::initialize(stage);
    if (stage == 0) {
        beaconInterval = par("beaconInterval").doubleValue();
        logDir = par("logDir").stdstringValue();
        nextBeaconTime = 0.0;
    }
    else if (stage == 1) {
        initLogger();
        // First beacon emitted on first position update after insertion
        nextBeaconTime = simTime();
    }
}

void VehicleBeaconApp::initLogger()
{
    if (logInitialized && v2vLogInitialized && activeLogDir == logDir && truePosLog.is_open() && v2vLog.is_open()) return;

    if (truePosLog.is_open()) {
        truePosLog.flush();
        truePosLog.close();
    }
    if (v2vLog.is_open()) {
        v2vLog.flush();
        v2vLog.close();
    }

    std::string tpPath = logDir + "/true_positions.csv";
    std::ifstream check(tpPath);
    bool needHeader = (!check.good() || check.peek() == std::ifstream::traits_type::eof());
    check.close();

    truePosLog.open(tpPath, std::ios::out | std::ios::app);
    if (needHeader && truePosLog.is_open()) {
        truePosLog << "t,phys_id,true_x,true_y,true_speed,true_heading\n";
        truePosLog.flush();
    }
    logInitialized = true;

    std::string v2vPath = logDir + "/v2v_receptions.csv";
    std::ifstream checkV(v2vPath);
    bool needVHeader = (!checkV.good() || checkV.peek() == std::ifstream::traits_type::eof());
    checkV.close();

    v2vLog.open(v2vPath, std::ios::out | std::ios::app);
    if (needVHeader && v2vLog.is_open()) {
        v2vLog << "t,receiver_id,sender_id,distance,rx_power_dbm\n";
        v2vLog.flush();
    }
    v2vLogInitialized = true;

    activeLogDir = logDir;
}

void VehicleBeaconApp::logTruePosition(double t, const std::string& id, double x, double y, double speed, double heading)
{
    if (!truePosLog.is_open() || !logInitialized || activeLogDir != logDir) {
        initLogger();
    }
    if (truePosLog.is_open()) {
        truePosLog << std::fixed << std::setprecision(4)
                   << t << ","
                   << id << ","
                   << x << ","
                   << y << ","
                   << speed << ","
                   << heading << "\n";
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

    // Beacons are emitted on exact position update events to ensure perfect synchronization with SUMO
    if (simTime() >= nextBeaconTime - 1e-6) {
        sendBeacon();
        nextBeaconTime = simTime() + beaconInterval;
    }
}

void VehicleBeaconApp::sendBeacon()
{
    if (mobility != nullptr) {
        physId = mobility->getExternalId();

        // 1. Get position in OMNeT++ frame and convert to SUMO frame (Defect X1)
        veins::Coord omnetPos = curPosition;
        veins::TraCIScenarioManager* manager = mobility->getManager();
        veins::TraCIConnection* conn = manager ? manager->getConnection() : nullptr;
        veins::TraCICoord sumoPos;
        if (conn != nullptr) {
            sumoPos = conn->omnet2traci(omnetPos);
        } else {
            sumoPos.x = omnetPos.x;
            sumoPos.y = omnetPos.y;
        }

        double speed = curSpeed.length();
        double heading = mobility->getHeading().getRad() * 180.0 / M_PI;
        if (heading < 0.0) heading += 360.0;

        // 2. Broadcast IEEE 802.11p beacon
        BeaconMessage* bmsg = new BeaconMessage("VANET_BEACON");
        bmsg->setIdentityId(physId.c_str());
        bmsg->setPhysId(physId.c_str());
        bmsg->setClaimedX(sumoPos.x);
        bmsg->setClaimedY(sumoPos.y);
        bmsg->setClaimedSpeed(speed);
        bmsg->setClaimedHeading(heading);
        bmsg->setBeaconTime(simTime());
        bmsg->setSequenceNumber(seqNum++);

        veins::BaseFrame1609_4* frame = new veins::BaseFrame1609_4("BEACON_FRAME");
        frame->encapsulate(bmsg);
        populateWSM(frame, -1, seqNum);
        // Explicitly force CCH channel without switching (all beacons on CCH)
        frame->setChannelNumber(static_cast<int>(veins::Channel::cch));
        sendDown(frame);

        // 3. Log ground truth position
        logTruePosition(simTime().dbl(), physId, sumoPos.x, sumoPos.y, speed, heading);
    }
}

void VehicleBeaconApp::handleSelfMsg(cMessage* msg)
{
    veins::DemoBaseApplLayer::handleSelfMsg(msg);
}

void VehicleBeaconApp::onWSM(veins::BaseFrame1609_4* frame)
{
    cPacket* enc = frame->getEncapsulatedPacket();
    BeaconMessage* bmsg = dynamic_cast<BeaconMessage*>(enc);
    if (bmsg != nullptr && mobility != nullptr) {
        std::string senderId = bmsg->getIdentityId();
        physId = mobility->getExternalId();
        if (senderId == physId) return;

        double t = simTime().dbl();
        double senderX = bmsg->getClaimedX();
        double senderY = bmsg->getClaimedY();

        veins::Coord omnetPos = curPosition;
        veins::TraCIScenarioManager* manager = mobility->getManager();
        veins::TraCIConnection* conn = manager ? manager->getConnection() : nullptr;
        veins::TraCICoord sumoPos;
        if (conn != nullptr) {
            sumoPos = conn->omnet2traci(omnetPos);
        } else {
            sumoPos.x = omnetPos.x;
            sumoPos.y = omnetPos.y;
        }

        double dx = senderX - sumoPos.x;
        double dy = senderY - sumoPos.y;
        double dist = std::sqrt(dx * dx + dy * dy);

        double rxPower = -85.0;
        veins::DeciderResult80211* res = dynamic_cast<veins::DeciderResult80211*>(frame->getControlInfo());
        if (res != nullptr) {
            rxPower = res->getRecvPower_dBm();
        }

        logV2VReception(t, physId, senderId, dist, rxPower);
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
}

} // namespace vanet_c1c2
