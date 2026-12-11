package com.hospitalnet.api;

import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.Map;

/** Same-origin facade for the loopback-only Linux lab agent. */
@RestController @RequiredArgsConstructor @RequestMapping("/api/lab")
public class LabController {
    private final ObjectMapper json;
    @Value("${lab.agent.url:http://127.0.0.1:5002}") private String agentUrl;
    @Value("${ml.service.url:http://127.0.0.1:5001}") private String mlUrl;
    private final HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    private ResponseEntity<String> relay(String path, String body) throws Exception {
        var builder=HttpRequest.newBuilder(URI.create(agentUrl+path)).timeout(Duration.ofSeconds(5));
        if(body!=null) builder.header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(body));
        var response=client.send(builder.build(),HttpResponse.BodyHandlers.ofString());
        return ResponseEntity.status(response.statusCode()).contentType(MediaType.APPLICATION_JSON).body(response.body());
    }
    @GetMapping("/status") public ResponseEntity<String> status() throws Exception {
        try {return relay("/status",null);} catch(Exception ex) {
            return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(json.writeValueAsString(Map.of(
                "available",false,"busy",false,"phase","OFFLINE","error","Start the Linux network lab launcher")));
        }
    }
    @GetMapping("/results") public ResponseEntity<String> results() throws Exception {return relay("/results",null);}
    @GetMapping("/model") public ResponseEntity<String> model() throws Exception {
        try {
            var response=client.send(HttpRequest.newBuilder(URI.create(mlUrl+"/health")).timeout(Duration.ofSeconds(3)).build(),HttpResponse.BodyHandlers.ofString());
            return ResponseEntity.status(response.statusCode()).contentType(MediaType.APPLICATION_JSON).body(response.body());
        } catch(Exception ex) {
            return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body("{\"model_loaded\":false,\"status\":\"OFFLINE\"}");
        }
    }
    @GetMapping("/evidence/{id}") public ResponseEntity<String> evidence(@PathVariable Long id) throws Exception {return relay("/evidence/"+id,null);}
    @PostMapping("/event") public ResponseEntity<String> event() throws Exception {return relay("/event","{}");}
    @PostMapping("/run") public ResponseEntity<String> run(@RequestBody Map<String,Object> body) throws Exception {return relay("/run",json.writeValueAsString(body));}
    @PostMapping("/compare") public ResponseEntity<String> compare(@RequestBody Map<String,Object> body) throws Exception {return relay("/compare",json.writeValueAsString(body));}
    @PostMapping("/stop") public ResponseEntity<String> stop() throws Exception {return relay("/stop","{}");}
}
