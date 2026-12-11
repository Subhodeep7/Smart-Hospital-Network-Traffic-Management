package com.hospitalnet.api;

import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.Map;

@RestController @RequiredArgsConstructor @RequestMapping("/api/rescue")
public class RescueController {
    private final ObjectMapper json;
    private final HttpClient client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    private ResponseEntity<String> relay(String path, Object body) throws Exception {
        var request=HttpRequest.newBuilder(URI.create("http://192.0.2.254:5004"+path)).timeout(Duration.ofSeconds(5));
        if(body!=null)request.header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body)));
        var response=client.send(request.build(),HttpResponse.BodyHandlers.ofString());
        return ResponseEntity.status(response.statusCode()).contentType(MediaType.APPLICATION_JSON).body(response.body());
    }
    @GetMapping("/status") public ResponseEntity<String> status() throws Exception {
        try{return relay("/status",null);}catch(Exception e){return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body("{\"available\":false,\"busy\":false,\"error\":\"Rescue bridge offline. Start the project launcher.\"}");}
    }
    @PostMapping("/sensor-event") public ResponseEntity<String> sensorEvent(@RequestBody Map<String,Object> body) throws Exception {return relay("/sensor-event",body);}
    @PostMapping("/netanim") public ResponseEntity<String> netanim() throws Exception {return relay("/netanim",Map.of());}
    @PostMapping("/run") public ResponseEntity<String> run(@RequestBody Map<String,Object> body) throws Exception {return relay("/run",body);}
    @PostMapping("/enable") public ResponseEntity<String> enable() throws Exception {return relay("/enable",Map.of());}
    @PostMapping("/stop") public ResponseEntity<String> stop() throws Exception {return relay("/stop",Map.of());}
}
