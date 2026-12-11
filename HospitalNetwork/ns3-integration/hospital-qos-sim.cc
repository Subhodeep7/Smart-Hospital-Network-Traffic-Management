#include "ns3/animation-interface.h"
#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/internet-module.h"
#include "ns3/ipv4-flow-classifier.h"
#include "ns3/ipv4-queue-disc-item.h"
#include "ns3/mobility-module.h"
#include "ns3/point-to-point-module.h"
#include "ns3/traffic-control-module.h"

#include <array>
#include <algorithm>
#include <numeric>
#include <vector>
#include <sstream>
#include <cmath>
#include <sys/socket.h>
#include <sys/un.h>
#include <cstring>
#include <unistd.h>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>

using namespace ns3;

namespace {

constexpr uint32_t kClasses = 3;
constexpr uint32_t kPacketBytes = 1200;
constexpr uint32_t kQuantumBytes = 1500;
constexpr uint32_t kQueueLimitPackets = 120;
double kSimulationStopSeconds = 61.0;
constexpr double kApplicationStartSeconds = 0.5;
double kApplicationStopSeconds = 60.5;

std::string g_scenario="original-udp";
const std::array<std::string, kClasses> kNames{"ICU", "Lab", "Guest"};

class HospitalWrrQueueDisc : public QueueDisc {
  public:
    static TypeId GetTypeId() {
        static TypeId tid = TypeId("ns3::HospitalWrrQueueDisc")
            .SetParent<QueueDisc>()
            .SetGroupName("TrafficControl")
            .AddConstructor<HospitalWrrQueueDisc>()
            .AddAttribute("MaxSize", "Shared maximum size across all hospital classes",
                QueueSizeValue(QueueSize("120p")),
                MakeQueueSizeAccessor(&QueueDisc::SetMaxSize, &QueueDisc::GetMaxSize),
                MakeQueueSizeChecker());
        return tid;
    }

    HospitalWrrQueueDisc()
        : QueueDisc(QueueDiscSizePolicy::MULTIPLE_QUEUES, QueueSizeUnit::PACKETS) {}

    void SetWeights(const std::array<uint32_t, kClasses>& weights) {
        m_weights = weights;
        m_deficit.fill(0);
        m_quantumAdded = false;
    }

    const std::array<uint32_t, kClasses>& GetWeights() const { return m_weights; }

    std::array<uint32_t, kClasses> GetClassQueuePackets() const {
        std::array<uint32_t, kClasses> result{};
        for (uint32_t i = 0; i < kClasses; ++i) {
            result[i] = GetInternalQueue(i)->GetNPackets();
        }
        return result;
    }

  private:
    bool DoEnqueue(Ptr<QueueDiscItem> item) override {
        if (GetCurrentSize() + item > GetMaxSize()) {
            DropBeforeEnqueue(item, "Shared hospital queue limit exceeded");
            return false;
        }
        return GetInternalQueue(ClassifyHospitalTraffic(item))->Enqueue(item);
    }

    Ptr<QueueDiscItem> DoDequeue() override {
        if (GetNPackets() == 0) {
            return nullptr;
        }

        // Deficit round robin: each visit adds weight * 1500 bytes of credit.
        // A class may transmit as many whole packets as its byte credit allows.
        for (uint32_t guard = 0; guard < 10000; ++guard) {
            auto queue = GetInternalQueue(m_currentClass);
            if (queue->IsEmpty()) {
                m_deficit[m_currentClass] = 0;
                AdvanceClass();
                continue;
            }

            if (!m_quantumAdded) {
                m_deficit[m_currentClass] += m_weights[m_currentClass] * kQuantumBytes;
                m_quantumAdded = true;
            }

            Ptr<const QueueDiscItem> next = queue->Peek();
            if (next && next->GetSize() <= m_deficit[m_currentClass]) {
                Ptr<QueueDiscItem> item = queue->Dequeue();
                m_deficit[m_currentClass] -= item->GetSize();
                return item;
            }

            AdvanceClass();
        }
        return nullptr;
    }

    bool CheckConfig() override {
        if (GetNQueueDiscClasses() != 0 || GetNPacketFilters() != 0) {
            std::cerr << "HospitalWrrQueueDisc uses three internal queues and an IPv4 TOS classifier\n";
            return false;
        }
        if (GetNInternalQueues() == 0) {
            ObjectFactory factory;
            factory.SetTypeId("ns3::DropTailQueue<QueueDiscItem>");
            factory.Set("MaxSize", QueueSizeValue(GetMaxSize()));
            for (uint32_t i = 0; i < kClasses; ++i) {
                AddInternalQueue(factory.Create<InternalQueue>());
            }
        }
        if (GetNInternalQueues() != kClasses) {
            std::cerr << "HospitalWrrQueueDisc needs exactly three internal queues\n";
            return false;
        }
        for (uint32_t i = 0; i < kClasses; ++i) {
            if (GetInternalQueue(i)->GetMaxSize().GetUnit() != QueueSizeUnit::PACKETS) {
                std::cerr << "HospitalWrrQueueDisc internal queues must use packet limits\n";
                return false;
            }
        }
        return true;
    }

    void InitializeParams() override {}

    uint32_t ClassifyHospitalTraffic(Ptr<QueueDiscItem> item) const {
        auto ipv4Item = DynamicCast<Ipv4QueueDiscItem>(item);
        if (!ipv4Item) {
            return 2;
        }
        const uint8_t precedence = ipv4Item->GetHeader().GetTos() & 0xC0;
        if (precedence == 0xC0) return 0; // ICU
        if (precedence == 0x80) return 1; // Lab
        return 2;                         // Guest / default
    }

    void AdvanceClass() {
        m_currentClass = (m_currentClass + 1) % kClasses;
        m_quantumAdded = false;
    }

    std::array<uint32_t, kClasses> m_weights{3, 2, 1};
    std::array<uint32_t, kClasses> m_deficit{};
    uint32_t m_currentClass{0};
    bool m_quantumAdded{false};
};

NS_OBJECT_ENSURE_REGISTERED(HospitalWrrQueueDisc);

struct RunContext {
    std::string mode;
    std::string outputDir;
    Ptr<QueueDisc> qdisc;
    Ptr<HospitalWrrQueueDisc> hospitalQdisc;
    AnimationInterface* animation = nullptr;
    std::ofstream queueCsv;
    std::ofstream policyCsv;
    uint32_t highQueueSamples{0};
    uint32_t lowQueueSamples{0};
    bool adaptiveChanged{false};
};

RunContext* g_context = nullptr;
#include "instrumentation.h"

void SampleQueueAndControl() {
    RunContext& ctx = *g_context;
    const double time = Simulator::Now().GetSeconds();
    const uint32_t total = ctx.qdisc ? ctx.qdisc->GetNPackets() : 0;
    std::array<uint32_t, kClasses> perClass{};
    std::array<uint32_t, kClasses> weights{0, 0, 0};
    if (ctx.hospitalQdisc) {
        perClass = ctx.hospitalQdisc->GetClassQueuePackets();
        weights = ctx.hospitalQdisc->GetWeights();
    }

    ctx.queueCsv << std::fixed << std::setprecision(3) << time << ',' << total << ','
                 << perClass[0] << ',' << perClass[1] << ',' << perClass[2] << ',' << ctx.qdisc->GetNBytes()+14*total << ',' << ctx.qdisc->GetStats().nTotalDroppedPackets << ',' << weights[0] << ',' << weights[1] << ',' << weights[2] << '\n';
    ctx.queueCsv.flush();

    if (ctx.mode == "threshold-demo" && ctx.hospitalQdisc && !ctx.adaptiveChanged) {
        if (total >= 48) {
            ++ctx.highQueueSamples;
            ctx.lowQueueSamples = 0;
        } else if (total <= 24) {
            ++ctx.lowQueueSamples;
            ctx.highQueueSamples = 0;
        } else {
            ctx.highQueueSamples = 0;
            ctx.lowQueueSamples = 0;
        }
        if (ctx.highQueueSamples >= 3) {
            ctx.hospitalQdisc->SetWeights({7, 2, 1});
            ctx.adaptiveChanged = true;
            weights = ctx.hospitalQdisc->GetWeights();
            std::cout << "[" << std::fixed << std::setprecision(3) << time
                          << " s] QoS controller: sustained queue congestion; ICU weight 1 -> 7\n";
            ctx.policyCsv << std::fixed << std::setprecision(3) << time
                          << ",threshold-demo,queue>=48 packets for 3 samples,1:1:1,7:2:1\n";
        }
    }

    ctx.policyCsv.flush();
    if (time + 0.2 <= kSimulationStopSeconds) {
        Simulator::Schedule(Seconds(0.2), &SampleQueueAndControl);
    }
}

void WriteFlowResults(Ptr<FlowMonitor> monitor, FlowMonitorHelper& helper,
                      const std::string& path) {
    monitor->CheckForLostPackets();
    auto classifier = DynamicCast<Ipv4FlowClassifier>(helper.GetClassifier());
    std::ofstream out(path);
    out << "flow_id,class,source,destination,tx_packets,rx_packets,lost_packets,"
           "delivery_percent,mean_delay_ms,mean_jitter_ms,rx_bytes,throughput_mbps\n";
    for (const auto& entry : monitor->GetFlowStats()) {
        const auto tuple = classifier->FindFlow(entry.first);
        const auto& stats = entry.second;
        std::string name = "other";
        if (tuple.sourcePort == 5002 || tuple.sourcePort == 5003) name = "TCP-ACK";
        else if (tuple.destinationPort == 5001) name = "ICU";
        else if (tuple.destinationPort == 5002) name = "Lab";
        else if (tuple.destinationPort == 5003) name = "Guest";
        const double delivery = stats.txPackets == 0 ? 0.0 :
            100.0 * static_cast<double>(stats.rxPackets) / stats.txPackets;
        const double delayMs = stats.rxPackets == 0 ? 0.0 :
            1000.0 * stats.delaySum.GetSeconds() / stats.rxPackets;
        const double jitterMs = stats.rxPackets < 2 ? 0.0 :
            1000.0 * stats.jitterSum.GetSeconds() / (stats.rxPackets - 1);
        const double measuredSeconds = kSimulationStopSeconds - kApplicationStartSeconds;
        const double throughputMbps = stats.rxBytes * 8.0 / (measuredSeconds * 1000000.0);
        out << entry.first << ',' << name << ',' << tuple.sourceAddress << ','
            << tuple.destinationAddress << ',' << stats.txPackets << ',' << stats.rxPackets
            << ',' << stats.lostPackets << ',' << std::fixed << std::setprecision(3)
            << delivery << ',' << delayMs << ',' << jitterMs << ',' << stats.rxBytes
            << ',' << throughputMbps << '\n';
    }
    monitor->SerializeToXmlFile(path.substr(0, path.find_last_of('/')) + "/flowmon.xml", true, true);
}

void RunExperiment(const std::string& mode, const std::string& outputDir) {
    std::filesystem::create_directories(outputDir);
    g_icuSequence=g_lastSequence=g_windowHighest=g_sentBytes=g_labBytes=g_guestBytes=0;
    g_previousTransit=-1; g_jitter=g_jitterSum=0; g_delays.clear();
    g_telemetry.open(outputDir+"/telemetry.csv");
    g_telemetry << "time_s,bottleneckUtilization,icuDelayMeanMs,icuDelayP95Ms,icuJitterMs,icuLossRate,labThroughputMbps,guestThroughputMbps,queueBacklogBytes,icuPacketsReceived,icuPacketsExpected\n";
    RunContext context;
    context.mode = mode;
    context.outputDir = outputDir;
    context.queueCsv.open(outputDir + "/queue_timeline.csv");
    context.queueCsv << "time_s,total_q_packets,icu_q_packets,lab_q_packets,guest_q_packets,queue_bytes,drops,icu_weight,lab_weight,guest_weight\n";
    context.policyCsv.open(outputDir + "/policy_timeline.csv");
    context.policyCsv << "time_s,event,reason,old_weights,new_weights\n";
    context.policyCsv << "0.000,initial-policy,experiment-start,none,";
    if (mode == "static") context.policyCsv << "1:1:1\n";
    else if (mode == "threshold-demo" || mode == "ml-adaptive") context.policyCsv << "1:1:1\n";
    else context.policyCsv << "shared-fifo\n";

    NodeContainer nodes;
    nodes.Create(5);
    Ptr<Node> icu = nodes.Get(0);
    Ptr<Node> lab = nodes.Get(1);
    Ptr<Node> guest = nodes.Get(2);
    Ptr<Node> router = nodes.Get(3);
    Ptr<Node> server = nodes.Get(4);

    PointToPointHelper accessLink;
    accessLink.SetDeviceAttribute("DataRate", DataRateValue(DataRate("100Mbps")));
    accessLink.SetChannelAttribute("Delay", TimeValue(MilliSeconds(1)));
    NetDeviceContainer icuAccess = accessLink.Install(icu, router);
    NetDeviceContainer labAccess = accessLink.Install(lab, router);
    NetDeviceContainer guestAccess = accessLink.Install(guest, router);

    PointToPointHelper bottleneck;
    bottleneck.SetDeviceAttribute("DataRate", DataRateValue(DataRate("10Mbps")));
    bottleneck.SetChannelAttribute("Delay", TimeValue(MilliSeconds(g_scenario=="hospital-phases"?5:25)));
    // Keep the legacy device queue tiny so backlog stays in the root qdisc,
    // where the selected FIFO/weighted policy can actually act on it.
    bottleneck.SetQueue("ns3::DropTailQueue<Packet>", "MaxSize",
        QueueSizeValue(QueueSize("1p")));
    NetDeviceContainer wan = bottleneck.Install(router, server);
    DataRateValue actualBottleneckRate;
    wan.Get(0)->GetAttribute("DataRate", actualBottleneckRate);
    std::cout << "Configured router bottleneck device rate: "
              << actualBottleneckRate.Get().GetBitRate() / 1000000.0 << " Mbps\n";

    // MSS is recorded in the original experiment_11 iperf logs (tcp_mss_default).
    if(g_scenario=="hospital-phases") Config::SetDefault("ns3::TcpSocket::SegmentSize",UintegerValue(1448));
    InternetStackHelper internet;
    internet.Install(nodes);
    MobilityHelper mobility;
    mobility.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    mobility.Install(nodes);

    TrafficControlHelper trafficControl;
    if (mode == "baseline") {
        trafficControl.SetRootQueueDisc("ns3::FifoQueueDisc", "MaxSize",
            QueueSizeValue(QueueSize("120p")));
    } else {
        trafficControl.SetRootQueueDisc("ns3::HospitalWrrQueueDisc", "MaxSize",
            QueueSizeValue(QueueSize("120p")));
    }
    QueueDiscContainer qdiscs = trafficControl.Install(wan.Get(0));
    context.qdisc = qdiscs.Get(0);
    if (mode != "baseline") {
        context.hospitalQdisc = DynamicCast<HospitalWrrQueueDisc>(context.qdisc);
        if (!context.hospitalQdisc) {
            NS_FATAL_ERROR("Could not create HospitalWrrQueueDisc");
        }
        context.hospitalQdisc->SetWeights({1, 1, 1});
    }

    Ipv4AddressHelper address;
    address.SetBase("10.10.1.0", "255.255.255.0");
    Ipv4InterfaceContainer icuAccessIfaces = address.Assign(icuAccess);
    address.SetBase("10.10.2.0", "255.255.255.0");
    Ipv4InterfaceContainer labAccessIfaces = address.Assign(labAccess);
    address.SetBase("10.10.3.0", "255.255.255.0");
    Ipv4InterfaceContainer guestAccessIfaces = address.Assign(guestAccess);
    address.SetBase("10.20.0.0", "255.255.255.0");
    Ipv4InterfaceContainer wanIfaces = address.Assign(wan);

    Ipv4StaticRoutingHelper routing;
    const Ipv4Address routerWanIp = wanIfaces.GetAddress(0);
    routing.GetStaticRouting(icu->GetObject<Ipv4>())->SetDefaultRoute(icuAccessIfaces.GetAddress(1), 1);
    routing.GetStaticRouting(lab->GetObject<Ipv4>())->SetDefaultRoute(labAccessIfaces.GetAddress(1), 1);
    routing.GetStaticRouting(guest->GetObject<Ipv4>())->SetDefaultRoute(guestAccessIfaces.GetAddress(1), 1);
    routing.GetStaticRouting(server->GetObject<Ipv4>())->SetDefaultRoute(routerWanIp, 1);

    const std::array<Ptr<Node>, 3> sources{icu, lab, guest};
    const std::array<uint16_t, 3> ports{5001, 5002, 5003};
    const std::array<std::string, 3> rates{"6Mbps", "5.5Mbps", "4.5Mbps"};
    const std::array<uint8_t, 3> tos{0xC0, 0x80, 0x00};
    for (uint32_t i = 0; i < kClasses; ++i) {
        const std::string protocol=(g_scenario=="hospital-phases" && i>0)?"ns3::TcpSocketFactory":"ns3::UdpSocketFactory";
        PacketSinkHelper sink(protocol,
            InetSocketAddress(Ipv4Address::GetAny(), ports[i]));
        ApplicationContainer sinks = sink.Install(server);
        sinks.Start(Seconds(0.1));
        sinks.Stop(Seconds(kSimulationStopSeconds));

        if(g_scenario=="hospital-phases" && i>0) {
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
        OnOffHelper source("ns3::UdpSocketFactory",
            InetSocketAddress(wanIfaces.GetAddress(1), ports[i]));
        source.SetAttribute("DataRate", DataRateValue(DataRate(g_scenario=="hospital-phases" && i==0?"200kbps":rates[i])));
        source.SetAttribute("PacketSize", UintegerValue(g_scenario=="hospital-phases" && i==0?200:kPacketBytes));
        source.SetAttribute("Tos", UintegerValue(tos[i]));
        source.SetAttribute("OnTime", StringValue("ns3::ConstantRandomVariable[Constant=1]"));
        source.SetAttribute("OffTime", StringValue("ns3::ConstantRandomVariable[Constant=0]"));
        if(i==0) source.SetAttribute("EnableSeqTsSizeHeader",BooleanValue(true));
        ApplicationContainer apps = source.Install(sources[i]);
        apps.Start(Seconds(kApplicationStartSeconds));
        apps.Stop(Seconds(kApplicationStopSeconds));
        if(i==0) {
            sinks.Get(0)->TraceConnectWithoutContext("Rx",MakeCallback(&IcuRx));
        }
    }

    context.qdisc->TraceConnectWithoutContext("Dequeue",MakeCallback(&RootDequeue));
    labAccess.Get(1)->TraceConnectWithoutContext("PhyRxEnd",MakeCallback(&LabIngress));
    guestAccess.Get(1)->TraceConnectWithoutContext("PhyRxEnd",MakeCallback(&GuestIngress));
    AnimationInterface animation(outputDir + "/hospital-" + mode + ".xml");
    context.animation = &animation;
    animation.UpdateNodeDescription(icu, "ICU monitor");
    animation.UpdateNodeDescription(lab, "Lab analyzer");
    animation.UpdateNodeDescription(guest, "Guest Wi-Fi");
    animation.UpdateNodeDescription(router, "QoS router");
    animation.UpdateNodeDescription(server, "Hospital server");
    icu->GetObject<MobilityModel>()->SetPosition(Vector(15.0, 15.0, 0.0));
    lab->GetObject<MobilityModel>()->SetPosition(Vector(15.0, 45.0, 0.0));
    guest->GetObject<MobilityModel>()->SetPosition(Vector(15.0, 75.0, 0.0));
    router->GetObject<MobilityModel>()->SetPosition(Vector(70.0, 45.0, 0.0));
    server->GetObject<MobilityModel>()->SetPosition(Vector(125.0, 45.0, 0.0));
    animation.UpdateNodeColor(icu,239,82,103);
    animation.UpdateNodeColor(lab,43,183,191);
    animation.UpdateNodeColor(guest,163,145,230);
    animation.UpdateNodeColor(router,245,172,66);
    animation.UpdateNodeColor(server,80,155,230);
    for(uint32_t i=0;i<5;i++) animation.UpdateNodeSize(i,i==3?10:7,i==3?10:7);
    animation.UpdateLinkDescription(3,4,"10 Mbps / "+std::string(g_scenario=="hospital-phases"?"5 ms":"25 ms"));
    animation.UpdateNodeDescription(router,"BOTTLENECK / QoS router / "+mode);
    animation.SetMaxPktsPerTraceFile(1000000);
    animation.EnablePacketMetadata(true);
    animation.EnableQueueCounters(Seconds(0), Seconds(kSimulationStopSeconds), MilliSeconds(200));

    bottleneck.EnablePcap(outputDir + "/bottleneck", wan.Get(0), true);
    bottleneck.EnablePcap(outputDir + "/server", wan.Get(1), true);

    FlowMonitorHelper flowHelper;
    Ptr<FlowMonitor> flowMonitor = flowHelper.InstallAll();
    g_context = &context;
    Simulator::Schedule(Seconds(0.2), &SampleQueueAndControl);
    Simulator::Schedule(Seconds(1), &SampleTelemetry);
    Simulator::Stop(Seconds(kSimulationStopSeconds+0.000001));
    std::cout << "Running " << mode << " / " << g_scenario << "; bottleneck 10 Mbps\n";
    Simulator::Run();

    WriteFlowResults(flowMonitor, flowHelper, outputDir + "/flow_results.csv");
    const QueueDisc::Stats& stats = context.qdisc->GetStats();
    std::ofstream summary(outputDir + "/run_summary.txt");
    summary << "Mode: " << mode << '\n'
            << "Simulation duration: " << kSimulationStopSeconds << " s\n"
            << "Application load window: " << kApplicationStartSeconds << "–"
            << kApplicationStopSeconds << " s\n"
            << "Scenario: " << g_scenario << '\n'
            << (g_scenario=="original-udp"?"Offered load: UDP 16 Mbps total (6/5.5/4.5)\n":"Offered load: ICU UDP 200 kbps; Lab TCP 1/6/1 Mbps; Guest TCP 2/20/2 Mbps; phases 20%/45%/35%\n")
            << "Bottleneck: 10 Mbps, " << (g_scenario=="hospital-phases"?5:25) << " ms one-way link delay\n"
            << "Queue discipline: " << (mode == "baseline" ? "single FIFO (120 packets)" :
                "three-class weighted deficit round robin (shared 120-packet limit)") << '\n'
            << "Qdisc received/enqueued/dequeued packets: " << stats.nTotalReceivedPackets << '/'
            << stats.nTotalEnqueuedPackets << '/' << stats.nTotalDequeuedPackets << '\n'
            << "Packets dropped at qdisc: " << stats.nTotalDroppedPackets << '\n'
            << "Packets dropped at device Tx queue: "
            << DynamicCast<PointToPointNetDevice>(wan.Get(0))->GetQueue()->GetTotalDroppedPackets()
            << '\n';
    if (context.hospitalQdisc) {
        const auto w = context.hospitalQdisc->GetWeights();
        summary << "Final class weights ICU:Lab:Guest = " << w[0] << ':' << w[1] << ':' << w[2] << '\n';
    }
    summary << "Adaptive policy switched: " << (context.adaptiveChanged ? "yes" : "no") << '\n';
    g_telemetry.close();
    context.queueCsv.close();
    context.policyCsv.close();
    Simulator::Destroy();
    g_context = nullptr;
    std::cout << "Finished " << mode << "; results: " << outputDir << '\n';
}

} // namespace

int main(int argc, char* argv[]) {
    std::string mode = "all";
    std::string output = "hospital-qos-results";
    CommandLine cmd(__FILE__);
    cmd.AddValue("mode", "baseline, static, threshold-demo, ml-adaptive, or all", mode);
    cmd.AddValue("output", "Output directory", output);
    double duration=60;
    cmd.AddValue("duration", "Traffic duration in simulation seconds (>=15)",duration);
    cmd.AddValue("scenario", "original-udp or hospital-phases",g_scenario);
    cmd.AddValue("controllerSocket", "Local audited ML adapter socket (provided by runner)",g_controllerSocket);
    cmd.Parse(argc, argv);
    if(g_scenario!="original-udp" && g_scenario!="hospital-phases") { std::cerr<<"Unknown scenario\n"; return 2; }
    if(duration<15 || duration>300) { std::cerr<<"duration must be 15..300\n"; return 2; }
    if((mode=="ml-adaptive" || mode=="all") && g_controllerSocket.empty()) {
        std::cerr<<"Use scripts/run_demo.py for ML modes (audited predictor bridge required)\n"; return 2;
    }
    kApplicationStopSeconds=kApplicationStartSeconds+duration;
    kSimulationStopSeconds=kApplicationStopSeconds+0.5;

    if (mode == "all") {
        RunExperiment("baseline", output + "/baseline");
        RunExperiment("static", output + "/static");
        RunExperiment("threshold-demo", output + "/threshold-demo");
        RunExperiment("ml-adaptive", output + "/ml-adaptive");
    } else if (mode == "baseline" || mode == "static" || mode == "threshold-demo" || mode == "ml-adaptive") {
        RunExperiment(mode, output + "/" + mode);
    } else {
        std::cerr << "Unknown mode: " << mode << '\n';
        return 2;
    }
    return 0;
}
