package com.hospitalnet.qos;

import com.hospitalnet.persistence.*;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import java.io.IOException;
import java.nio.file.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.TimeUnit;

/** Local, allowlisted tc actuator. The 10 Mbps parent and 5 ms delay exist in every mode. */
@Component
@RequiredArgsConstructor
public class TcQosAgent {
    private final QosPolicyEventRepository policyEventRepository;
    @Value("${qos.allowed-interfaces:s1-eth4}") private String allowedInterfacesConfig;
    @Value("${qos.enabled:true}") private boolean enabled;
    public boolean isEnabled() { return enabled; }

    public synchronized boolean applyProfile(QosPolicyEvent.QosProfile profile, String iface, Long experimentId,
            QosPolicyEvent.QosProfile previous, String reason, Double risk) {
        boolean success = false;
        String error = null;
        try {
            if (!enabled) throw new IOException("Linux tc actuator disabled");
            if (iface == null || !iface.matches("[A-Za-z0-9_-]{1,20}") ||
                    Arrays.stream(allowedInterfacesConfig.split(",")).map(String::trim).noneMatch(iface::equals))
                throw new IOException("Interface not allowlisted");
            for (List<String> command : commandsFor(profile, previous, iface)) run(command);
            success = true;
        } catch (Exception ex) {
            error = ex.toString();
            if (ex instanceof InterruptedException) Thread.currentThread().interrupt();
        }
        policyEventRepository.save(QosPolicyEvent.builder().experimentId(experimentId)
            .appliedAt(Instant.now()).previousProfile(previous).newProfile(profile).triggerReason(reason)
            .triggerRiskScore(risk).interfaceName(iface).success(success)
            .errorMessage(error == null ? null : error.substring(0, Math.min(error.length(), 490))).build());
        return success;
    }

    static List<List<String>> commandsFor(QosPolicyEvent.QosProfile profile,
            QosPolicyEvent.QosProfile previous, String iface) {
        List<List<String>> commands = new ArrayList<>();
        boolean baseline = profile == QosPolicyEvent.QosProfile.BASELINE;
        boolean rebuild = baseline || previous == null || previous == QosPolicyEvent.QosProfile.BASELINE;
        if (rebuild) {
            // Rebuild only between trials; adaptive transitions below use class change.
            add(commands, "qdisc del dev " + iface + " root");
            add(commands, "qdisc add dev " + iface + " root handle 1: htb default 30 r2q 100");
            add(commands, "class add dev " + iface + " parent 1: classid 1:1 htb rate 10mbit ceil 10mbit");
        }
        if (baseline) {
            add(commands, "class add dev " + iface + " parent 1:1 classid 1:30 htb rate 10mbit ceil 10mbit");
            add(commands, "qdisc add dev " + iface + " parent 1:30 handle 30: netem delay 5ms limit 100");
            return commands;
        }
        boolean protect = profile == QosPolicyEvent.QosProfile.ADAPTIVE_PROTECT;
        String operation = rebuild ? "add" : "change";
        add(commands, "class " + operation + " dev " + iface + " parent 1:1 classid 1:10 htb rate 2mbit ceil " + (protect ? "6mbit" : "4mbit") + " prio 0");
        add(commands, "class " + operation + " dev " + iface + " parent 1:1 classid 1:20 htb rate 4mbit ceil 8mbit prio 1");
        add(commands, "class " + operation + " dev " + iface + " parent 1:1 classid 1:30 htb rate " + (protect ? "500kbit ceil 4mbit" : "1mbit ceil 10mbit") + " prio 2");
        if (rebuild) {
            for (int id : new int[]{10, 20, 30})
                add(commands, "qdisc add dev " + iface + " parent 1:" + id + " handle " + id + ": netem delay 5ms limit 100");
            add(commands, "filter add dev " + iface + " parent 1: protocol ip prio 10 u32 match ip src 10.0.0.1/32 flowid 1:10");
            add(commands, "filter add dev " + iface + " parent 1: protocol ip prio 20 u32 match ip src 10.0.0.2/32 flowid 1:20");
        }
        return commands;
    }
    private static void add(List<List<String>> commands, String args) {
        List<String> tokens = new ArrayList<>(); tokens.add("tc");
        tokens.addAll(List.of(args.split(" "))); commands.add(tokens);
    }
    private void run(List<String> command) throws IOException, InterruptedException {
        Path output = Files.createTempFile("hospital-tc-", ".log");
        try {
            Process process = new ProcessBuilder(command).redirectErrorStream(true).redirectOutput(output.toFile()).start();
            if (!process.waitFor(5, TimeUnit.SECONDS)) {
                process.destroyForcibly();
                throw new IOException("tc timed out");
            }
            if (process.exitValue() != 0) {
                String message = Files.readString(output);
                boolean absentRoot = command.size() > 2 && command.get(1).equals("qdisc") && command.get(2).equals("del") &&
                    (message.contains("Cannot delete qdisc with handle of zero") || message.contains("No such file or directory"));
                if (!absentRoot) throw new IOException(String.join(" ", command) + ": " + message);
            }
        } finally { Files.deleteIfExists(output); }
    }
}
