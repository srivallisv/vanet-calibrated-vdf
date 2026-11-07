//
// VANET C1+C2 Project: Beacon Message Definition
// Specification: Guide Step 1, Prompt Section 5A.2
//

import veins.base.utils.Coord;

namespace vanet_c1c2;

packet BeaconMessage {
    string identityId;
    string physId;
    double claimedX;
    double claimedY;
    double claimedSpeed;
    double claimedHeading;
    double posTime;
    simtime_t beaconTime;
    int sequenceNumber;
    long senderMacAddress = -1;
}
