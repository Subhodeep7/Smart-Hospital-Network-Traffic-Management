package com.hospitalnet.api;

import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Map;

/** Same-origin ns-3 API. Only the local worker runs the allowlisted scenario. */
@RestController @RequiredArgsConstructor @RequestMapping("/api/ns3")
public class Ns3Controller {
    private final ObjectMapper json;
    @Value("${ns3.agent.url:http://127.0.0.1:5003}") private String agentUrl;
    private final HttpClient client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    private ResponseEntity<byte[]> relay(String path,String body) throws Exception {
        var request=HttpRequest.newBuilder(URI.create(agentUrl+path)).timeout(Duration.ofSeconds(30));
        if(body!=null) request.header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(body));
        var response=client.send(request.build(),HttpResponse.BodyHandlers.ofByteArray());
        return ResponseEntity.status(response.statusCode())
            .header("Content-Type",response.headers().firstValue("Content-Type").orElse("application/octet-stream"))
            .header("Cache-Control","no-store").body(response.body());
    }
    private String encode(String value) {return URLEncoder.encode(value,StandardCharsets.UTF_8);}
    @GetMapping("/status") public ResponseEntity<byte[]> status() throws Exception {
        try { return relay("/status",null); }
        catch(Exception ex) {return ResponseEntity.status(503).header("Content-Type","application/json")
            .body(json.writeValueAsBytes(Map.of("available",false,"error","Start the ns-3 demo services")));}
    }
    @PostMapping("/run") public ResponseEntity<byte[]> run(@RequestBody Map<String,Object> body) throws Exception {
        return relay("/run",json.writeValueAsString(body));
    }
    @GetMapping("/results") public ResponseEntity<byte[]> results(@RequestParam String run) throws Exception {
        return relay("/results?run="+encode(run),null);
    }
    @GetMapping("/artifact") public ResponseEntity<byte[]> artifact(@RequestParam String run,@RequestParam String mode,@RequestParam String file) throws Exception {
        return relay("/artifact?run="+encode(run)+"&mode="+encode(mode)+"&file="+encode(file),null);
    }
}
