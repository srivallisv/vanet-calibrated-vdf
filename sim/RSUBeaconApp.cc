#include "RSUBeaconApp.h"
#include "veins/modules/phy/DeciderResult80211.h"
#include <cmath>

namespace vanet_c1c2 {

Define_Module(RSUBeaconApp);

RSUBeaconApp::RSUBeaconApp()
    : rsuId(0)
    , rsuX(500.0)
    , rsuY(250.0)
    , rsuSeq(0)
{
}

RSUBeaconApp::~RSUBeaconApp()
{
    for (auto* m : pendingRepeatPuzzles) {
        if (m) cancelAndDelete(m);
    }
    pendingRepeatPuzzles.clear();
}

void RSUBeaconApp::initialize(int stage)
{
    veins::DemoBaseApplLayer::initialize(stage);
    if (stage == 0) {
        rsuId = par("rsuId").intValue();
        rsuX = par("rsuX").doubleValue();
        rsuY = par("rsuY").doubleValue();
    }
}

void RSUBeaconApp::handleMessage(cMessage* msg)
{
    if (msg->getArrivalGate() == gate("toFog$i")) {
        VdfPuzzleMessage* pmsg = dynamic_cast<VdfPuzzleMessage*>(msg);
        if (pmsg != nullptr) {
            if (pmsg->isCalibration()) {
                handleFogCalibPuzzle(pmsg);
            } else {
                handleFogPuzzle(pmsg);
            }
        } else {
            delete msg;
        }
    } else {
        veins::DemoBaseApplLayer::handleMessage(msg);
    }
}

void RSUBeaconApp::handleSelfMsg(cMessage* msg)
{
    if (msg->isSelfMessage() && std::string(msg->getName()) == "REPEAT_PUZZLE") {
        auto it = std::find(pendingRepeatPuzzles.begin(), pendingRepeatPuzzles.end(), msg);
        if (it != pendingRepeatPuzzles.end()) {
            pendingRepeatPuzzles.erase(it);
        }
        VdfPuzzleMessage* pmsg = static_cast<VdfPuzzleMessage*>(msg->getContextPointer());
        if (pmsg != nullptr) {
            veins::BaseFrame1609_4* frame = new veins::BaseFrame1609_4("VDF_PUZZLE_FRAME_REP");
            frame->encapsulate(pmsg);
            populateWSM(frame, veins::LAddress::L2BROADCAST(), rsuSeq++);
            frame->setChannelNumber(static_cast<int>(veins::Channel::cch));
            frame->setUserPriority(7);
            sendDown(frame);
        }
        delete msg;
        return;
    }
    veins::DemoBaseApplLayer::handleSelfMsg(msg);
}

void RSUBeaconApp::handleFogCalibPuzzle(VdfPuzzleMessage* pmsg)
{
    pmsg->setRsuMacAddress(myId);

    veins::BaseFrame1609_4* frame = new veins::BaseFrame1609_4("VDF_CALIB_PUZZLE_FRAME");
    frame->encapsulate(pmsg);
    // Unicast to vehicle MAC address with MAC ACKs
    populateWSM(frame, pmsg->getVehicleMacAddress(), rsuSeq++);
    frame->setChannelNumber(static_cast<int>(veins::Channel::cch));
    frame->setUserPriority(7);
    sendDown(frame);
}

void RSUBeaconApp::handleFogPuzzle(VdfPuzzleMessage* pmsg)
{
    pmsg->setRsuMacAddress(myId);

    // Initial broadcast frame
    veins::BaseFrame1609_4* frame = new veins::BaseFrame1609_4("VDF_PUZZLE_FRAME");
    frame->encapsulate(pmsg->dup());
    populateWSM(frame, veins::LAddress::L2BROADCAST(), rsuSeq++);
    frame->setChannelNumber(static_cast<int>(veins::Channel::cch));
    frame->setUserPriority(7);
    sendDown(frame);

    // Repetition 1 at +2 ms and Repetition 2 at +4 ms (before vehicles finish solving)
    // to provide triple broadcast redundancy against deep fading dips at 200-300m
    cMessage* repMsg1 = new cMessage("REPEAT_PUZZLE");
    repMsg1->setContextPointer(pmsg->dup());
    pendingRepeatPuzzles.push_back(repMsg1);
    scheduleAt(simTime() + 0.002, repMsg1);

    cMessage* repMsg2 = new cMessage("REPEAT_PUZZLE");
    repMsg2->setContextPointer(pmsg);
    pendingRepeatPuzzles.push_back(repMsg2);
    scheduleAt(simTime() + 0.004, repMsg2);
}

void RSUBeaconApp::onWSM(veins::BaseFrame1609_4* frame)
{
    cPacket* enc = frame->getEncapsulatedPacket();
    BeaconMessage* bmsg = dynamic_cast<BeaconMessage*>(enc);
    if (bmsg != nullptr) {
        // 1. Extract received power from DeciderResult
        double rssiDbm = -85.0;
        veins::DeciderResult80211* res = dynamic_cast<veins::DeciderResult80211*>(frame->getControlInfo());
        if (res != nullptr) {
            rssiDbm = res->getRecvPower_dBm();
        } else {
            // Analytical free-space fallback based on SUMO distance: Prx = Ptx + 20log10(lambda/(4*pi*d))
            double dx = bmsg->getClaimedX() - rsuX;
            double dy = bmsg->getClaimedY() - rsuY;
            double d = std::max(1.0, std::sqrt(dx * dx + dy * dy));
            rssiDbm = 13.0 - 47.8 - 20.0 * std::log10(d);
        }

        // 2. Compute distance strictly in the SUMO frame (Defect X1)
        double distToRsu = std::sqrt(std::pow(bmsg->getClaimedX() - rsuX, 2) + std::pow(bmsg->getClaimedY() - rsuY, 2));

        // 3. Forward event to FogNode via 2 ms wired channel
        BeaconEventMessage* evt = new BeaconEventMessage("BEACON_EVENT");
        evt->setIdentityId(bmsg->getIdentityId());
        evt->setPhysId(bmsg->getPhysId());
        evt->setRsuId(rsuId);
        evt->setClaimedX(bmsg->getClaimedX());
        evt->setClaimedY(bmsg->getClaimedY());
        evt->setClaimedSpeed(bmsg->getClaimedSpeed());
        evt->setClaimedHeading(bmsg->getClaimedHeading());
        evt->setDistToRsu(distToRsu);
        evt->setRssiDbm(rssiDbm);
        evt->setPosTime(bmsg->getPosTime());
        evt->setSequenceNumber(bmsg->getSequenceNumber());
        evt->setReceptionTime(simTime());
        evt->setSenderMacAddress(bmsg->getSenderMacAddress());

        send(evt, "toFog$o");
        return;
    }

    VdfAnswerMessage* amsg = dynamic_cast<VdfAnswerMessage*>(enc);
    if (amsg != nullptr) {
        double rssiDbm = -85.0;
        veins::DeciderResult80211* res = dynamic_cast<veins::DeciderResult80211*>(frame->getControlInfo());
        if (res != nullptr) {
            rssiDbm = res->getRecvPower_dBm();
        } else {
            double dx = amsg->getClaimedX() - rsuX;
            double dy = amsg->getClaimedY() - rsuY;
            double d = std::max(1.0, std::sqrt(dx * dx + dy * dy));
            rssiDbm = 13.0 - 47.8 - 20.0 * std::log10(d);
        }

        double distToRsu = std::sqrt(std::pow(amsg->getClaimedX() - rsuX, 2) + std::pow(amsg->getClaimedY() - rsuY, 2));

        VdfAnswerEventMessage* evt = new VdfAnswerEventMessage("VDF_ANSWER_EVENT");
        evt->setPuzzleId(amsg->getPuzzleId());
        evt->setRsuId(rsuId);
        evt->setRsuMacAddress(amsg->getRsuMacAddress());
        evt->setIdentityId(amsg->getIdentityId());
        evt->setPhysId(amsg->getPhysId());
        evt->setSendTime(amsg->getSendTime());
        evt->setDifficultyT(amsg->getDifficultyT());
        evt->setComputeTimeC(amsg->getComputeTimeC());
        evt->setKConc(amsg->getKConc());
        evt->setKappa(amsg->getKappa());
        evt->setLoadFactorU(amsg->getLoadFactorU());
        evt->setDeviceClass(amsg->getDeviceClass());
        evt->setTrueSpeedFactor(amsg->getTrueSpeedFactor());
        evt->setClaimedX(amsg->getClaimedX());
        evt->setClaimedY(amsg->getClaimedY());
        evt->setPosTime(amsg->getPosTime());
        evt->setDistToRsu(distToRsu);
        evt->setRssiDbm(rssiDbm);
        evt->setRsuReceptionTime(simTime());
        evt->setIsCalibration(amsg->isCalibration());
        evt->setCalibSeq(amsg->getCalibSeq());

        send(evt, "toFog$o");
        return;
    }
}

} // namespace vanet_c1c2
