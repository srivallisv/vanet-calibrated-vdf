package vanet_c1c2;

import org.car2x.veins.base.modules.*;
import org.car2x.veins.modules.nic.Nic80211p;

module VanetRSU
{
    parameters:
        string applType = default("vanet_c1c2.RSUBeaconApp");
        string nicType = default("Nic80211p");
    gates:
        input veinsradioIn;
        output toFog;
    submodules:
        appl: <applType> like org.car2x.veins.base.modules.IBaseApplLayer {
            parameters:
                @display("p=60,50");
        }
        nic: <nicType> like org.car2x.veins.modules.nic.INic80211p {
            parameters:
                @display("p=60,166");
        }
        mobility: org.car2x.veins.base.modules.BaseMobility {
            parameters:
                @display("p=130,172;i=block/cogwheel");
        }
    connections:
        nic.upperLayerOut --> appl.lowerLayerIn;
        nic.upperControlOut --> appl.lowerControlIn;
        appl.lowerLayerOut --> nic.upperLayerIn;
        appl.lowerControlOut --> nic.upperControlIn;
        veinsradioIn --> nic.radioIn;
        appl.toFog --> toFog;
}

