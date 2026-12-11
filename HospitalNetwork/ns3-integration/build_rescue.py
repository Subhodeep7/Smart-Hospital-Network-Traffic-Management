"""Build an additive real-time scenario from the preserved ns-3 hospital implementation."""
from pathlib import Path
import subprocess

BASE=Path(__file__).resolve().parent
NS3=Path('/home/mitra/ns-3-dev/ns-3.46.1')

def build():
    source=(BASE/'hospital-qos-sim.cc').read_text()
    source=source.replace('#include <array>', '#include <fcntl.h>\n#include <array>')
    source=source.replace('    void SetWeights(', '    bool isolation=false;\n    void SetIsolation(bool value) { isolation=value; }\n    void SetWeights(',1)
    source=source.replace('        auto ipv4Item = DynamicCast<Ipv4QueueDiscItem>(item);',
        '        if(!isolation) return 0;\n        auto ipv4Item = DynamicCast<Ipv4QueueDiscItem>(item);')
    instrumentation=(BASE/'instrumentation.h').read_text()
    instrumentation=instrumentation.replace('    if(old!=next)',
        '    if(!g_liveEnabled) { next={1,1,1}; reason="OBSERVE_ONLY"; }\n    if(old!=next)')
    instrumentation=instrumentation.replace('  g_sentBytes=g_labBytes=g_guestBytes=0;',
        '  std::cout << "TELEMETRY " << raw.str() << std::endl;\n  g_sentBytes=g_labBytes=g_guestBytes=0;')
    source=source.replace('#include "instrumentation.h"',
        'extern bool g_liveEnabled;\n'+instrumentation+'\n#include "rescue_live.h"')
    source=source.replace('    ctx.queueCsv.flush();', '''    ctx.queueCsv.flush();
    std::cout<<"EVENT {\\"type\\":\\"queue\\",\\"time\\":"<<time<<",\\"backlogPackets\\":"<<total
      <<",\\"backlogBytes\\":"<<ctx.qdisc->GetNBytes()<<",\\"drops\\":"<<ctx.qdisc->GetStats().nTotalDroppedPackets
      <<",\\"classes\\":["<<perClass[0]<<","<<perClass[1]<<","<<perClass[2]<<"],\\"weights\\":["<<weights[0]<<","<<weights[1]<<","<<weights[2]
      <<"],\\"enabled\\":"<<(g_liveEnabled?"true":"false")<<"}"<<std::endl;''',1)
    source=source.replace('    const std::array<Ptr<Node>, 3> sources',
        '    SetupLive(icu,server,wanIfaces.GetAddress(1));\n    const std::array<Ptr<Node>, 3> sources')
    source=source.replace('boundaries{0,duration*.2,duration*.65,duration}', 'boundaries{0,12,duration,duration}')
    source=source.replace('    CommandLine cmd(__FILE__);',
        '    GlobalValue::Bind("SimulatorImplementationType",StringValue("ns3::RealtimeSimulatorImpl"));\n    CommandLine cmd(__FILE__);')
    output=BASE.parent/'runtime/rescue-build'
    output.mkdir(parents=True,exist_ok=True)
    (output/'live-rescue.cc').write_text(source)
    libraries=['netanim','flow-monitor','applications','internet','point-to-point','traffic-control','mobility','network','core']
    command=['g++','-std=c++23','-O1',f'-I{NS3}/build/include',f'-I{BASE}',str(output/'live-rescue.cc'),
        f'-L{NS3}/build/lib',f'-Wl,-rpath,{NS3}/build/lib',*[f'-lns3.46.1-{lib}-default' for lib in libraries],'-o',str(output/'live-rescue')]
    subprocess.run(command,check=True)
    print('Built',output/'live-rescue')

if __name__=='__main__':build()
