package com.hospitalnet;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@EnableScheduling
public class HospitalQosApplication {
    public static void main(String[] args) {
        SpringApplication.run(HospitalQosApplication.class, args);
    }
}
