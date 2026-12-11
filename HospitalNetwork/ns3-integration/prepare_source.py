"""Generate the updated scenario from the preserved original; no model changes."""
from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'original-hospital-qos-sim.cc').read_text()
s=s.replace('#include <array>', '#include <array>\n#include <algorithm>\n#include <numeric>\n#include <vector>\n#include <sstream>\n#include <cmath>\n#include <sys/socket.h>\n#include <sys/un.h>\n#include <cstring>\n#include <unistd.h>')
s=s.replace('constexpr double kSimulationStopSeconds = 11.0;', 'double kSimulationStopSeconds = 61.0;')
s=s.replace('constexpr double kApplicationStopSeconds = 10.5;', 'double kApplicationStopSeconds = 60.5;')
s=s.replace('const std::array<std::string, kClasses> kNames', 'std::string g_scenario="original-udp";\nconst std::array<std::string, kClasses> kNames')
s=s.replace('MilliSeconds(25)', 'MilliSeconds(g_scenario=="hospital-phases"?5:25)')
s=s.replace('RunContext* g_context = nullptr;', 'RunContext* g_context = nullptr;\n#include "instrumentation.h"')
s=s.replace('    std::ofstream queueCsv;', '    AnimationInterface* animation = nullptr;\n    std::ofstream queueCsv;')
s=s.replace('    animation.UpdateNodeDescription(icu,', '    context.animation = &animation;\n    animation.UpdateNodeDescription(icu,')
s=s.replace('ctx.mode == "adaptive"', 'ctx.mode == "threshold-demo"')
s=s.replace('mode == "adaptive"', 'mode == "threshold-demo" || mode == "ml-adaptive"')
s=s.replace('adaptive-controller,queue', 'threshold-demo,queue')
s=s.replace('guest_q_packets\\n', 'guest_q_packets,queue_bytes,drops,icu_weight,lab_weight,guest_weight\\n')
s=s.replace("<< perClass[0] << ',' << perClass[1] << ',' << perClass[2] << '\\n';", "<< perClass[0] << ',' << perClass[1] << ',' << perClass[2] << ',' << ctx.qdisc->GetNBytes()+14*total << ',' << ctx.qdisc->GetStats().nTotalDroppedPackets << ',' << weights[0] << ',' << weights[1] << ',' << weights[2] << '\\n';\n    ctx.queueCsv.flush();")
s=s.replace('    RunContext context;', '''    g_icuSequence=g_lastSequence=g_windowHighest=g_sentBytes=g_labBytes=g_guestBytes=0;
    g_previousTransit=-1; g_jitter=g_jitterSum=0; g_delays.clear();
    g_telemetry.open(outputDir+"/telemetry.csv");
    g_telemetry << "time_s,bottleneckUtilization,icuDelayMeanMs,icuDelayP95Ms,icuJitterMs,icuLossRate,labThroughputMbps,guestThroughputMbps,queueBacklogBytes,icuPacketsReceived,icuPacketsExpected\\n";
    RunContext context;''')
s=s.replace('    InternetStackHelper internet;', '''    // MSS is recorded in the original experiment_11 iperf logs (tcp_mss_default).
    if(g_scenario=="hospital-phases") Config::SetDefault("ns3::TcpSocket::SegmentSize",UintegerValue(1448));
    InternetStackHelper internet;''')
s=s.replace('    AnimationInterface animation', '''    context.qdisc->TraceConnectWithoutContext("Dequeue",MakeCallback(&RootDequeue));
    labAccess.Get(1)->TraceConnectWithoutContext("PhyRxEnd",MakeCallback(&LabIngress));
    guestAccess.Get(1)->TraceConnectWithoutContext("PhyRxEnd",MakeCallback(&GuestIngress));
    AnimationInterface animation''')
s=s.replace('        ApplicationContainer apps = source.Install(sources[i]);', '''        if(i==0) source.SetAttribute("EnableSeqTsSizeHeader",BooleanValue(true));
        ApplicationContainer apps = source.Install(sources[i]);''')
s=s.replace('        PacketSinkHelper sink("ns3::UdpSocketFactory",', '''        const std::string protocol=(g_scenario=="hospital-phases" && i>0)?"ns3::TcpSocketFactory":"ns3::UdpSocketFactory";
        PacketSinkHelper sink(protocol,''')
s=s.replace('        OnOffHelper source("ns3::UdpSocketFactory",', '''        if(g_scenario=="hospital-phases" && i>0) {
            double duration=kApplicationStopSeconds-kApplicationStartSeconds;
            std::array<double,4> boundaries{0,duration*.2,duration*.65,duration};
            for(int phase=0;phase<3;phase++) {
                OnOffHelper tcp(protocol,InetSocketAddress(wanIfaces.GetAddress(1),ports[i]));
                std::string rate=phase==1?(i==1?"6Mbps":"20Mbps"):(i==1?"1Mbps":"2Mbps");
                tcp.SetAttribute("DataRate",DataRateValue(DataRate(rate)));
                tcp.SetAttribute("PacketSize",UintegerValue(1200));
                tcp.SetAttribute("Tos",UintegerValue(tos[i]));
                tcp.SetAttribute("OnTime",StringValue("ns3::ConstantRandomVariable[Constant=1]"));
                tcp.SetAttribute("OffTime",StringValue("ns3::ConstantRandomVariable[Constant=0]"));
                auto app=tcp.Install(sources[i]);
                app.Start(Seconds(kApplicationStartSeconds+boundaries[phase]));
                app.Stop(Seconds(kApplicationStartSeconds+boundaries[phase+1]));
            }
            continue;
        }
        OnOffHelper source("ns3::UdpSocketFactory",''')
s=s.replace('DataRate(rates[i])', 'DataRate(g_scenario=="hospital-phases" && i==0?"200kbps":rates[i])')
s=s.replace('source.SetAttribute("PacketSize", UintegerValue(kPacketBytes));','source.SetAttribute("PacketSize", UintegerValue(g_scenario=="hospital-phases" && i==0?200:kPacketBytes));')
s=s.replace('if (tuple.destinationPort == 5001)', 'if (tuple.sourcePort == 5002 || tuple.sourcePort == 5003) name = "TCP-ACK";\n        else if (tuple.destinationPort == 5001)')
s=s.replace('"BOTTLENECK | 10 Mbps | 25 ms | "+mode', '"BOTTLENECK | 10 Mbps | "+std::string(g_scenario=="hospital-phases"?"5 ms":"25 ms")+" | "+mode')
s=s.replace('    bottleneck.EnablePcap(outputDir + "/bottleneck", wan.Get(0), true);', '    bottleneck.EnablePcap(outputDir + "/bottleneck", wan.Get(0), true);\n    bottleneck.EnablePcap(outputDir + "/server", wan.Get(1), true);')
s=s.replace('        apps.Stop(Seconds(kApplicationStopSeconds));', '''        apps.Stop(Seconds(kApplicationStopSeconds));
        if(i==0) {
            sinks.Get(0)->TraceConnectWithoutContext("Rx",MakeCallback(&IcuRx));
        }''')
s=s.replace('    animation.EnablePacketMetadata(true);', '''    animation.UpdateNodeColor(icu,239,82,103);
    animation.UpdateNodeColor(lab,43,183,191);
    animation.UpdateNodeColor(guest,163,145,230);
    animation.UpdateNodeColor(router,245,172,66);
    animation.UpdateNodeColor(server,80,155,230);
    for(uint32_t i=0;i<5;i++) animation.UpdateNodeSize(i,i==3?10:7,i==3?10:7);
    animation.UpdateLinkDescription(3,4,"BOTTLENECK | 10 Mbps | 25 ms | "+mode);
    animation.UpdateNodeDescription(router,"BOTTLENECK / QoS router / "+mode);
    animation.SetMaxPktsPerTraceFile(1000000);
    animation.EnablePacketMetadata(true);''')
s=s.replace('    Simulator::Stop(Seconds(kSimulationStopSeconds));', '    Simulator::Schedule(Seconds(1), &SampleTelemetry);\n    Simulator::Stop(Seconds(kSimulationStopSeconds+0.000001));')
s=s.replace('    context.queueCsv.close();', '    g_telemetry.close();\n    context.queueCsv.close();')
s=s.replace('std::cout << "Running " << mode << " experiment: offered load 16 Mbps, bottleneck 10 Mbps\\n";', 'std::cout << "Running " << mode << " / " << g_scenario << "; bottleneck 10 Mbps\\n";')
s=s.replace('            << "Offered load: 16 Mbps total (ICU 6, Lab 5.5, Guest 4.5 Mbps)\\n"', '''            << "Scenario: " << g_scenario << '\\n'
            << (g_scenario=="original-udp"?"Offered load: UDP 16 Mbps total (6/5.5/4.5)\\n":"Offered load: ICU UDP 200 kbps; Lab TCP 1/6/1 Mbps; Guest TCP 2/20/2 Mbps; phases 20%/45%/35%\\n")''')
s=s.replace('            << "Bottleneck: 10 Mbps, 25 ms one-way link delay\\n"', '            << "Bottleneck: 10 Mbps, " << (g_scenario=="hospital-phases"?5:25) << " ms one-way link delay\\n"')
s=s.replace('baseline, static, adaptive, or all','baseline, static, threshold-demo, ml-adaptive, or all')
s=s.replace('    cmd.Parse(argc, argv);', '''    double duration=60;
    cmd.AddValue("duration", "Traffic duration in simulation seconds (>=15)",duration);
    cmd.AddValue("scenario", "original-udp or hospital-phases",g_scenario);
    cmd.AddValue("controllerSocket", "Local audited ML adapter socket (provided by runner)",g_controllerSocket);
    cmd.Parse(argc, argv);
    if(g_scenario!="original-udp" && g_scenario!="hospital-phases") { std::cerr<<"Unknown scenario\\n"; return 2; }
    if(duration<15 || duration>300) { std::cerr<<"duration must be 15..300\\n"; return 2; }
    if((mode=="ml-adaptive" || mode=="all") && g_controllerSocket.empty()) {
        std::cerr<<"Use scripts/run_demo.py for ML modes (audited predictor bridge required)\\n"; return 2;
    }
    kApplicationStopSeconds=kApplicationStartSeconds+duration;
    kSimulationStopSeconds=kApplicationStopSeconds+0.5;''')
s=s.replace('RunExperiment("adaptive", output + "/adaptive");','RunExperiment("threshold-demo", output + "/threshold-demo");\n        RunExperiment("ml-adaptive", output + "/ml-adaptive");')
s=s.replace('"BOTTLENECK | 10 Mbps | 25 ms | "+mode', '"10 Mbps / "+std::string(g_scenario=="hospital-phases"?"5 ms":"25 ms")')
(p/'hospital-qos-sim.cc').write_text(s)
