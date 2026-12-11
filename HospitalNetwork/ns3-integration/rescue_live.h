// Additive live bridge for the hospital scenario. Commands arrive over owned stdin.
bool g_liveEnabled=false;
Ptr<Socket> g_liveSender;
std::string g_liveInput;

void LiveReceive(Ptr<Socket> socket) {
  while(auto packet=socket->Recv()) {
    std::string body(packet->GetSize(),'\0');
    packet->CopyData(reinterpret_cast<uint8_t*>(body.data()),body.size());
    std::istringstream input(body); uint64_t seq; double temperature,humidity,sent;
    if(!(input>>seq>>temperature>>humidity>>sent)) continue;
    double received=Simulator::Now().GetSeconds()*1000;
    std::cout<<"EVENT {\"type\":\"receive\",\"seq\":"<<seq<<",\"temperature\":"<<temperature
      <<",\"humidity\":"<<humidity<<",\"sentSimMs\":"<<std::setprecision(17)<<sent
      <<",\"receivedSimMs\":"<<received<<",\"delayMs\":"<<received-sent<<"}"<<std::endl;
  }
}

void PollLive() {
  char buffer[4096]; ssize_t count;
  while((count=::read(STDIN_FILENO,buffer,sizeof(buffer)))>0) g_liveInput.append(buffer,count);
  size_t position;
  while((position=g_liveInput.find('\n'))!=std::string::npos) {
    std::string line=g_liveInput.substr(0,position);g_liveInput.erase(0,position+1);
    std::istringstream input(line);std::string command;input>>command;
    if(command=="ENABLE") {
      g_liveEnabled=true;g_context->hospitalQdisc->SetIsolation(true);
      std::cout<<"EVENT {\"type\":\"enabled\",\"time\":"<<Simulator::Now().GetSeconds()<<"}"<<std::endl;
    } else if(command=="STOP") { Simulator::Stop();return; }
    else if(command=="READING") {
      uint64_t seq;double temperature,humidity;
      if(!(input>>seq>>temperature>>humidity)||!std::isfinite(temperature)||!std::isfinite(humidity))continue;
      double sent=Simulator::Now().GetSeconds()*1000;
      std::ostringstream payload;payload<<std::setprecision(17)<<seq<<' '<<temperature<<' '<<humidity<<' '<<sent;
      std::string data=payload.str();
      int result=g_liveSender->Send(Create<Packet>(reinterpret_cast<const uint8_t*>(data.data()),data.size()));
      std::cout<<"EVENT {\"type\":\"inject\",\"seq\":"<<seq<<",\"temperature\":"<<temperature
        <<",\"humidity\":"<<humidity<<",\"sentSimMs\":"<<sent<<",\"accepted\":"<<(result>=0?"true":"false")<<"}"<<std::endl;
    }
  }
  Simulator::Schedule(MilliSeconds(10),&PollLive);
}

void SetupLive(Ptr<Node> icu,Ptr<Node> server,Ipv4Address destination) {
  fcntl(STDIN_FILENO,F_SETFL,fcntl(STDIN_FILENO,F_GETFL)|O_NONBLOCK);
  auto receiver=Socket::CreateSocket(server,UdpSocketFactory::GetTypeId());
  receiver->Bind(InetSocketAddress(Ipv4Address::GetAny(),5010));
  receiver->SetRecvCallback(MakeCallback(&LiveReceive));
  g_liveSender=Socket::CreateSocket(icu,UdpSocketFactory::GetTypeId());
  g_liveSender->SetIpTos(0xC0);
  g_liveSender->Connect(InetSocketAddress(destination,5010));
  Simulator::Schedule(Seconds(.2),&PollLive);
}
