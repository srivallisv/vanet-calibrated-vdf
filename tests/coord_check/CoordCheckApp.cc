#include "veins/modules/application/traci/TraCIDemo11p.h"
#include "veins/modules/mobility/traci/TraCIMobility.h"
#include "veins/modules/mobility/traci/TraCIScenarioManager.h"
#include "veins/modules/mobility/traci/TraCIConstants.h"
#include <iostream>
#include <iomanip>
#include <fstream>
#include <cmath>

namespace coord_test {

class CoordCheckApp : public veins::TraCIDemo11p {
protected:
    virtual void handlePositionUpdate(cObject* obj) override {
        veins::TraCIDemo11p::handlePositionUpdate(obj);
        static bool recorded = false;
        if (!recorded && simTime() >= 5.0) {
            recorded = true;
            veins::TraCIMobility* mobility = veins::TraCIMobilityAccess().get(getParentModule());
            std::string vehId = mobility->getExternalId();

            // 1. OMNeT++ position
            veins::Coord omnetPos = mobility->getPositionAt(simTime());

            // 2. Query SUMO position through TraCI directly
            veins::TraCIScenarioManager* manager = mobility->getManager();
            veins::TraCIConnection* conn = manager->getConnection();

            veins::TraCIBuffer buf = conn->query(veins::TraCIConstants::CMD_GET_VEHICLE_VARIABLE, veins::TraCIBuffer() << static_cast<uint8_t>(veins::TraCIConstants::VAR_POSITION) << vehId);
            uint8_t cmdLength; buf >> cmdLength;
            uint8_t cmdId; buf >> cmdId;
            uint8_t varId; buf >> varId;
            std::string id; buf >> id;
            uint8_t type; buf >> type;
            double sumo_x = 0, sumo_y = 0;
            buf >> sumo_x >> sumo_y;

            // 3. Convert with Veins' own conversion
            veins::TraCICoord sumoConverted = conn->omnet2traci(omnetPos);
            double diff = std::sqrt(std::pow(sumoConverted.x - sumo_x, 2) + std::pow(sumoConverted.y - sumo_y, 2));

            std::ofstream out("D:/VANET_Journal/logs/install/coord_check.txt");
            out << std::fixed << std::setprecision(4);
            out << "VEHICLE_ID: " << vehId << "\n";
            out << "TIME: " << simTime().dbl() << "\n";
            out << "SUMO_POS: " << sumo_x << " " << sumo_y << "\n";
            out << "OMNET_POS: " << omnetPos.x << " " << omnetPos.y << "\n";
            out << "CONVERTED_POS: " << sumoConverted.x << " " << sumoConverted.y << "\n";
            out << "DIFF_M: " << diff << "\n";
            out.close();

            std::cout << "\n========================================\n"
                      << "=== COORDINATE SANITY CHECK (TEST 6) ===\n"
                      << "Vehicle ID: " << vehId << "\n"
                      << "Simulation Time: " << simTime().dbl() << " s\n"
                      << std::fixed << std::setprecision(4)
                      << "SUMO Position (TraCI): (" << sumo_x << ", " << sumo_y << ")\n"
                      << "OMNeT++ Position: (" << omnetPos.x << ", " << omnetPos.y << ")\n"
                      << "Converted Position (omnet2traci): (" << sumoConverted.x << ", " << sumoConverted.y << ")\n"
                      << "Difference in metres: " << diff << " m\n"
                      << "Result: " << (diff < 1.0 ? "PASS (diff < 1.0 m)" : "FAIL (diff >= 1.0 m)") << "\n"
                      << "========================================\n" << std::endl;
        }
    }
};

Define_Module(CoordCheckApp);

} // namespace coord_test
