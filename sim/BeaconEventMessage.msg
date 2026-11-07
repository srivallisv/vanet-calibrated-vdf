//
// VANET C1+C2 Project: Beacon Event Message (RSU -> FogNode over 2 ms wired link)
//

namespace vanet_c1c2;

packet BeaconEventMessage {
    string identityId;
    string physId;
    int rsuId;
    double claimedX;
    double claimedY;
    double claimedSpeed;
    double claimedHeading;
    double distToRsu;
    double rssiDbm;
    double posTime;
    int sequenceNumber;
    simtime_t receptionTime;
    long senderMacAddress = -1;
}
