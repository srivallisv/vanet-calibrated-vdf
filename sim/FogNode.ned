package vanet_c1c2;

simple FogNode
{
    parameters:
        string logDir = default("logs/current");
        int difficultyScale = default(10);
        double timeout @unit(s) = default(5.0s);
        double dMin = default(1.0);
        @class(FogNode);
        @display("i=device/server");
    gates:
        inout toRsu[3];
}
