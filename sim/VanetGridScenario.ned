package vanet_c1c2;

import org.car2x.veins.nodes.Scenario;

channel WiredLink extends ned.DatarateChannel {
    delay = 2ms;
    datarate = 100Mbps;
}

network VanetGridScenario extends Scenario
{
    submodules:
        rsu[3]: VanetRSU {
            @display("p=150,140;i=veins/sign/yellowdiamond;is=vs");
        }
        fog: FogNode {
            @display("p=300,140;i=device/server");
        }
    connections:
        rsu[0].toFog <--> WiredLink <--> fog.toRsu[0];
        rsu[1].toFog <--> WiredLink <--> fog.toRsu[1];
        rsu[2].toFog <--> WiredLink <--> fog.toRsu[2];
}

