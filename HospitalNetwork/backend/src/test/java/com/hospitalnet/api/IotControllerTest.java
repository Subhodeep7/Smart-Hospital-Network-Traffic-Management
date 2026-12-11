package com.hospitalnet.api;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;
import java.time.Instant;
import java.util.Map;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
class IotControllerTest {
    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;

    @Test
    void readingLifecycleAndValidation() throws Exception {
        mvc.perform(get("/")).andExpect(status().isOk())
            .andExpect(content().string(org.hamcrest.Matchers.containsString("SIMULATION")))
            .andExpect(content().string(org.hamcrest.Matchers.containsString("Apply adaptive QoS")));
        mvc.perform(get("/operations")).andExpect(status().isOk());
        mvc.perform(get("/explain.html")).andExpect(status().isOk());
        mvc.perform(get("/guided")).andExpect(status().isOk())
            .andExpect(content().string(org.hamcrest.Matchers.containsString("Hospital IoT Devices")));
        String experiment = mvc.perform(post("/api/experiments").contentType("application/json")
            .content("{\"qosMode\":\"NONE\"}"))
            .andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        long id = json.readTree(experiment).get("id").asLong();
        Instant now = Instant.now();
        String body = json.writeValueAsString(Map.of("experimentId", id, "deviceId", "icu-01",
            "sequenceNumber", 1, "sensorValue", 75, "sentAt", now.minusMillis(20),
            "receivedAt", now, "sourceIp", "10.0.0.1"));
        mvc.perform(post("/api/iot/readings").contentType("application/json").content(body))
            .andExpect(status().isOk()).andExpect(jsonPath("$.networkDelayMs").value(20.0));
        mvc.perform(get("/api/iot/devices").param("experimentId", String.valueOf(id)))
            .andExpect(status().isOk()).andExpect(jsonPath("$[0].status").value("ONLINE"))
            .andExpect(jsonPath("$[1].status").value("WAITING"));
        mvc.perform(get("/")).andExpect(status().isOk());
        mvc.perform(post("/api/iot/readings").contentType("application/json")
            .content(body.replace("icu-01", "unknown"))).andExpect(status().isBadRequest());
        mvc.perform(post("/api/iot/readings").contentType("application/json")
            .content("not json")).andExpect(status().isBadRequest());
        mvc.perform(post("/api/iot/readings").contentType("application/json")
            .content(body.replace(now.minusMillis(20).toString(), now.minusSeconds(90).toString())))
            .andExpect(status().isBadRequest());
        mvc.perform(put("/api/experiments/" + id + "/stop")).andExpect(status().isOk());
        mvc.perform(get("/api/iot/devices").param("experimentId", String.valueOf(id)))
            .andExpect(jsonPath("$[0].status").value("OFFLINE"));
        mvc.perform(post("/api/iot/readings").contentType("application/json").content(body))
            .andExpect(status().isConflict());
    }
}
