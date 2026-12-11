// Included inside the scenario namespace after RunContext is defined.
// All windows and control events use ns-3 simulation time, not wall time.
std::string g_controllerSocket;
uint64_t g_icuSequence = 0, g_lastSequence = 0, g_windowHighest = 0;
uint64_t g_sentBytes = 0, g_labBytes = 0, g_guestBytes = 0;
double g_previousTransit = -1, g_jitter = 0, g_jitterSum = 0;
std::vector<double> g_delays;
std::ofstream g_telemetry;

void IcuRx(Ptr<const Packet> p, const Address&) {
  SeqTsSizeHeader header;
  NS_ABORT_MSG_IF(!p->PeekHeader(header), "ICU measurement header missing");
  double delay=(Simulator::Now()-header.GetTs()).GetNanoSeconds()/1e6;
  if (g_previousTransit>=0) g_jitter+=(std::abs(delay-g_previousTransit)-g_jitter)/16;
  g_previousTransit=delay; g_jitterSum+=g_jitter;
  g_delays.push_back(delay); g_windowHighest=std::max(g_windowHighest,uint64_t(header.GetSeq())+1);
}
// Normalize framing to the Ethernet byte accounting used by the Linux training
// collector: PPP(2) -> Ethernet(14); qdisc item already contains the IPv4 header.
void LabIngress(Ptr<const Packet> p) { g_labBytes+=p->GetSize()-2+14; }
void GuestIngress(Ptr<const Packet> p) { g_guestBytes+=p->GetSize()-2+14; }
void RootDequeue(Ptr<const QueueDiscItem> item) { g_sentBytes+=item->GetSize()+14; }

void SampleTelemetry() {
  auto& ctx=*g_context;
  double t=Simulator::Now().GetSeconds();
  std::sort(g_delays.begin(),g_delays.end());
  size_t received=g_delays.size();
  uint64_t expected=std::max<uint64_t>(received,g_windowHighest>g_lastSequence ? g_windowHighest-g_lastSequence:0);
  g_lastSequence=std::max(g_lastSequence,g_windowHighest);
  auto optional=[](bool valid,double v) { if(!valid) return std::string("null"); std::ostringstream s; s<<std::setprecision(17)<<v; return s.str(); };
  double delayMean=received?std::accumulate(g_delays.begin(),g_delays.end(),0.0)/received:0;
  double p95=received?g_delays[static_cast<size_t>(std::ceil(received*.95))-1]:0;
  std::ostringstream raw;
  raw << std::setprecision(17) << t << ',' << std::min(1.0,g_sentBytes*8/1e7) << ','
      << optional(received,delayMean) << ',' << optional(received,p95) << ','
      << optional(received,received?g_jitterSum/received:0) << ','
      << optional(expected,expected?std::max(0.0,1.0-double(received)/expected):0) << ','
      << g_labBytes*8/1e6 << ',' << g_guestBytes*8/1e6 << ','
      << ctx.qdisc->GetNBytes()+14*ctx.qdisc->GetNPackets() << ',' << received << ',' << expected;
  g_telemetry << raw.str() << '\n'; g_telemetry.flush();
  if (ctx.mode=="ml-adaptive") {
    int fd=::socket(AF_UNIX,SOCK_STREAM,0);
    NS_ABORT_MSG_IF(fd<0,"Cannot create controller socket");
    timeval timeout{5,0};
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));
    setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
    sockaddr_un addr{}; addr.sun_family=AF_UNIX;
    NS_ABORT_MSG_IF(g_controllerSocket.size()>=sizeof(addr.sun_path),"Controller socket path too long");
    std::strncpy(addr.sun_path,g_controllerSocket.c_str(),sizeof(addr.sun_path)-1);
    // Bridge failure is fatal: never silently produce an unlogged ML fallback.
    int connected=::connect(fd,reinterpret_cast<sockaddr*>(&addr),sizeof(addr));
    NS_ABORT_MSG_IF(connected!=0,"ML audit bridge unavailable, socket="<<g_controllerSocket<<" errno="<<errno);
    std::string request=raw.str()+"\n";
    NS_ABORT_MSG_IF(::send(fd,request.data(),request.size(),MSG_NOSIGNAL)!=static_cast<ssize_t>(request.size()),"Controller request failed");
    std::string reply; char c;
    while (::recv(fd,&c,1,0)==1 && c!='\n' && reply.size()<1024) reply+=c;
    ::close(fd);
    uint32_t a,b,d; std::string reason;
    std::istringstream parser(reply);
    NS_ABORT_MSG_IF(!(parser>>a>>b>>d>>reason) || !a || !b || !d || a>100 || b>100 || d>100,"Invalid controller response");
    auto old=ctx.hospitalQdisc->GetWeights();
    std::array<uint32_t,3> next{a,b,d};
    if(old!=next) { ctx.hospitalQdisc->SetWeights(next); ctx.adaptiveChanged=true; }
    // This is the actuator acknowledgement: it records what was actually installed.
    ctx.policyCsv << t << ",controller-ack," << reason << ',' << old[0] << ':' << old[1] << ':' << old[2]
                  << ',' << next[0] << ':' << next[1] << ':' << next[2] << '\n';
    ctx.policyCsv.flush();
    std::string risk,source;
    NS_ABORT_MSG_IF(!(parser>>risk>>source),"Missing prediction provenance for animation");
    if(ctx.animation) {
      std::string label=(source=="ML_SERVICE"?"ML risk="+risk.substr(0,5):source)+
          " | W="+std::to_string(a)+":"+std::to_string(b)+":"+std::to_string(d);
      ctx.animation->UpdateNodeDescription(3,label);
      if(source=="STATIC_FALLBACK") ctx.animation->UpdateNodeColor(3,160,160,160);
      else if(next==std::array<uint32_t,3>{7,2,1}) ctx.animation->UpdateNodeColor(3,230,83,90);
      else ctx.animation->UpdateNodeColor(3,245,172,66);
    }
  }
  g_sentBytes=g_labBytes=g_guestBytes=0; g_jitterSum=0; g_delays.clear();
  if(t+1<=kSimulationStopSeconds) Simulator::Schedule(Seconds(1),&SampleTelemetry);
}
