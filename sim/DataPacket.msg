//
// VANET C1+C2 Project: multi-hop data packet (Guide Step 8)
// Broadcast frame with a designated next hop, so that the previous sender
// can overhear the forward (passive watchdog, Guide Step 8.5).
//

namespace vanet_c1c2;

packet DataPacket {
    long packetId;
    string srcIdentity;
    string dstIdentity;
    double dstX;            // destination position from the location service at creation (SUMO frame)
    double dstY;
    simtime_t createTime;
    int hopCount;           // number of transmissions so far (incl. this one)
    string senderIdentity;  // identity that transmitted this copy
    string nextHopIdentity; // designated next hop identity
}
