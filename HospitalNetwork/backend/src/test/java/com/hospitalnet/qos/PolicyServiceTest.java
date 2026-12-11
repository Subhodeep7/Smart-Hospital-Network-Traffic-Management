package com.hospitalnet.qos;
import com.hospitalnet.persistence.*;
import com.hospitalnet.persistence.QosPolicyEvent.QosProfile;
import com.hospitalnet.prediction.*;
import com.hospitalnet.telemetry.TelemetryService;
import org.junit.jupiter.api.*;
import org.springframework.test.util.ReflectionTestUtils;
import java.time.Instant;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;
import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;
import static org.mockito.ArgumentMatchers.*;

class PolicyServiceTest {
    TelemetryService telemetry; PredictionClient prediction; TcQosAgent agent; PolicyService policy;
    AtomicLong clock;
    @BeforeEach void setup() {
        telemetry=mock(TelemetryService.class);prediction=mock(PredictionClient.class);agent=mock(TcQosAgent.class);
        policy=new PolicyService(telemetry,prediction,agent,mock(QosPolicyEventRepository.class));
        ReflectionTestUtils.setField(policy,"qosInterface","s1-eth4");
        ReflectionTestUtils.setField(policy,"riskThresholdHigh",.7);
        ReflectionTestUtils.setField(policy,"riskThresholdLow",.3);
        ReflectionTestUtils.setField(policy,"highRiskConsecutive",3);
        ReflectionTestUtils.setField(policy,"lowRiskConsecutive",5);
        ReflectionTestUtils.setField(policy,"minimumDwellSeconds",30L);
        when(agent.isEnabled()).thenReturn(true);
        when(agent.applyProfile(any(),anyString(),anyLong(),any(),anyString(),nullable(Double.class))).thenReturn(true);
        clock=new AtomicLong(Instant.now().toEpochMilli());
        when(telemetry.getLatestForExperiment(anyLong(),anyInt())).thenAnswer(i->window(Instant.ofEpochMilli(clock.incrementAndGet())));
        risk(.9);
    }
    void risk(double score) {when(prediction.predict(anyList(),anyLong())).thenReturn(new PredictionResult(score,score>=.7,PredictionResult.Source.ML_SERVICE,1L,"test"));}
    List<TelemetryRecord> window(Instant newest) {return java.util.stream.IntStream.range(0,10).mapToObj(i->TelemetryRecord.builder().windowStart(newest.minusSeconds(i)).bottleneckUtilization(.9).icuPacketsReceived(125).build()).toList();}
    void adaptive(){policy.initializeForExperiment(1L,Experiment.QosMode.ADAPTIVE);}
    void evaluate(int n){for(int i=0;i<n;i++)policy.evaluate();}
    void cooldown(){risk(.9);evaluate(3);risk(.1);evaluate(5);}
    @Test void needsThreeConsecutiveHighWindows(){adaptive();evaluate(2);assertThat(policy.getCurrentState()).isEqualTo(PolicyService.PolicyState.NORMAL);evaluate(1);assertThat(policy.getCurrentProfile()).isEqualTo(QosProfile.ADAPTIVE_PROTECT);}
    @Test void lowResetsHighCounter(){adaptive();evaluate(2);risk(.1);evaluate(1);risk(.9);evaluate(2);assertThat(policy.getCurrentState()).isEqualTo(PolicyService.PolicyState.NORMAL);}
    @Test void repeatedWindowCannotTrigger(){adaptive();when(telemetry.getLatestForExperiment(anyLong(),anyInt())).thenReturn(window(Instant.now()));evaluate(5);verify(prediction,times(1)).predict(anyList(),anyLong());assertThat(policy.getCurrentState()).isEqualTo(PolicyService.PolicyState.NORMAL);}
    @Test void incompleteWindowCannotTrigger(){adaptive();when(telemetry.getLatestForExperiment(anyLong(),anyInt())).thenReturn(window(Instant.now()).subList(0,9));evaluate(5);verifyNoInteractions(prediction);}
    @Test void missingSecondCannotTrigger(){adaptive();var records=new java.util.ArrayList<>(window(Instant.now()));records.set(9,TelemetryRecord.builder().windowStart(Instant.now().minusSeconds(12)).build());when(telemetry.getLatestForExperiment(anyLong(),anyInt())).thenReturn(records);evaluate(5);verifyNoInteractions(prediction);}
    @Test void staleWindowCannotTrigger(){adaptive();when(telemetry.getLatestForExperiment(anyLong(),anyInt())).thenReturn(window(Instant.now().minusSeconds(20)));evaluate(5);verifyNoInteractions(prediction);assertThat(policy.getLastError()).contains("stale");}
    @Test void staticDoesNotEvaluate(){policy.initializeForExperiment(1L,Experiment.QosMode.STATIC);evaluate(5);verifyNoInteractions(prediction);}
    @Test void baselineDoesNotEvaluate(){policy.initializeForExperiment(1L,Experiment.QosMode.NONE);evaluate(5);verifyNoInteractions(prediction);}
    @Test void failedActuationDoesNotClaimProtection(){adaptive();when(agent.applyProfile(eq(QosProfile.ADAPTIVE_PROTECT),anyString(),anyLong(),any(),anyString(),nullable(Double.class))).thenReturn(false);evaluate(3);assertThat(policy.getCurrentProfile()).isEqualTo(QosProfile.ADAPTIVE_RELAX);assertThat(policy.getLastError()).isNotBlank();}
    @Test void timeoutInstallsStaticFallback(){adaptive();evaluate(3);when(prediction.predict(anyList(),anyLong())).thenReturn(PredictionResult.timeout());evaluate(1);assertThat(policy.getCurrentProfile()).isEqualTo(QosProfile.STATIC_HTB);assertThat(policy.getCurrentState()).isEqualTo(PolicyService.PolicyState.NORMAL);}
    @Test void cooldownRetainsProtection(){adaptive();cooldown();assertThat(policy.getCurrentState()).isEqualTo(PolicyService.PolicyState.COOLDOWN);assertThat(policy.getCurrentProfile()).isEqualTo(QosProfile.ADAPTIVE_PROTECT);}
    @Test void lowAfterDwellRelaxes(){adaptive();cooldown();ReflectionTestUtils.setField(policy,"cooldownStartedAt",Instant.now().minusSeconds(31));evaluate(1);assertThat(policy.getCurrentProfile()).isEqualTo(QosProfile.ADAPTIVE_RELAX);}
    @Test void highAtDwellDoesNotRelax(){adaptive();cooldown();ReflectionTestUtils.setField(policy,"cooldownStartedAt",Instant.now().minusSeconds(31));risk(.9);evaluate(1);assertThat(policy.getCurrentProfile()).isEqualTo(QosProfile.ADAPTIVE_PROTECT);}
    @Test void stopDisablesEvaluation(){adaptive();policy.teardownExperiment(1L);evaluate(3);verifyNoInteractions(prediction);assertThat(policy.getCurrentProfile()).isEqualTo(QosProfile.BASELINE);}
    @Test void disabledActuatorRejectsAdaptive(){when(agent.isEnabled()).thenReturn(false);assertThatThrownBy(this::adaptive).isInstanceOf(IllegalStateException.class);}
    @Test void baselineKeepsCapAndDelay(){String commands=TcQosAgent.commandsFor(QosProfile.BASELINE,null,"s1-eth4").toString();assertThat(commands).contains("10mbit","5ms","100");}
    @Test void adaptiveChangesDoNotDeleteQueues(){String commands=TcQosAgent.commandsFor(QosProfile.ADAPTIVE_PROTECT,QosProfile.ADAPTIVE_RELAX,"s1-eth4").toString();assertThat(commands).contains("change","2mbit","6mbit").doesNotContain("qdisc","del");}
}
