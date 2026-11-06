package vanet_c1c2;

simple FogNode
{
    parameters:
        string logDir = default("logs/current");
        @class(FogNode);
        @display("i=device/server");
    gates:
        input fromRsu[3];
}
